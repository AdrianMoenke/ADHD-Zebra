# Report-Pipeline V3.0 – evidenzgebundener Ordinal-Hybrid

Stand: 23. Juli 2026

`report-v3.0` ist keine weitere Promptvariante von V2.5.3. V3 trennt
Evidenzsuche, ordinale Klassifikation und Konfliktentscheidung:

```text
vollständiges Zeugnis
  ├─ eingefrorenes V2.5.3-Rating
  └─ ratingfreie strukturierte Evidenz + Embedding
          ↓
  P(Symptom >= 1) und P(Klasse 2 | Symptom >= 1)
          ↓
  selektive Qwen-Konfliktentscheidung
          ↓
  Rating, kalibrierte Wahrscheinlichkeiten, Review-Priorität, exakte Belege
```

Kompetenzen werden unverändert aus V2.5.3 übernommen. V3 verändert
ausschließlich die elf Symptomentscheidungen.

## Methodische Grenzen

- kein Fallcode, keine Diagnosegruppe, keine Quelldatei und kein Goldlabel als
  Modellmerkmal;
- Goldlabels werden nie an Qwen oder den Embedding-Endpunkt gesendet;
- jedes positive Endrating benötigt exakte Originalsegmente;
- Split, Cross-Validation und Bootstrap verwenden `case_id` als Gruppeneinheit;
- Lockbox A und B enthalten ausschließlich zuvor unberührte Entwicklungsfälle;
- `final_test` bleibt technisch gesperrt, bis Lockbox A alle vorab definierten
  Kriterien erfüllt;
- V2.1 bis V2.5.3 bleiben unverändert reproduzierbar.

## Implementierte Bausteine

| Datei | Aufgabe |
|---|---|
| `evaluation.prepare_v3_splits` | 181 Trainings-Fallcodes sowie zwei disjunkte Lockboxes mit je 55 Fallcodes |
| `evaluation.assemble_v3_baseline` | vorhandene hash-identische V2.5.3-Zeilen wiederverwenden |
| `evaluation.run_v3_evidence` | ratingfreie Evidenzkarten und 64-dimensionale projizierte Embeddings |
| `evaluation.train_v3_ordinal` | verschachtelte Group-CV, Kalibrierung, Schwellenwahl und portables JSON-Artefakt |
| `evaluation.run_v3` | ordinale Inferenz, selektives Adjudikations-Gate und persistente Ergebnisse |
| `evaluation.compare_v3_lockbox` | gepaarter Lockbox-Vergleich und Case-Bootstrap |

Die Roh-Embeddings werden nicht gespeichert. `kit.qwen3-embedding-8b` erzeugt
elf Embeddings in einem Batch. Der Code projiziert jedes Embedding sofort mit
einer festen, labelunabhängigen Signed-Feature-Hash-Projektion auf 64 Werte.
Damit bleibt der Lauf auf der 1-GB-VM speicherbar und reproduzierbar.

## Lokale Verifikation

Vor der Paketierung wurden ohne neue KIT-Modellaufrufe ausgeführt:

- Python-Kompilierung aller Backendmodule;
- 50 Unit-Tests für V2.1 bis V2.5.3 und die neuen V3-Verträge;
- zweimalige V3-Split-Erzeugung mit identischen SHA-256-Prüfsummen;
- Ergebnisprüfung: 181/55/55 Fallcodes und 998/291/293 Berichte;
- echter Import der 50 vorhandenen V2.5.3-`format_50`-Zeilen und anschließender
  Resume-Dry-Run mit 50 korrekt übersprungenen Berichten;
- synthetischer End-to-End-Lauf der verschachtelten ordinalen
  Modellselektion;
- produktiver TypeScript-/Vite-Frontend-Build.

Ein lokaler Docker-Neubau war in der Prüfungsumgebung nicht verfügbar. Das
Backend-Image installiert die für das Training zusätzlich benötigten,
versionsbegrenzten Pakete `numpy` und `scikit-learn`; die normale
Web-Inferenz importiert sie nicht.

## 1. Erst den laufenden V2.5.3-Piloten beenden

Während `pilot_200` läuft, weder das Backend-Image neu bauen noch die Container
stoppen. Erst nach:

```text
Finished: 200 successful, 0 failed.
```

mit V3 beginnen. Kein `final_test`.

## 2. V3 installieren

Auf der VM:

```bash
cd /home/ubuntu
unzip -o ADHS_Analyse_bwCloud_Demo_V3_0_VM.zip
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo

docker compose stop caddy frontend backend
docker compose build backend
```

Die vorhandene `backend/.env` bleibt erhalten. Ergänzen beziehungsweise
kontrollieren:

```dotenv
KI_TOOLBOX_MODEL=kit.qwen3.5-397b-A17b
KI_TOOLBOX_EMBEDDING_MODEL=kit.qwen3-embedding-8b
KI_TOOLBOX_TIMEOUT=300
KI_TOOLBOX_MAX_WORKERS=1
KI_TOOLBOX_REPORT_MAX_TOKENS=5000
```

## 3. Case-ID-sichere V3-Aufteilung erzeugen

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.prepare_v3_splits \
  --cases /code/evaluation_data/prepared/cases_development.csv \
  --output-dir /code/evaluation_data/v3
```

Erwartet:

| Menge | Fallcodes | Berichte |
|---|---:|---:|
| `v3_training` | 181 | 998 |
| `v3_lockbox_a` | 55 | 291 |
| `v3_lockbox_b` | 55 | 293 |

Die öffentlichen Lockbox-Dateien enthalten keine Goldspalten. Die separaten
Goldlabels liegen unter `evaluation_data/v3/sealed/` und dürfen erst nach dem
vollständigen Lockbox-A-Lauf an das Vergleichsskript übergeben werden.

## 4. Vorhandene V2.5.3-Ergebnisse wiederverwenden

Der Import kopiert nur erfolgreiche, hash-identische V2.5.3-Zeilen. Stimmen
Modell, Temperatur, Prompt oder Text nicht überein, bricht er ab.

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.assemble_v3_baseline \
  --cases /code/evaluation_data/v3/v3_training_cases.csv \
  --run-id qwen35-report-v2-5-3-v3train-20260723a \
  --output /code/evaluation_results/v3train_baseline_v2_5_3_20260723a.jsonl \
  --source /code/evaluation_results/format50_qwen35_report_v2_5_3_20260723a.jsonl qwen35-report-v2-5-3-format50-20260723a \
  --source /code/evaluation_results/pilot200_qwen35_report_v2_5_3_20260723a.jsonl qwen35-report-v2-5-3-pilot200-20260723a
```

Bei vollständigem `format_50` und `pilot_200` werden 250 der 998 Berichte
übernommen. Eventuell vorhandene Smoke-Ergebnisse können als weiteres
`--source DATEI RUN_ID` ergänzt werden.

Nur die fehlenden V2.5.3-Baselines berechnen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.5.3 \
  --cases /code/evaluation_data/v3/v3_training_cases.csv \
  --max-attempts 3 \
  --retry-wait 10 \
  --run-id qwen35-report-v2-5-3-v3train-20260723a \
  --output /code/evaluation_results/v3train_baseline_v2_5_3_20260723a.jsonl
```

## 5. V3-Evidenz und Embeddings für das Training erzeugen

Zuerst ohne API-Aufruf genau einen Fall kontrollieren:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_v3_evidence \
  --cases /code/evaluation_data/v3/v3_training_cases.csv \
  --run-id qwen35-v3-evidence-train-20260723a \
  --output /code/evaluation_results/v3train_evidence_20260723a.jsonl \
  --limit 1 \
  --dry-run
```

Danach ein echter Smoke-Test mit eigener Datei und Run-ID:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_v3_evidence \
  --cases /code/evaluation_data/v3/v3_training_cases.csv \
  --run-id qwen35-v3-evidence-train-smoke-20260723a \
  --output /code/evaluation_results/v3train_evidence_smoke_20260723a.jsonl \
  --limit 1 \
  --max-attempts 2
```

Nur nach `[1/1] OK` folgt der fortsetzbare 998er-Lauf:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_v3_evidence \
  --cases /code/evaluation_data/v3/v3_training_cases.csv \
  --run-id qwen35-v3-evidence-train-20260723a \
  --output /code/evaluation_results/v3train_evidence_20260723a.jsonl \
  --max-attempts 3 \
  --retry-wait 10
```

## 6. Ordinalmodell trainieren und einfrieren

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.train_v3_ordinal \
  --cases /code/evaluation_data/v3/v3_training_cases.csv \
  --baseline-results /code/evaluation_results/v3train_baseline_v2_5_3_20260723a.jsonl \
  --baseline-run-id qwen35-report-v2-5-3-v3train-20260723a \
  --evidence-results /code/evaluation_results/v3train_evidence_20260723a.jsonl \
  --evidence-run-id qwen35-v3-evidence-train-20260723a \
  --output /code/evaluation_results/report_v3_0_ordinal_artifact_20260723a.json
```

Das Skript:

- trennt `0` gegen `>=1` und `1` gegen `2`;
- verwendet verschachtelte stratifizierte Group-CV nach `case_id`;
- passt Standardisierung, Regularisierung, Kalibrierung und Schwellen nur in
  Trainingsfolds an;
- optimiert Macro-F1 unter einer Klasse-2-Precision-Grenze von `0,60`;
- speichert Koeffizienten, Skalierung, Kalibrierung, Schwellen,
  Cross-Validation und Prüfsummen in einem portablen JSON-Artefakt.

Vor Lockbox A zuerst das Artefakt und die verschachtelten CV-Werte gemeinsam
prüfen. Keine manuelle Schwellenänderung im JSON.

## 7. Lockbox A vollständig und einmalig ausführen

Zunächst die V2.5.3-Baseline:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.5.3 \
  --cases /code/evaluation_data/v3/v3_lockbox_a_cases.csv \
  --run-id qwen35-report-v2-5-3-v3lockboxa-20260723a \
  --output /code/evaluation_results/v3lockboxa_baseline_v2_5_3_20260723a.jsonl \
  --max-attempts 3 \
  --retry-wait 10
```

Dann ratingfreie Evidenz:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_v3_evidence \
  --cases /code/evaluation_data/v3/v3_lockbox_a_cases.csv \
  --run-id qwen35-v3-evidence-lockboxa-20260723a \
  --output /code/evaluation_results/v3lockboxa_evidence_20260723a.jsonl \
  --max-attempts 3 \
  --retry-wait 10
```

Vor dem formalen Lauf Auswahl und Artefakt ohne API-Aufruf prüfen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_v3 \
  --cases /code/evaluation_data/v3/v3_lockbox_a_cases.csv \
  --baseline-results /code/evaluation_results/v3lockboxa_baseline_v2_5_3_20260723a.jsonl \
  --baseline-run-id qwen35-report-v2-5-3-v3lockboxa-20260723a \
  --evidence-results /code/evaluation_results/v3lockboxa_evidence_20260723a.jsonl \
  --evidence-run-id qwen35-v3-evidence-lockboxa-20260723a \
  --artifact /code/evaluation_results/report_v3_0_ordinal_artifact_20260723a.json \
  --run-id qwen35-report-v3-0-lockboxa-20260723a \
  --output /code/evaluation_results/v3lockboxa_report_v3_0_20260723a.jsonl \
  --dry-run
```

Danach derselbe Befehl ohne `--dry-run`. Pro Zeugnis werden alle Konflikte in
einem gemeinsamen Qwen-Aufruf adjudiziert; Berichte ohne Konflikt erzeugen
keinen zusätzlichen Chat-Aufruf.

## 8. Erst nach vollständigen Vorhersagen Lockbox-Labels öffnen

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.compare_v3_lockbox \
  --labels /code/evaluation_data/v3/sealed/v3_lockbox_a_labels.csv \
  --baseline-results /code/evaluation_results/v3lockboxa_baseline_v2_5_3_20260723a.jsonl \
  --baseline-run-id qwen35-report-v2-5-3-v3lockboxa-20260723a \
  --v3-results /code/evaluation_results/v3lockboxa_report_v3_0_20260723a.jsonl \
  --v3-run-id qwen35-report-v3-0-lockboxa-20260723a \
  --stage v3_lockbox_a \
  --output-dir /code/evaluation_results/v3lockboxa_comparison_20260723a \
  --bootstrap-replicates 2000
```

Vorab festgelegte Freigabe:

- mindestens 20 % relative Symptom-Macro-F1-Verbesserung;
- Kappa mindestens `0,60`;
- Klasse-2-Precision und -Recall jeweils mindestens `0,60`;
- Kompetenz-Macro-F1 höchstens `0,02` schlechter;
- mindestens 70 % der Fehler in den 30 % unsichersten Entscheidungen.

Nur wenn alle Checks `true` sind, darf ein `final_test`-Lauf geplant werden.
Lockbox B bleibt Reserve für eine grundlegende V3.1 und wird für kleine
Nachjustierungen nicht geöffnet.

## Noch nicht lokal ausführbar

Das Quellpaket enthält bewusst:

- kein trainiertes V3-Artefakt;
- keine neu erzeugten Evidenz- oder Embeddingresultate;
- keine Lockbox-Vorhersagen;
- keine `final_test`-Fälle oder -Ergebnisse;
- keinen KIT-Token.

Diese Teile entstehen erst auf der VM aus den obigen, persistenten Läufen.
