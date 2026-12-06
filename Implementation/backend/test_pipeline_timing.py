"""
Timing-Test für die ADHS-Analyse-Pipeline.

Misst isoliert die Dauer der einzelnen Verarbeitungsschritte, um Bottlenecks
zu identifizieren:
  1. Text-Extraktion (inkl. OCR bei Scan-PDFs)
  2. Text-Normalisierung
  3. Satz-Splitting (spaCy)
  4. LLM-Klassifizierung (einzelner Batch + gesamte Pipeline)

Ausführung (im Backend-Container ODER lokal mit venv):

    docker compose exec backend python test_pipeline_timing.py beispiele/beispielzeugnis-1.pdf
    docker compose exec backend python test_pipeline_timing.py beispiele/ADHS_ZEBRA_Report_Lebenslauf.txt

Ohne Argument werden beide Beispieldateien getestet (falls vorhanden).

Hinweis: Für die LLM-Schritte muss KI_TOOLBOX_API_KEY in backend/.env gesetzt
und das KIT-Netz erreichbar sein. Ohne gültigen Token werden nur die
Extraktions-/Splitting-Schritte gemessen.
"""

from __future__ import annotations

import sys
import time
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def timed(label: str):
    start = time.perf_counter()
    yield
    duration = time.perf_counter() - start
    print(f"  ⏱  {label:<42} {duration:8.2f}s")


def guess_content_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return "application/pdf"
    if suffix in {".png", ".jpg", ".jpeg"}:
        return f"image/{suffix.lstrip('.')}"
    if suffix == ".txt":
        return "text/plain"
    return "application/octet-stream"


def analyze_file(path: Path, run_llm: bool = True) -> None:
    print("=" * 70)
    print(f"Datei: {path.name}")
    print("=" * 70)

    data = path.read_bytes()
    print(f"  Größe: {len(data)} Bytes")

    # --- 1. Text-Extraktion ---
    from app.core.document_reader import extract_uploaded_file_text

    t0 = time.perf_counter()
    text = extract_uploaded_file_text(
        data=data, filename=path.name, content_type=guess_content_type(path)
    )
    t_extract = time.perf_counter() - t0
    print(f"  ⏱  1. Text-Extraktion (inkl. OCR/Normalisierung)  {t_extract:8.2f}s")
    print(f"      -> {len(text)} Zeichen extrahiert")

    # Zeigt ob das 'Wort-pro-Zeile'-Problem noch besteht
    newline_ratio = text.count("\n") / max(1, len(text.split()))
    print(f"      -> Newline/Wort-Verhältnis: {newline_ratio:.3f} "
          f"({'OK' if newline_ratio < 0.3 else 'PROBLEM: viele Zeilenumbrüche!'})")
    print(f"      -> Vorschau: {text[:120]!r}")

    # --- 2. Satz-Splitting ---
    from app.ml.inference_llm import nlp

    t0 = time.perf_counter()
    doc = nlp(text)
    segments = [s.text.strip() for s in doc.sents if len(s.text.strip()) >= 5]
    t_split = time.perf_counter() - t0
    print(f"  ⏱  2. Satz-Splitting (spaCy)                      {t_split:8.2f}s")
    print(f"      -> {len(segments)} Sätze")

    if not run_llm:
        print("  (LLM-Schritte übersprungen)")
        return

    # --- 3. LLM-Klassifizierung ---
    try:
        from app.ml.inference_llm import adhd_engine
    except Exception as exc:
        print(f"  ⚠  LLM-Engine konnte nicht geladen werden: {exc}")
        return

    batch_size = adhd_engine.batch_size
    max_workers = adhd_engine.max_workers
    n_batches = max(1, (len(segments) + batch_size - 1) // batch_size)
    print(f"      -> Konfiguration: batch_size={batch_size}, "
          f"max_workers={max_workers}, ergibt {n_batches} Batch(es)")

    # Verbindung prüfen
    if not adhd_engine.client.test_connection():
        print("  ⚠  Keine Verbindung zur KI-Toolbox (Token/Netz prüfen). "
              "LLM-Schritte übersprungen.")
        return

    # 3a. Einzelner Batch (zeigt Latenz pro Call)
    single_batch = segments[:batch_size]
    t0 = time.perf_counter()
    adhd_engine._classify_batch(single_batch)
    t_single = time.perf_counter() - t0
    print(f"  ⏱  3a. Einzelner LLM-Batch ({len(single_batch)} Sätze)          "
          f"{t_single:8.2f}s")

    # 3b. Vollständige Pipeline (parallelisiert)
    t0 = time.perf_counter()
    annotations = adhd_engine.predict(text)
    t_full = time.perf_counter() - t0
    print(f"  ⏱  3b. Gesamte LLM-Pipeline (parallel)            {t_full:8.2f}s")
    print(f"      -> {len(annotations)} Annotationen erzeugt")

    # --- Zusammenfassung ---
    total = t_extract + t_split + t_full
    print("-" * 70)
    print(f"  GESAMT (Extraktion + Split + LLM):               {total:8.2f}s")
    print(f"  Hochrechnung sequenziell (n_batches × single):   "
          f"{n_batches * t_single:8.2f}s")
    print(f"  Speedup durch Parallelisierung:                  "
          f"{(n_batches * t_single) / max(0.01, t_full):8.2f}x")


def main() -> None:
    args = sys.argv[1:]
    run_llm = "--no-llm" not in args
    args = [a for a in args if a != "--no-llm"]

    if args:
        paths = [Path(a) for a in args]
    else:
        base = Path("beispiele")
        paths = [
            base / "beispielzeugnis-1.pdf",
            base / "ADHS_ZEBRA_Report_Lebenslauf.txt",
        ]

    for path in paths:
        if not path.exists():
            print(f"⚠  Datei nicht gefunden: {path}")
            continue
        try:
            analyze_file(path, run_llm=run_llm)
        except Exception as exc:
            import traceback
            print(f"  ✗ Fehler bei {path.name}: {exc}")
            traceback.print_exc()
        print()


if __name__ == "__main__":
    main()
