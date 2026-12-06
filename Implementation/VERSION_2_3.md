# Report-Pipeline V2.3

V2.3 ist eine kontrollierte Änderung der Offline-Evaluation. Web-Demo, OCR,
Satzsegmentierung, Symptomlogik und ID-basierte Evidenzauflösung aus V2.2
bleiben unverändert.

## Inhaltliche Änderung

Die elf Kompetenz-Kurzlabels werden im Prompt ihren ursprünglichen
ADHS-ZEBRA-Gegenkriterien A-K zugeordnet. Jedes Kriterium enthält:

- eine enge Definition eines ausreichenden positiven Belegs;
- typische, aber nicht ausreichende Formulierungen;
- Abgrenzungen gegenüber benachbarten Kriterien;
- Regeln für zeitliche Einschränkungen und Konditionalsätze.

Insbesondere gelten allgemeine Lernfreude, fachbezogenes Interesse, gute
Leistung, Ruhe, Selbstständigkeit und allgemeine Regelbefolgung nicht mehr
automatisch als konkrete Kompetenz.

Die bestehenden Namen werden nicht geändert. Dabei gilt unter anderem:

- `Aufmerksamkeit` = B) Ausdauer in der Konzentration
- `Fokussiertes Arbeiten` = C) Aktives Zuhören
- `Arbeitet gerne` = F) Anstrengungsbereitschaft
- `Altersangemessenes verbales Verhalten` = K) Impulskontrolle

## Feste Schwellen

Die auf V2.2 festgelegten Werte werden unverändert übernommen und nicht erneut
auf denselben 50 Entwicklungszeugnissen optimiert:

- Symptome: 0,6
- Kompetenzen: 0,8

Die passende Konfiguration liegt in
`evaluation_results/threshold_config_report_v2_3_fixed.json`.

## Testreihenfolge auf der VM

```bash
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo
docker compose stop caddy frontend backend
docker compose build backend

docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.3 \
  --stage technical_10 \
  --limit 1 \
  --max-attempts 1 \
  --run-id qwen35-report-v2-3-smoke \
  --output /code/evaluation_results/smoke_qwen35_report_v2_3.jsonl
```

Wenn `[1/1] OK` erscheint:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.3 \
  --stage format_50 \
  --run-id qwen35-report-v2-3 \
  --output /code/evaluation_results/development_qwen35_report_v2_3.jsonl
```

Danach die geschwellten Entwicklungsmetriken berechnen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.calculate_metrics \
  --labels /code/evaluation_data/prepared/labels.csv \
  --results /code/evaluation_results/development_qwen35_report_v2_3.jsonl \
  --run-id qwen35-report-v2-3 \
  --stage format_50 \
  --threshold-config /code/evaluation_results/threshold_config_report_v2_3_fixed.json \
  --output-dir /code/evaluation_results/metrics_format50_qwen35_report_v2_3_thresholded \
  --bootstrap-replicates 1000

cat evaluation_results/metrics_format50_qwen35_report_v2_3_thresholded/overall_metrics.csv
```

Vor Prüfung dieser Ausgabe keinen `pilot_200`- oder `final_test`-Lauf starten.
