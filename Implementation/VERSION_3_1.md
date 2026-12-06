# Report-Pipeline V3.1.1 – Nested-CV-Dreiklassen-Stack

Stand: 26. Juli 2026

V3.1.1 ergänzt ausschließlich den in
`V3_1_1_TRAINING_HOTFIX.md` beschriebenen fehlenden Import beim Schreiben
der OOF-Ergebnisdatei. Modellmethode, Suchraum und Freigaberegeln entsprechen
unverändert V3.1.

V3.1 ist die methodische Weiterentwicklung nach dem nicht bestandenen
V3.0-Lockbox-A-Lauf. Die aggregierten V3.0-Ergebnisse zeigten eine zu starke
Verschiebung von Klasse 1 nach Klasse 0. V3.1 verwendet keine fallweisen
Lockbox-A-Labels, keine Lockbox-B-Daten und keinen `final_test` zur Entwicklung.
Lockbox A bleibt geöffnet und ist technisch für V3.1 gesperrt.

Die ratingfreie V3.0.2-Evidenz und die projizierten Embeddings werden
unverändert wiederverwendet. Deshalb sind für das Modelltraining zunächst
keine neuen Evidenz- oder Embedding-Aufrufe erforderlich.

## Architektur

```text
V2.5.3-Rating + V3.0.2-Evidenz + Embedding
                    │
         verschachtelte Group-CV nach case_id
                    │
        ┌───────────┼───────────┐
        │           │           │
   direkte       P(y >= 1)    P(y = 2)
   3-Klassen-    alle Zeilen   alle Zeilen
   Logit
        └───────────┼───────────┘
             CV-gewählte Mischung
                    │
       labelfreie OOF-Konfliktfälle
                    │
         Qwen-Ablation an Training-OOF
                    │
          eingefroren oder abgelehnt
```

V3.1 wählt ausschließlich innerhalb der inneren Folds:

- Feature-Satz: strukturiert + Baseline, strukturiert + Embedding oder alle;
- Regularisierung `C`;
- Klassenbalance;
- Gewicht zwischen direktem und ordinalem Modell;
- Multiplikatoren für Klasse 1 und Klasse 2.

Die äußeren Folds liefern genau eine Out-of-Fold-Vorhersage je Trainingszeile.
Das Schweregradmodell wird anders als in V3.0 auf allen Klassen gelernt:
`y == 2` gegen `y != 2`. Dadurch sieht es Klasse 0 und Klasse 1 direkt.

## Technische Sperren

- `evaluation.train_v31` akzeptiert nur `split=development` und
  `stage=v3_training`.
- Das erzeugte Kandidatenartefakt hat den Status
  `candidate_after_nested_cv` und kann nicht mit `run_v31` ausgeführt werden.
- Qwen-OOF-Ablation ist nur möglich, wenn alle sechs Nested-CV-Ziele erfüllt
  sind.
- `freeze_v31` prüft SHA-256-Verknüpfungen zwischen Kandidat, CV, OOF und
  Ablation.
- `run_v31` lehnt `v3_lockbox_a` immer ab.
- `run_v31` lehnt `final_test` weiterhin ab; nächster erlaubter formaler Schritt
  ist ausschließlich `v3_lockbox_b`.

## Erfolgskriterien

Die V3.0-Ziele bleiben unverändert:

| Kriterium | Mindestwert |
|---|---:|
| relativer Symptom-Macro-F1-Gewinn gegen V2.5.3 | 20 % |
| Cohen's Kappa | 0,60 |
| Klasse-2-Precision | 0,60 |
| Klasse-2-Recall | 0,60 |
| Kompetenz-Macro-F1-Delta | mindestens -0,02 |
| Fehler in obersten 30 % Unsicherheit | 70 % |

Kompetenzentscheidungen werden unverändert aus V2.5.3 übernommen; ihr Delta
ist daher exakt null.

Qwen wird nur aktiviert, wenn die Training-OOF-Ablation:

- Macro-F1 um mindestens `0,005` erhöht,
- Kappa höchstens um `0,005` verschlechtert,
- Klasse-1-F1 höchstens um `0,01` verschlechtert,
- Klasse-2-Precision und -Recall jeweils höchstens um `0,01` verschlechtert,
- und weiterhin alle absoluten V3.1-Ziele erfüllt.

Andernfalls wird Qwen im eingefrorenen Artefakt automatisch deaktiviert.

## 1. Installation auf der VM

ZIP vom lokalen Windows-Rechner kopieren:

```powershell
scp -i "$env:USERPROFILE\.ssh\id_ed25519" `
  "$env:USERPROFILE\Downloads\ADHS_Analyse_bwCloud_Demo_V3_1_VM.zip" `
  "ubuntu@adhs-demo.ka-6baa0d83.vm.ka.bwcloud-os-instance.de:/home/ubuntu/"
```

Auf der VM:

```bash
cd /home/ubuntu
unzip -o ADHS_Analyse_bwCloud_Demo_V3_1_VM.zip
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo

docker compose build backend
```

Vorhandene Dateien in `evaluation_data/`, `evaluation_results/`,
`backend/.env` und `deploy.env` bleiben beim Entpacken erhalten.

Modulinstallation kontrollieren:

```bash
docker compose run --rm --no-deps backend \
  python -m evaluation.train_v31 --help
```

## 2. V3.1 Nested-CV starten

Der Lauf benötigt keine KIT-Modellaufrufe, kann auf einer 1-vCPU-VM aber
deutlich dauern. Er wird als abgekoppelter Container gestartet:

```bash
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo

docker compose run -d \
  --name v31-train-20260726a \
  --no-deps \
  --user "$(id -u):$(id -g)" \
  backend \
  python -m evaluation.train_v31 \
  --cases /code/evaluation_data/v3/v3_training_cases.csv \
  --baseline-results /code/evaluation_results/v3train_baseline_v2_5_3_20260723a.jsonl \
  --baseline-run-id qwen35-report-v2-5-3-v3train-20260723a \
  --evidence-results /code/evaluation_results/v3train_evidence_20260723a.jsonl \
  --evidence-run-id qwen35-v3-evidence-train-20260723a \
  --candidate-output /code/evaluation_results/report_v3_1_candidate_20260726a.json \
  --cv-output /code/evaluation_results/report_v3_1_nested_cv_20260726a.json \
  --oof-output /code/evaluation_results/report_v3_1_oof_20260726a.jsonl
```

Fortschritt:

```bash
docker logs -f --tail 40 v31-train-20260726a
```

`Strg+C` beendet nur die Loganzeige. Der Container läuft weiter.

Am Ende gibt das Skript eine kompakte JSON-Zusammenfassung aus. Entscheidend:

```json
{
  "all_model_checks_passed": true
}
```

Ist der Wert `false`, nicht mit Qwen, Lockbox B oder `final_test` fortfahren.
Die komplette Abschlussausgabe muss zuerst geprüft werden.

## 3. Qwen-Ablation nur nach bestandener Nested-CV

Dry-Run:

```bash
docker compose run --rm --no-deps \
  --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_v31_oof_adjudication \
  --cases /code/evaluation_data/v3/v3_training_cases.csv \
  --candidate /code/evaluation_results/report_v3_1_candidate_20260726a.json \
  --cv-report /code/evaluation_results/report_v3_1_nested_cv_20260726a.json \
  --oof-results /code/evaluation_results/report_v3_1_oof_20260726a.jsonl \
  --evidence-results /code/evaluation_results/v3train_evidence_20260723a.jsonl \
  --evidence-run-id qwen35-v3-evidence-train-20260723a \
  --run-id qwen35-report-v3-1-oof-adjudication-20260726a \
  --output /code/evaluation_results/report_v3_1_oof_adjudicated_20260726a.jsonl \
  --dry-run
```

Erst nach Prüfung abgekoppelt starten:

```bash
docker compose run -d \
  --name v31-oof-adjudication-20260726a \
  --no-deps \
  --user "$(id -u):$(id -g)" \
  backend \
  python -m evaluation.run_v31_oof_adjudication \
  --cases /code/evaluation_data/v3/v3_training_cases.csv \
  --candidate /code/evaluation_results/report_v3_1_candidate_20260726a.json \
  --cv-report /code/evaluation_results/report_v3_1_nested_cv_20260726a.json \
  --oof-results /code/evaluation_results/report_v3_1_oof_20260726a.jsonl \
  --evidence-results /code/evaluation_results/v3train_evidence_20260723a.jsonl \
  --evidence-run-id qwen35-v3-evidence-train-20260723a \
  --run-id qwen35-report-v3-1-oof-adjudication-20260726a \
  --output /code/evaluation_results/report_v3_1_oof_adjudicated_20260726a.jsonl \
  --max-attempts 3 \
  --retry-wait 10
```

Die Prompts enthalten keine Goldlabels. Jede fertige Reportzeile wird sofort
gespeichert und bei einem Resume übersprungen.

## 4. OOF-Ablation auswerten

```bash
docker compose run --rm --no-deps \
  --user "$(id -u):$(id -g)" backend \
  python -m evaluation.evaluate_v31_ablation \
  --cases /code/evaluation_data/v3/v3_training_cases.csv \
  --candidate /code/evaluation_results/report_v3_1_candidate_20260726a.json \
  --cv-report /code/evaluation_results/report_v3_1_nested_cv_20260726a.json \
  --oof-results /code/evaluation_results/report_v3_1_oof_20260726a.jsonl \
  --adjudicated-results /code/evaluation_results/report_v3_1_oof_adjudicated_20260726a.jsonl \
  --adjudicated-run-id qwen35-report-v3-1-oof-adjudication-20260726a \
  --output /code/evaluation_results/report_v3_1_ablation_20260726a.json \
  --bootstrap-replicates 2000
```

Das Skript wählt `enabled` oder `disabled` anhand der oben festgelegten Regel.
Keine manuelle Auswahl nach Sichtung einzelner Fehler.

## 5. Artefakt einfrieren

```bash
docker compose run --rm --no-deps \
  --user "$(id -u):$(id -g)" backend \
  python -m evaluation.freeze_v31 \
  --candidate /code/evaluation_results/report_v3_1_candidate_20260726a.json \
  --cv-report /code/evaluation_results/report_v3_1_nested_cv_20260726a.json \
  --ablation /code/evaluation_results/report_v3_1_ablation_20260726a.json \
  --output /code/evaluation_results/report_v3_1_frozen_20260726a.json
```

Erwarteter Status:

```text
frozen_after_training_and_oof_ablation
```

Erst danach darf Lockbox B einmalig vorbereitet werden. `run_v31` prüft den
Status, alle Dateiverknüpfungen und die Stage. Lockbox A und `final_test`
bleiben gesperrt.

## Implementierte Dateien

| Datei | Aufgabe |
|---|---|
| `app/ml/report_v31.py` | portabler Dreiklassen-/Ordinalvertrag und Gate |
| `evaluation/train_v31.py` | Nested-CV, Modellauswahl, Kandidat und OOF |
| `evaluation/run_v31_oof_adjudication.py` | labelfreie Qwen-OOF-Ablation |
| `evaluation/evaluate_v31_ablation.py` | gepaarte Auswertung und Policywahl |
| `evaluation/freeze_v31.py` | Hash- und Erfolgskriterien-gesperrtes Einfrieren |
| `evaluation/run_v31.py` | formale Inferenz, nur Lockbox B bzw. später Test |
| `tests/test_v31.py` | Runtime-, Ablations- und Stage-Sperrtests |

Lokale Paketprüfung: Python-Kompilierung, 65 Unit-/Regressionstests,
synthetischer Nested-CV-Lauf und synthetischer Freeze-End-to-End-Test.
