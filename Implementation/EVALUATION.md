# Offline-Evaluation des Qwen-Prototyps

Diese Anleitung trennt Modellentwicklung und abschließende Evaluation strikt
auf Ebene des pseudonymisierten Fallcodes `C`. Das Qwen-Modell wird nicht
heruntergeladen; die vorhandene KIT-Toolbox-API wird verwendet.

## 1. Erzeugte Testtabellen und feste Aufteilung

`backend/evaluation/prepare_dataset.py` liest das Tabellenblatt `Rohdaten`
mit Excel-Zeile 4 als technischem Header. Verwendet werden nur die regulären
Slots `1x1` bis `4x2`. Bildungsempfehlungen (`B`), Wiederholungszeugnisse
(`_W`), fehlende Ratings und ungültige Skalenwerte werden im primären Lauf
ausgeschlossen und in `excluded_cases.csv` dokumentiert.

Für die bereitgestellte Beispieldatei ergibt sich:

| Menge/Stufe | Zeugnisse | Fallcodes | Verwendung |
|---|---:|---:|---|
| Entwicklung gesamt | 1.582 | 291 | Prompt-/Codeentwicklung |
| `technical_10` | 10 | 10 | API, Parsing und Resume prüfen |
| `format_50` | 50 | 49 | Ausgabeformat und Labelabdeckung prüfen |
| `pilot_200` | 200 | 148 | Fehleranalyse und letzte Entwicklung |
| Entwicklung verbleibend | 1.322 | 291 insgesamt | optional, nicht automatisch ausführen |
| `final_test` | 388 | 71 | einmaliger Abschlusslauf nach Freeze |

Die drei Entwicklungsstufen sind disjunkt. `final_test` enthält ausschließlich
andere Fallcodes und bleibt bis zum eingefrorenen Prompt unangetastet.

Erzeugte Dateien:

- `cases.csv`: eine Zeile je Zeugnis, Text plus 22 Gold-Standard-Spalten;
- `labels.csv`: Long-Format, eine Zeile je Zeugnis und Kriterium;
- `cases_development.csv` und `cases_test.csv`;
- `stage_technical_10.csv`, `stage_format_50.csv`, `stage_pilot_200.csv`,
  `stage_final_test.csv`;
- `excluded_cases.csv`: Ausschlussgrund ohne duplizierten Zeugnistext;
- `summary.json`: Prüfsumme, Fallzahlen, Klassen und Aufteilungsregeln.

## 2. Einmalige Installation in der bwCloud-Umgebung

Die neue Version enthält `openpyxl` und die Evaluationsskripte im Backend-
Image. Auf der VM im Projektverzeichnis:

```bash
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo
docker compose build backend
mkdir -p evaluation_data evaluation_results
docker compose up -d
```

Der Token bleibt ausschließlich in `backend/.env`:

```env
KI_TOOLBOX_API_KEY=...
KI_TOOLBOX_BASE_URL=https://ki-toolbox.scc.kit.edu/api/v1
KI_TOOLBOX_MODEL=kit.qwen3.5-397b-A17b
KI_TOOLBOX_TIMEOUT=300
KI_TOOLBOX_BATCH_SIZE=8
KI_TOOLBOX_MAX_WORKERS=1
KI_TOOLBOX_REPORT_MAX_TOKENS=5000
```

Verbindung prüfen:

```bash
docker compose exec -T backend python -c "from app.ml.inference_llm import adhd_engine; print(adhd_engine.client.test_connection())"
```

## 3. Excel-Datei hochladen und aufbereiten

Auf dem eigenen Rechner die Datei unter einem einfachen Zielnamen übertragen:

```powershell
scp "C:\Pfad\20250929_Rohdaten_Zeugnisse_ADHD vs ALL.xlsx" ubuntu@<FQDN>:/home/ubuntu/ADHS_Analyse_bwCloud_Demo/evaluation_data/source.xlsx
```

Auf der VM:

```bash
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.prepare_dataset \
  --input /code/evaluation_data/source.xlsx \
  --output-dir /code/evaluation_data/prepared

cat evaluation_data/prepared/summary.json
```

Die Diagnose und Gold-Standard-Spalten werden niemals an Qwen gesendet. Der
Batchrunner übergibt ausschließlich den Inhalt der Spalte `text`.

## 4. Reproduzierbare Qwen-Pipelines bis V3.0

Die Web-Demo bleibt unverändert und nutzt weiterhin `sentence-v1`: OCR bzw.
PDF-Text, Satzsegmentierung, Satzlabels und Max-Pooling. Diese Logik wird nicht
gelöscht, weil die interaktive Darstellung Satzmarkierungen benötigt.

`report-v2` bleibt als reproduzierbare V2.1-Baseline erhalten. Sie verarbeitet
den vollständigen Zeugnistext in genau einem Qwen-Aufruf und verlangt von Qwen
wörtlich kopierte Belege.

`report-v2.2` verarbeitet ebenfalls den vollständigen Text und bewertet alle 22
Kriterien in einem Aufruf. Der Text wird dafür ohne spaCy in fortlaufend
nummerierte, exakte Originalsegmente `E001`, `E002`, ... gegliedert. Qwen gibt
nur die passenden IDs zurück. Der Python-Code übernimmt anschließend selbst
Wortlaut und Zeichenpositionen aus dem Original. Unbekannte IDs, fehlende
Kriterien und positive Ratings ohne ID lösen weiterhin einen Retry aus. Damit
bleibt die Belegpflicht streng, Abschreib- und Kürzungsfehler des Modells können
aber nicht mehr auftreten.

`report-v2.3` übernimmt die ID-basierte Evidenztechnik und die unveränderte
Symptomlogik aus V2.2. Neu sind ausschließlich die Kompetenzregeln: Jeder der
elf bestehenden Kurzbezeichnungen wird das ursprüngliche ADHS-ZEBRA-
Gegenkriterium A-K zugeordnet. Der Prompt nennt pro Kriterium direkte positive
Belege und ausdrücklich nicht ausreichende Formulierungen. Dadurch werden
insbesondere Lernfreude, Interesse, Fachleistung, Ruhe, Selbstständigkeit und
allgemeine Regelbefolgung nicht mehr auf semantisch benachbarte Kompetenzen
übertragen.

`report-v2.4` ist die hybride Korrektur nach dem V2.3-`format_50`-Lauf. Die
sechs V2.3-Regeln mit guter Fehlerbalance bleiben unverändert. Nur
`Arbeitet gerne`, `Vollständige Aufgabenbearbeitung`, `Aufmerksamkeit`,
`Gute Aufgabenorganisation` und `Altersangemessenes verbales Verhalten`
werden gezielt erweitert. Direkte positive Aussagen dürfen nun fach- oder
situationsbezogen sein, sich mit anderen Kompetenzen überschneiden und neben
einem Symptombeleg stehen. Die bloße Symptomabwesenheit, rein konditionale
Fähigkeiten, Wünsche und allgemeine Fachleistung bleiben ausgeschlossen.

`report-v2.5` trennt Evidenz-Retrieval und Rating in zwei API-Aufrufe. Stufe 1
wählt je Kriterium höchstens sechs exakte Segment-IDs. Stufe 2 sieht je
Kriterium nur diese Kandidaten und darf keine andere ID als Beleg verwenden.
Kontrastive Regeln grenzen insbesondere `Nicht zuhören`, `Vergesslichkeit`,
`Gegenstände verlieren`, `Planlose Aufgabenorganisation` und `Arbeitet gerne`
ab. Beide Rohantworten und die Evidenzauswahl werden gespeichert. Der
vollständige Ablauf steht in `VERSION_2_5.md`.

`report-v2.5.1` ist die kontrollierte Variante-D-Ablation nach der realen
V2.5-Fehleranalyse. Sie entfernt ausschließlich für diese neue Pipeline die
vorgeschaltete Evidenzauswahl. Ein einzelner API-Aufruf sieht den vollständigen,
fortlaufend ID-segmentierten Zeugnistext und bewertet anhand direkter,
indirekter und euphemistischer Marker aus Supplement 4. Mehrere konsistente
Belege, Persistenz, Häufigkeit, Unterstützungsbedarf und Beeinträchtigung dürfen
gemeinsam Symptomklasse 2 begründen. Der Code löst die zurückgegebenen IDs wie
in V2.2 bis V2.5 auf exakte Originaltexte und Zeichenpositionen auf. V2.1 bis
V2.5 bleiben unverändert reproduzierbar. Ablauf und Begründung stehen in
`VERSION_2_5_1.md`.

`report-v2.5.2` ist die kontrollierte Kompetenz-Präzisierung nach dem
V2.5.1-`format_50`-Lauf. Die vollständige Ganztextarchitektur, alle
Symptommarker und die kumulative Klasse-2-Logik bleiben unverändert.
Indirekte und euphemistische Interpretation gilt primär für Symptome; positive
Kompetenz erfordert wieder einen Wortlaut, der das konkrete
ADHS-ZEBRA-Gegenkriterium selbst trägt. Explizite Grenzen verhindern
insbesondere die Übertragung allgemeiner Aufmerksamkeit auf aktives Zuhören,
ruhiger Persönlichkeit auf motorische Selbstregulation sowie sprachlicher
Leistung oder allgemeiner Regelbefolgung auf verbale Impulskontrolle. Ablauf
und Begründung stehen in `VERSION_2_5_2.md`.

`report-v2.5.3` ist die kontrollierte Schweregrad-Kalibrierung nach dem
V2.5.2-`format_50`-Lauf. Ganztextarchitektur, Symptommarker,
Kompetenzzuordnung und exakte ID-Auflösung bleiben unverändert. Ausschließlich
die Symptomklasse-2-Regel wird operationalisiert: Ein einzelner klarer
Schweregradbeleg genügt weiterhin; alternativ dürfen mindestens zwei
unabhängige kriterienspezifische Belege kumulieren, wenn mindestens einer
Wiederholung, Persistenz, Hilfebedarf oder funktionale Auswirkung trägt.
Isolierte schwache Hinweise, allgemeine Verbesserungsempfehlungen und
semantische Doppelungen genügen nicht. Ablauf und Begründung stehen in
`VERSION_2_5_3.md`.

`report-v3.0` bleibt ADHS-ZEBRA-evidenzgebunden, löst die freie
Dreiklassenentscheidung aber in zwei überwachte ordinale Grenzen auf. Ein
zusätzlicher Qwen-Aufruf extrahiert zunächst ausschließlich strukturierte
Evidenz ohne Rating. Ein kleines, nach `case_id` gruppiert validiertes Modell
schätzt danach `P(y >= 1)` und `P(y = 2 | y >= 1)`. Nur Widersprüche,
schwellennahe Entscheidungen, Klasse-2-Konflikte und Evidenz-Sicherheitsfälle
werden noch einmal kriterienspezifisch durch Qwen beurteilt. Kompetenzen
bleiben unverändert aus V2.5.3. Alle Schritte und die versiegelten
V3-Entwicklungslockboxes stehen in `VERSION_3_0.md`.

V2.1 bis V2.5.3 deaktivieren den Qwen-Thinking-Modus und fordern den API-JSON-Modus
an. Dadurch wird verhindert, dass das Ausgabelimit für internes Reasoning
verbraucht wird und anschließend `content: null` zurückkommt.

| Pipeline | Zweck | Input an Qwen | Ergebnis |
|---|---|---|---|
| `sentence-v1` | Web-Demo und bisherige Baseline | Satzbatches | Annotationen plus Max-Pooling |
| `report-v2` | reproduzierbare V2.1-Baseline | vollständiges Zeugnis | Ratings plus von Qwen kopierte Zitate |
| `report-v2.2` | robuste Offline-Evaluation | vollständiges Zeugnis mit exakten Segment-IDs | Ratings plus vom Code aufgelöste Originalbelege |
| `report-v2.3` | kontrollierte Kompetenzrevision | V2.2-Segmente plus ADHS-ZEBRA-Regeln A-K | unveränderte exakte Belege plus enger abgegrenzte Kompetenzratings |
| `report-v2.4` | hybride Recall-Korrektur | V2.3 plus fünf gezielt erweiterte Kompetenzregeln | exakte Belege plus ausbalancierte Kompetenzratings |
| `report-v2.5` | zweistufiges Retrieval und Rating | vollständiger Text nur in Stufe 1; kriterienspezifische Kandidaten in Stufe 2 | getrennt auditierbare Evidenzauswahl, Ratings und exakte Belege |
| `report-v2.5.1` | Variante D nach V2.5-Fehleranalyse | vollständiger ID-segmentierter Text plus offizieller Markerleitfaden in einer Ratingstufe | neu kalibrierte Ratings plus exakte Originalbelege ohne Retrieval-Flaschenhals |
| `report-v2.5.2` | Kompetenz-Präzisierung nach V2.5.1 | unveränderter V2.5.1-Ganztextpfad plus direkte A-K-Kompetenzgrenzen | unveränderte Symptomarchitektur plus weniger Kompetenz-Mehrfachzuordnungen |
| `report-v2.5.3` | Schweregrad-Kalibrierung nach V2.5.2 | unveränderter V2.5.2-Ganztextpfad plus operationalisierte kumulative Klasse-2-Regel | unveränderte Kompetenzen plus explizite Prüfung verteilter Schweregradsignale |
| `report-v3.0` | evidenzgebundener Ordinal-Hybrid | ratingfreie Ganztextevidenz, projizierte Embeddings und V2.5.3-Baseline | kalibrierte ordinale Ratings, selektive Konfliktentscheidung und Review-Priorität |

Alle Pipeline- und Promptversionen müssen unterschiedliche Run-IDs verwenden. Der
Runner bricht ab, falls dieselbe Run-ID in einer Datei bereits zu einer anderen
Pipeline gehört.

## 5. V2.4 zunächst auf denselben 50 Entwicklungszeugnissen testen

Auf der 1-GB-VM sollte nicht gleichzeitig Uvicorn und ein zweiter spaCy-Prozess
laufen. Für längere Evaluationsläufe daher die Website kurz stoppen und den
Backend-Container als einmaligen Job starten:

```bash
docker compose stop caddy frontend backend
```

Zuerst Auswahl und Anzahl kontrollieren, ohne API-Aufruf:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend python -m evaluation.run_qwen --pipeline report-v2.4 --stage technical_10 --run-id qwen35-report-v2-4-smoke --output /code/evaluation_results/smoke_qwen35_report_v2_4.jsonl --dry-run
```

Danach genau ein Zeugnis als API-Smoke-Test ausführen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend python -m evaluation.run_qwen --pipeline report-v2.4 --stage technical_10 --limit 1 --max-attempts 1 --run-id qwen35-report-v2-4-smoke --output /code/evaluation_results/smoke_qwen35_report_v2_4.jsonl
```

Wenn `[1/1] OK` erscheint, alle 50 Entwicklungszeugnisse konsistent neu mit
V2.4 ausführen. Unterschiedliche Versionen werden nicht in derselben Run-ID oder Datei
vermischt:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend python -m evaluation.run_qwen --pipeline report-v2.4 --stage format_50 --run-id qwen35-report-v2-4 --output /code/evaluation_results/development_qwen35_report_v2_4.jsonl
```

Danach Rohmetriken und Fehlerdiagnostik berechnen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend python -m evaluation.calculate_metrics --labels /code/evaluation_data/prepared/labels.csv --results /code/evaluation_results/development_qwen35_report_v2_4.jsonl --run-id qwen35-report-v2-4 --stage format_50 --output-dir /code/evaluation_results/metrics_format50_qwen35_report_v2_4_raw --bootstrap-replicates 1000
```

Die auf V2.2 gewählten Schwellen von 0,6 für Symptome und 0,8 für Kompetenzen
werden unverändert übertragen und **nicht erneut optimiert**. Die mitgelieferte
Konfiguration dokumentiert diese Herkunft und ist auf die V2.4-Promptversion
festgelegt:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend python -m evaluation.calculate_metrics --labels /code/evaluation_data/prepared/labels.csv --results /code/evaluation_results/development_qwen35_report_v2_4.jsonl --run-id qwen35-report-v2-4 --stage format_50 --threshold-config /code/evaluation_results/threshold_config_report_v2_4_fixed.json --output-dir /code/evaluation_results/metrics_format50_qwen35_report_v2_4_thresholded --bootstrap-replicates 1000
```

Danach Roh- und Schwellenmetriken vergleichen. Den `pilot_200`-Lauf erst
starten, wenn die Kompetenz-Precision steigt, ohne dass der positive Recall
unvertretbar einbricht.

Nach jedem Zeugnis wird eine vollständige JSONL-Zeile geschrieben, geflusht
und mit `fsync` auf den Datenträger übertragen. Derselbe Befehl kann nach
Abbruch wiederholt werden; bereits erfolgreiche `report_id`-Werte werden für
denselben `run-id` übersprungen. Fehlgeschlagene Zeugnisse werden beim nächsten
Start erneut versucht.

Wenn Prompt, Regeln oder Validierung geändert werden, immer eine neue Run-ID
und eine neue Ergebnisdatei benutzen, beispielsweise `qwen35-report-v3`. Nie
Resultate zweier Promptversionen vermischen. `criterion_details` und
`raw_model_response`, `evidence_ids`, exakte Belegtexte und Zeichenpositionen in
jeder erfolgreichen JSONL-Zeile machen die Bewertung nachträglich prüfbar.

Erst nach dem V2.2/V2.3/V2.4-Vergleich auf `format_50` folgt `pilot_200`. Prompt,
Regeln, Modell und Nachverarbeitung werden danach eingefroren.

## 6. Historische V2.2-Schwellenanalyse

V2.2 speichert pro Kriterium zusätzlich die Modell-Confidence. Auf den 50
Entwicklungszeugnissen wird geprüft, ob insbesondere ein höherer
Kompetenz-Schwellenwert die vielen falsch positiven Kompetenzen reduziert. Das
Skript durchsucht beide Schwellen in 0,1-Schritten und optimiert den Mittelwert
der beiden Macro-F1-Werte. Standardmäßig darf der Kompetenz-Recall dabei nicht
unter 70 % fallen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend python -m evaluation.tune_confidence_thresholds --labels /code/evaluation_data/prepared/labels.csv --results /code/evaluation_results/development_qwen35_report_v2_2.jsonl --run-id qwen35-report-v2-2 --split development --stage format_50 --min-competence-recall 0.70 --output-dir /code/evaluation_results/thresholds_qwen35_report_v2_2
```

Das Ergebnis steht in `threshold_config.json`; die komplette Suche steht in
`threshold_grid.csv`. `competence_threshold_tradeoff.csv` zeigt zusätzlich nur
die Kompetenzschwellen bei unveränderter Symptomschwelle und enthält Precision,
Recall, False Positives und False Negatives. Das Skript verweigert eine
Optimierung auf dem Testsatz.
Die Schwellen sind reine Nachverarbeitung: Roh-Ratings, Confidences und Belege
in der JSONL-Datei werden nicht überschrieben. Falls die gewählten Schwellen
keinen überzeugenden und plausiblen Entwicklungsgewinn liefern, wird ohne
`--threshold-config` ausgewertet.

Diese Suche dokumentiert die Herleitung der Werte 0,6 und 0,8. Sie wird für
V2.3 und V2.4 nicht erneut ausgeführt. V2.4 verwendet die feste Datei
`evaluation_results/threshold_config_report_v2_4_fixed.json` aus Abschnitt 5.

Die Wirkung der vorgeschlagenen Schwellen auf denselben 50 Fällen wird separat
berechnet; die Rohdatei bleibt unverändert:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend python -m evaluation.calculate_metrics --labels /code/evaluation_data/prepared/labels.csv --results /code/evaluation_results/development_qwen35_report_v2_2.jsonl --run-id qwen35-report-v2-2 --stage format_50 --threshold-config /code/evaluation_results/thresholds_qwen35_report_v2_2/threshold_config.json --output-dir /code/evaluation_results/metrics_format50_qwen35_report_v2_2_thresholded --bootstrap-replicates 1000
```

Wenn Prompt und Schwellen nach dem 50er-Vergleich akzeptiert sind, folgt die
zusätzliche Entwicklungsstufe `pilot_200`:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend python -m evaluation.run_qwen --pipeline report-v2.4 --stage pilot_200 --run-id qwen35-report-v2-4 --output /code/evaluation_results/development_qwen35_report_v2_4.jsonl
```

Anschließend die Website wieder starten:

```bash
docker compose up -d
```

## 7. Bestehende V1-Mehrfachlabel-Aggregation

Die gemeinsame Funktion
`backend/app/core/max_pool_scoring.py::aggregate_criterion_ratings` verarbeitet
alle mit `|` getrennten Subkategorien einer Satzantwort. Für Symptome wird je
Kriterium der höchste Schweregrad übernommen; Kompetenzen werden auf 1 gesetzt,
sobald mindestens ein zugehöriges Label vorkommt. Webanwendung und Evaluation
verwenden dieselbe Funktion.

Diese Aggregation gilt nur für `sentence-v1`. `report-v2`, `report-v2.2`,
`report-v2.3`, `report-v2.4`, `report-v2.5`, `report-v2.5.1` und
`report-v2.5.2` sowie `report-v2.5.3`
liefern bereits eine vollständige Kriterienmatrix und verwenden deshalb kein
Satz-Max-Pooling.

## 8. Wo die Metriken implementiert sind

Der vollständige Code liegt in:

```text
backend/evaluation/calculate_metrics.py
```

Nach Abschluss von `pilot_200` werden Prompt und Nachverarbeitung eingefroren.
Erst dann den finalen Testsatz mit einer eigenen Run-ID genau einmal ausführen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend python -m evaluation.run_qwen --pipeline report-v2.4 --stage final_test --run-id qwen35-report-final-v2-4 --output /code/evaluation_results/final_qwen35_report_v2_4.jsonl

docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend python -m evaluation.calculate_metrics --labels /code/evaluation_data/prepared/labels.csv --results /code/evaluation_results/final_qwen35_report_v2_4.jsonl --run-id qwen35-report-final-v2-4 --split test --threshold-config /code/evaluation_results/threshold_config_report_v2_4_fixed.json --output-dir /code/evaluation_results/final_metrics_qwen35_report_v2_4 --bootstrap-replicates 1000
```

Der Befehl meldet, wenn im ausgewählten Umfang noch Zeugnisse ohne erfolgreiche
Vorhersage fehlen. Finale Kennzahlen erst verwenden, wenn
`complete_for_selected_scope` in `metrics_summary.json` auf `true` steht.

### Ausgabedateien und Bedeutung

| Datei | Inhalt |
|---|---|
| `predictions_long.csv` | Goldwert, Rohvorhersage, ggf. geschwellte Vorhersage, Confidence und Evidenz je Kriterium |
| `overall_metrics.csv` | Accuracy, Balanced Accuracy, Macro-F1, Kappa und Klassenmetriken getrennt nach Skala |
| `per_criterion_metrics.csv` | dieselben Metriken für jedes einzelne der 22 Kriterien |
| `error_transitions.csv` | Anzahl und Rate von `2->0`, `2->1` und `1->0`, insgesamt und je Symptomkriterium |
| `criterion_error_analysis.csv` | direkt sortierbare Fehlerzahlen je Kriterium; Kompetenz-Fehlalarme stehen mit eigenem Rang bereit |
| `confidence_diagnostics.csv` | Confidence-Verteilungen für richtige, falsch positive, falsch negative sowie über-/unterschätzte Vorhersagen |
| `diagnosis_group_metrics.csv` | Metriken je Diagnosegruppe und Skala; Gruppen mit weniger als fünf Fallcodes erhalten `small_n` |
| `bootstrap_ci.csv` | 95%-Konfidenzintervalle der Hauptmetriken |
| `kuhlmeier_comparison.csv` | Qwen-3.5-Ergebnis neben den publizierten Qwen-2.5-Werten |
| `metrics_summary.json` | vollständige Confusion Matrices, Vollständigkeitsprüfung und Metadaten |

### Was die zusätzlichen Auswertungen genau tun

**Metriken je Kriterium:** Für jedes Symptom- und Kompetenzkriterium werden
eigene Confusion Matrix, Accuracy, Balanced Accuracy, Macro-F1, Kappa sowie
Precision, Recall und F1 je Klasse berechnet. Kriterien ohne seltene Klasse
sind anhand ihres Supports erkennbar und dürfen nicht wie gleich große
Teiltests interpretiert werden.

**Klinisch wichtige Übergänge:** `2->0` ist ein vollständig übersehenes starkes
Symptom, `2->1` eine Unterschätzung und `1->0` ein übersehener milder Hinweis.
Neben der Anzahl wird durch die Zahl der tatsächlich vorhandenen Ausgangsklasse
geteilt. Dadurch ist zum Beispiel die `2->0`-Rate zwischen Kriterien mit
unterschiedlich vielen schweren Fällen vergleichbar.

**Diagnosegruppen:** Die Modellleistung wird nach `D` aufgeteilt, die Diagnose
wird aber weder an Qwen übergeben noch als Kriteriums-Ground-Truth verwendet.
Dies ist eine sekundäre Fehleranalyse, kein Test der Diagnosestellung. Sehr
kleine Gruppen werden markiert und nur deskriptiv berichtet.

**Cluster-Bootstrap:** Es werden nicht einzelne Kriterien unabhängig gezogen.
Stattdessen werden komplette Fallcodes `C` mit Zurücklegen gezogen; alle
Zeugnisse und Kriterien eines gezogenen Fallcodes bleiben zusammen. Aus 1.000
Wiederholungen werden das 2,5- und 97,5-Perzentil als 95%-Intervall bestimmt.
Das berücksichtigt die Abhängigkeit mehrerer Zeugnisse und Kriterien derselben
Person wesentlich besser als ein Bootstrap einzelner Tabellenzeilen.

Die Kuhlmeier-Werte bleiben ein externer Referenzwert, solange nicht exakt
derselbe Testsatz, dasselbe Kriterienmapping und dieselbe Promptkonfiguration
verwendet werden.
