# V3.1.2 – Live-Backend-Adapter für die Midterm-Demo

Stand: 26. Juli 2026

V3.1.2 bindet das in der fallbasierten Nested Cross-Validation geprüfte
V3.1-Kandidatenmodell optional an den bestehenden Web-Upload an. PDF-Upload,
Textauslesung, OCR-Fallback, Review-Modi, Ergebnisansichten und Export bleiben
im bestehenden Ablauf erhalten.

Das Kandidatenmodell hat die selbst gesetzte Entwicklungsfreigabe nicht
vollständig bestanden. Der Live-Pfad ist deshalb ausdrücklich als
experimenteller Präsentationsmodus gekennzeichnet und standardmäßig
deaktiviert.

## Live-Ablauf

```text
PDF / Bild / TXT
        |
vorhandene Textauslesung bzw. OCR
        |
V2.5.3-Ganztextbaseline
        |
ratingfreie V3-Evidenz + ein Embedding-Batch
        |
gespeichertes direktes/ordinales V3.1-Kandidatenmodell
        |
exakte Evidenzspans im bestehenden Annotation-Schema
        |
unveränderte Review- und Ergebnisansichten
```

Die Nested Cross-Validation wird bei einem Upload nicht erneut ausgeführt. Das
Backend lädt nur die portablen Koeffizienten aus dem bereits erzeugten
JSON-Artefakt.

## Sicherheits- und Reproduzierbarkeitsregeln

- Standard bleibt `REPORT_PIPELINE=legacy`.
- Der V3.1-Pfad muss mit `REPORT_PIPELINE=v31_demo` bewusst ausgewählt werden.
- Ein Kandidatenartefakt benötigt zusätzlich
  `REPORT_V31_ALLOW_CANDIDATE=true`.
- Fehlende, ungültige oder zum Code inkompatible Artefakte blockieren den
  Analysestart. Es gibt keinen stillen Rückfall auf die alte Pipeline.
- Das Embedding-Modell und seine Dimension werden gegen das Artefakt geprüft.
- Positive Kriterien benötigen einen exakten Textbeleg. Das Backend erfindet
  keine Ersatzspans.
- Beim Kandidaten bleibt Qwen-Adjudikation deaktiviert. Damit entspricht der
  Live-Klassifikator dem Stack, dessen Nested-CV-Werte berichtet wurden.
- Ein später formal eingefrorenes Artefakt kann seine gespeicherte
  Adjudikationsentscheidung verwenden.
- Lockbox A, Lockbox B und `final_test` werden vom Demo-Adapter weder gelesen
  noch verändert. Formale Auswertungen laufen weiterhin ausschließlich über
  `evaluation.run_v31`.
- Die fünf stochastischen Consistency-Aufrufe des Kollegen sind nicht enthalten.

## 1. V3.1 auf der bestehenden VM aktivieren

Das bereits erzeugte Artefakt muss vorhanden sein:

```bash
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo

test -s evaluation_results/report_v3_1_candidate_20260726a.json \
  && echo "V3.1-Artefakt vorhanden"
```

Danach `backend/.env` öffnen:

```bash
nano backend/.env
```

Diese drei Zeilen ergänzen beziehungsweise vorhandene Werte ersetzen:

```dotenv
REPORT_PIPELINE=v31_demo
REPORT_V31_ALLOW_CANDIDATE=true
REPORT_V31_ARTIFACT_PATH=/code/evaluation_results/report_v3_1_candidate_20260726a.json
```

Die bestehende Embedding-Konfiguration muss zum Artefakt passen:

```dotenv
KI_TOOLBOX_EMBEDDING_MODEL=kit.qwen3-embedding-8b
```

## 2. Images bauen und Anwendung starten

Auf der kleinen VM nacheinander bauen:

```bash
docker compose config --quiet
docker compose build backend
docker compose build frontend
docker compose up -d
docker compose ps
```

Der Frontend-Build ist nötig, weil V3.1 mehrere Kriterien mit demselben
Textsegment verknüpfen kann. Die Darstellung zerlegt solche Überlappungen
verlustfrei, sodass ein Satz weiterhin genau einmal erscheint.

## 3. Aktive Pipeline prüfen

Lokale Artefaktprüfung im Backend-Container:

```bash
docker compose run --rm --no-deps backend \
  python - <<'PY'
from app.ml.report_v31_adapter import get_v31_demo_adapter

status = get_v31_demo_adapter().validate_configuration()
for key, value in status.items():
    print(f"{key}: {value}")
PY
```

Erwartet werden unter anderem:

```text
pipeline: report-v3.1-demo-adapter-1
model_pipeline: report-v3.1
artifact_status: candidate_after_nested_cv
adjudication_policy: disabled_candidate_demo
```

Danach Verbindung und Feature-Flag gemeinsam prüfen:

```bash
docker compose exec -T backend \
  python -c 'import json,urllib.request; print(json.dumps(json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/system/llm_status")), indent=2))'
```

Die Ausgabe muss `"status": "ok"` und
`"configured_pipeline": "v31_demo"` enthalten.

## 4. Präsentations-Selbsttest

1. Eine kleine synthetische TXT-Datei hochladen.
2. Eine synthetische PDF mit Textlayer hochladen.
3. Eine synthetische Scan-PDF für den OCR-Fallback hochladen.
4. Quick-, Prioritized- und Full-Review kurz öffnen.
5. Prüfen, dass überlappende Kriterienbelege den Zeugnistext nicht duplizieren.
6. Währenddessen Logs beobachten:

```bash
docker compose logs -f --tail 100 backend
```

Für die Präsentation lautet die korrekte Bezeichnung:

> Interaktiver Prototyp mit dem in fallbasierter Nested Cross-Validation
> evaluierten V3.1-Kandidatenmodell.

## 5. Auf die alte Demo zurückschalten

In `backend/.env`:

```dotenv
REPORT_PIPELINE=legacy
REPORT_V31_ALLOW_CANDIDATE=false
```

Danach genügt:

```bash
docker compose up -d --force-recreate backend
```

## 6. In den GitHub-Branch `dev` pushen

Artefakte, Forschungsdaten und echte `.env`-Dateien bleiben durch `.gitignore`
ausgeschlossen.

```bash
git switch dev
git pull --ff-only origin dev
git status --short
git diff --check

git add -A
git diff --cached --stat
git diff --cached --name-only | \
  grep -E '(^backend/\.env$|^deploy\.env$|^evaluation_data/|^evaluation_results/)'
```

Der letzte Befehl darf keine Ausgabe erzeugen. Anschließend:

```bash
git commit -m "Add V3.1 live demo adapter"
git push origin dev
```

## Implementierte Dateien

| Datei | Aufgabe |
|---|---|
| `backend/app/ml/report_v31_adapter.py` | Live-Orchestrierung, Artefaktprüfung und UI-Mapping |
| `backend/app/core/services.py` | Feature-Flag-Auswahl und V3.1-Ergebnisspeicherung |
| `backend/app/api/routes.py` | Pipeline-Readiness im bestehenden Status-Endpunkt |
| `backend/app/schemas/report.py` | optionale Pipeline- und Modellmetadaten |
| `frontend/src/utils/annotationSlices.ts` | verlustfreie Darstellung überlappender Kriterienbelege |
| `backend/tests/test_v31_adapter.py` | Adapter- und Upload-Service-Regressionstests |

