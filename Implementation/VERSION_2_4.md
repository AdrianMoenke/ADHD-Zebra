# Report-Pipeline V2.4

V2.4 korrigiert die Überstrenge von V2.3 gezielt. Web-Demo, OCR,
Satzpipeline, Symptomlogik, Textsegmentierung und ID-basierte Evidenzauflösung
bleiben unverändert. V2.2 und V2.3 bleiben als auswählbare, reproduzierbare
Pipelines erhalten.

## Inhaltliche Änderung

Auf den 50 Entwicklungszeugnissen senkte V2.3 die Kompetenz-Fehlalarme von 143
auf 40, fand aber nur noch 19 von 61 positiven Kompetenzen. 36 der 42 falsch
negativen Entscheidungen entfielen auf fünf Kriterien. Nur diese fünf werden
in V2.4 erweitert:

- `Arbeitet gerne`: direkte Aussagen zu Fleiß, Einsatz, Motivation,
  Lernfreude, Interesse und Mitarbeit; auch fachbezogen;
- `Vollständige Aufgabenbearbeitung`: auch selbstständiges, kontinuierliches,
  gründliches, zielstrebiges oder zügiges Ausführen von Aufgaben;
- `Aufmerksamkeit`: direkte Aussagen zu aufmerksamem, konzentriertem oder
  ausdauerndem Arbeiten; kein ausdrücklicher Langzeitbezug erforderlich;
- `Gute Aufgabenorganisation`: zusätzlich selbstständige Organisation des
  Schulalltags und Ordnung bei Arbeitsplatz, Heften oder Materialien;
- `Altersangemessenes verbales Verhalten`: zusätzlich durchdachte, passende
  und konstruktive Gesprächsbeiträge.

Die sechs übrigen Kriterien übernehmen ihre V2.3-Regeln unverändert. Weiterhin
nicht ausreichend sind bloße Symptomabwesenheit, gute Noten oder Fachleistung,
rein konditionale Fähigkeiten, Wünsche und Entwicklungsziele. Positive
Kompetenz- und Symptombelege dürfen im selben Zeugnis nebeneinander bestehen.

## Feste Schwellen

V2.4 übernimmt weiterhin die vorab auf V2.2 gewählten Werte, ohne sie auf den
V2.4-Ergebnissen neu zu optimieren:

- Symptome: 0,6
- Kompetenzen: 0,8

Konfiguration:
`evaluation_results/threshold_config_report_v2_4_fixed.json`

## Testreihenfolge auf der VM

Nach dem Hochladen und Entpacken:

```bash
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo
docker compose stop caddy frontend backend
docker compose build backend
```

Zunächst genau ein Smoke-Test:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.4 \
  --stage technical_10 \
  --limit 1 \
  --max-attempts 1 \
  --run-id qwen35-report-v2-4-smoke \
  --output /code/evaluation_results/smoke_qwen35_report_v2_4.jsonl
```

Wenn `[1/1] OK` erscheint, wieder dieselben 50 Entwicklungszeugnisse ausführen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.4 \
  --stage format_50 \
  --max-attempts 3 \
  --run-id qwen35-report-v2-4 \
  --output /code/evaluation_results/development_qwen35_report_v2_4.jsonl
```

Anschließend die festen Schwellen anwenden:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.calculate_metrics \
  --labels /code/evaluation_data/prepared/labels.csv \
  --results /code/evaluation_results/development_qwen35_report_v2_4.jsonl \
  --run-id qwen35-report-v2-4 \
  --stage format_50 \
  --threshold-config /code/evaluation_results/threshold_config_report_v2_4_fixed.json \
  --output-dir /code/evaluation_results/metrics_format50_qwen35_report_v2_4_thresholded \
  --bootstrap-replicates 1000
```

Vor Prüfung von `overall_metrics.csv`, `criterion_error_analysis.csv` und
`bootstrap_ci.csv` keinen 200er- oder finalen Lauf starten.

## Weitere Strategien nach dem V2.4-Vergleich

Falls V2.4 den Recall nicht ausreichend zurückholt oder erneut zu viele
Fehlalarme erzeugt, sollten die nächsten Experimente getrennt und auf denselben
50 Entwicklungsfällen getestet werden:

1. Zweistufige Klassifikation: zuerst passende Evidenzsegmente auswählen,
   danach das Kriterium nur anhand dieser Segmente bewerten.
2. Wenige kontrastive Beispiele je problematischem Kriterium statt weiterer
   allgemeiner Promptregeln.
3. Kriterienspezifische Confidence-Schwellen, ausschließlich innerhalb der
   Entwicklungsdaten und mit vorab festgelegtem Mindest-Recall.
4. Doppelannotation beziehungsweise Audit der auffälligen Goldlabels, bevor
   Einzelfälle durch zusätzliche Regeln erzwungen werden.

Ein anderer Modelltyp oder Fine-Tuning sollte erst danach folgen, weil zunächst
geklärt werden muss, ob die verbleibenden Fehler aus Prompt, Schwelle oder
inkonsistenten Zielratings entstehen.
