# Report-Pipeline V2.5

V2.5 setzt die vier in `VERSION_2_4.md` vorgesehenen nächsten Strategien um.
Sie ersetzt V2.4 nicht, sondern bleibt als neue, separat auswählbare
Experimentalpipeline reproduzierbar. Web-Demo, OCR, Satzpipeline,
Textsegmentierung und die ID-basierte Auflösung exakter Originalbelege bleiben
unverändert.

## Ausgangspunkt

Im V2.4-`pilot_200` lag die Symptomskala bei:

- Accuracy `0,8095`
- Macro-F1 `0,5499`
- Cohen's Kappa `0,4062`
- Klasse-2-Recall `0,4553`
- Klasse-2-Precision `0,5989`

Kuhlmeier et al. berichten für Qwen 2.5 auf ihrem Benchmark Macro-F1 `0,558`,
Kappa `0,536`, Klasse-2-Recall `0,501` und Klasse-2-Precision `0,619`. Wegen
unterschiedlicher Datensätze ist das nur eine externe Referenz. Unser Ziel ist
trotzdem, diese Werte nicht nur bei Accuracy, sondern besonders bei Macro-F1,
Kappa und Klasse-2-Erkennung zu übertreffen.

Die V2.4-Fehleranalyse zeigte unterschiedliche Ursachen:

- `Vergesslichkeit`: 0 von 4 Positivfällen erkannt, 16 False Positives;
- `Nicht zuhören`: 3 von 4 Positivfällen erkannt, aber 20 False Positives;
- `Gegenstände verlieren`: 4 von 7 Positivfällen erkannt, 9 False Positives
  und zusätzliche Schweregradfehler;
- `Arbeitet gerne`: 44 von 46 Positivfällen erkannt, aber 90 False Positives.

Ein größeres Modell allein löst diese Abgrenzungs- und Zielratingprobleme nicht.
V2.5 verändert deshalb den Entscheidungsprozess, nicht das verwendete
Qwen-3.5-Modell.

## 1. Zweistufige Klassifikation

`report-v2.5` verwendet pro Zeugnis zwei getrennte API-Aufrufe:

1. **Evidenzauswahl:** Das Modell wählt für jedes der 22 Kriterien mit hoher
   Sensitivität höchstens sechs exakte Segment-IDs aus. Es vergibt noch keine
   Ratings.
2. **Kriterienrating:** Das Modell erhält je Kriterium ausschließlich dessen
   zuvor ausgewählte Segmente. Andere Textteile sind in diesem Schritt nicht
   sichtbar. Positive Ratings dürfen nur auf IDs aus der jeweiligen
   Evidenzauswahl verweisen.

Der Validator lehnt unbekannte IDs, nicht ausgewählte Belege, fehlende
Kriterien und positive Ratings ohne Beleg ab. In der JSONL-Datei werden beide
Rohantworten, die Kandidatenauswahl, finale Ratings und exakte Zeichenpositionen
gespeichert. Dadurch lässt sich unterscheiden, ob ein Fehler aus
Evidenz-Retrieval oder Rating entstand.

Die zwei Aufrufe erhöhen Laufzeit und API-Nutzung ungefähr auf das Doppelte.
Auf der 1-GB-VM bleibt die Pipeline speicherschonend, da sie kein spaCy lädt.

## 2. Kontrastive kriterienspezifische Regeln

V2.5 ergänzt wenige positive und negative Kontrastbeispiele für die
nachweislich schwachen Kriterien:

- `Nicht zuhören` wird von allgemeiner Unaufmerksamkeit, Ablenkung und geringer
  Beteiligung getrennt.
- `Vergesslichkeit` verlangt einen Vergessens- oder Erinnerungsbezug und wird
  von Unordnung, Verlust und unvollständigen Materialien getrennt.
- `Gegenstände verlieren` verlangt Verlieren, Verlegen oder
  Nichtauffindbarkeit und wird von Vergessen sowie Unordnung getrennt.
- `Planlose Aufgabenorganisation` verlangt ein planloses oder nicht
  strukturiertes Vorgehen und wird von Tempo sowie unvollständiger Bearbeitung
  getrennt.
- `Arbeitet gerne` wird nach 90 False Positives enger gefasst: Erforderlich ist
  ein direkter Bezug zum Bearbeiten von Aufgaben oder geistiger Anstrengung.
  Fachinteresse, Unterrichtsfreude, mündliche Beteiligung, gute Leistung oder
  isoliertes Lob wie „fleißig“ genügen nicht.

Die übrigen V2.4-Kompetenzregeln werden unverändert übernommen. Die Beispiele
sind semantische Abgrenzungen und werden niemals als Zeugnisbelege ausgegeben.

## 3. Kriterienspezifische Confidence-Schwellen

`backend/evaluation/tune_criterion_thresholds.py` sucht auf Entwicklungsdaten
für jedes Kriterium eine eigene Schwelle. Standardmäßig gilt:

- Schrittweite `0,05`;
- binärer Mindest-Recall für Symptom-Positivfälle `0,70`;
- binärer Mindest-Recall für Kompetenz-Positivfälle `0,70`;
- Optimierung des kriterienspezifischen Macro-F1;
- bei Gleichstand: Balanced Accuracy, positive Precision und danach die
  niedrigere Schwelle;
- bei keinem positiven Goldfall oder bereits zu niedrigem Roh-Recall bleibt
  die Schwelle `0,0`, statt einen unhaltbaren Wert zu erzwingen.

Die resultierende Konfiguration besitzt `schema_version: 3` und wird von
`calculate_metrics.py` zusätzlich zu älteren globalen Schwellenkonfigurationen
unterstützt. Rohvorhersagen werden nie überschrieben.

Die Schwellen dürfen nur auf `split=development` gewählt werden. Das Skript
verweigert den Testsatz.

## 4. Blinder Goldlabel-Audit

`backend/evaluation/create_gold_audit.py` erzeugt:

- `gold_audit_queue.csv` für Priorisierung und spätere Adjudikation;
- `gold_audit_blind.csv` mit Bericht, Kriterium und leerem Zweitrating, aber
  ohne Goldwert, Modellwert, Confidence oder Modellbeleg;
- `gold_audit_summary.json` mit Auswahl- und Fehlerzahlen.

`2 -> 0`-Fehler werden zuerst priorisiert, danach andere übersehene
Positivfälle, False Positives und Schweregradabweichungen. Das Skript ändert
keine Goldlabels automatisch und ist auf Entwicklungsdaten beschränkt.

## Testreihenfolge auf der VM

### A. Paket installieren und Smoke-Test

```bash
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo
docker compose stop caddy frontend backend
docker compose build backend

docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.5 \
  --stage technical_10 \
  --limit 1 \
  --max-attempts 2 \
  --run-id qwen35-report-v2-5-smoke \
  --output /code/evaluation_results/smoke_qwen35_report_v2_5.jsonl
```

### B. V2.5 auf den 50 Entwicklungszeugnissen

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.5 \
  --stage format_50 \
  --split development \
  --max-attempts 3 \
  --retry-wait 10 \
  --run-id qwen35-report-v2-5-format50 \
  --output /code/evaluation_results/format50_qwen35_report_v2_5.jsonl

docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.calculate_metrics \
  --labels /code/evaluation_data/prepared/labels.csv \
  --results /code/evaluation_results/format50_qwen35_report_v2_5.jsonl \
  --run-id qwen35-report-v2-5-format50 \
  --stage format_50 \
  --split development \
  --output-dir /code/evaluation_results/metrics_format50_qwen35_report_v2_5_raw \
  --bootstrap-replicates 1000
```

Vor dem 200er-Lauf besonders `criterion_error_analysis.csv`,
`error_transitions.csv` und die Evidenzauswahl der Problemkriterien prüfen.

### C. V2.5-`pilot_200`

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.5 \
  --stage pilot_200 \
  --split development \
  --limit 200 \
  --max-attempts 3 \
  --retry-wait 10 \
  --run-id qwen35-report-v2-5-pilot200 \
  --output /code/evaluation_results/pilot200_qwen35_report_v2_5.jsonl
```

Zuerst immer die ungeschwellten Metriken berechnen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.calculate_metrics \
  --labels /code/evaluation_data/prepared/labels.csv \
  --results /code/evaluation_results/pilot200_qwen35_report_v2_5.jsonl \
  --run-id qwen35-report-v2-5-pilot200 \
  --stage pilot_200 \
  --split development \
  --output-dir /code/evaluation_results/metrics_pilot200_qwen35_report_v2_5_raw \
  --bootstrap-replicates 1000
```

### D. Kriterienspezifische Schwellen wählen und getrennt auswerten

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.tune_criterion_thresholds \
  --labels /code/evaluation_data/prepared/labels.csv \
  --results /code/evaluation_results/pilot200_qwen35_report_v2_5.jsonl \
  --run-id qwen35-report-v2-5-pilot200 \
  --stage pilot_200 \
  --split development \
  --step 0.05 \
  --min-symptom-recall 0.70 \
  --min-competence-recall 0.70 \
  --output-dir /code/evaluation_results/thresholds_pilot200_qwen35_report_v2_5

docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.calculate_metrics \
  --labels /code/evaluation_data/prepared/labels.csv \
  --results /code/evaluation_results/pilot200_qwen35_report_v2_5.jsonl \
  --run-id qwen35-report-v2-5-pilot200 \
  --stage pilot_200 \
  --split development \
  --threshold-config /code/evaluation_results/thresholds_pilot200_qwen35_report_v2_5/threshold_config.json \
  --output-dir /code/evaluation_results/metrics_pilot200_qwen35_report_v2_5_tuned \
  --bootstrap-replicates 1000
```

Roh- und Schwellenmetriken müssen getrennt berichtet werden. Eine Schwelle wird
nur eingefroren, wenn sie den vorab gesetzten Recall einhält und auf
kriterienspezifischen Fehlern plausibel wirkt.

### E. V2.4-Goldlabel-Audit

Der Audit kann bereits mit dem vorhandenen V2.4-`pilot_200` durchgeführt
werden:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.create_gold_audit \
  --labels /code/evaluation_data/prepared/labels.csv \
  --cases /code/evaluation_data/prepared/cases.csv \
  --results /code/evaluation_results/pilot200_qwen35_report_v2_4.jsonl \
  --run-id qwen35-report-v2-4-pilot200 \
  --stage pilot_200 \
  --split development \
  --criterion "Vergesslichkeit" \
  --criterion "Gegenstände verlieren" \
  --criterion "Nicht zuhören" \
  --criterion "Arbeitet gerne" \
  --max-items 150 \
  --output-dir /code/evaluation_results/gold_audit_v2_4_problemkriterien
```

Eine zweite Person füllt ausschließlich `gold_audit_blind.csv` aus. Erst
danach werden die Bewertungen mit `gold_audit_queue.csv` zusammengeführt und
abweichende Fälle fachlich adjudiziert.

## Freeze-Entscheidung

Der unangetastete `final_test` wird erst verwendet, wenn:

1. V2.5 auf `format_50` technisch und inhaltlich geprüft wurde;
2. V2.5 auf `pilot_200` bei Macro-F1, Kappa und Klasse-2-Erkennung mindestens
   plausibel besser als V2.4 ist;
3. die finalen kriterienspezifischen Schwellen festgeschrieben wurden;
4. der Goldlabel-Audit abgeschlossen oder transparent als Limitation
   dokumentiert wurde;
5. Prompt, Modell, Validator und Nachverarbeitung danach nicht mehr geändert
   werden.

V2.4 und V2.5 benötigen unterschiedliche Run-IDs und Ergebnisdateien. Bereits
gespeicherte V2.4-Ergebnisse werden niemals mit V2.5 fortgesetzt oder
überschrieben.
