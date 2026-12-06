# Report-Pipeline V2.5.2 - Kompetenz-Präzisierung

Stand: 23. Juli 2026

`report-v2.5.2` ist eine kontrollierte Folgevariante von V2.5.1:

> unveränderte V2.5.1-Symptomlogik plus strikt kriterienspezifische
> Kompetenzzuordnung

V2.1 bis V2.5.1 bleiben unverändert und reproduzierbar. Die Web-Demo verwendet
weiterhin `sentence-v1`; OCR, Bulkupload, Review-Modi, Browserhistorie und
Frontend wurden nicht verändert.

## Entscheidung nach V2.5.1

V2.5.1 verbesserte die Symptomskala gegenüber V2.4 und V2.5:

| Symptommetrik | V2.4 | V2.5 | V2.5.1 |
|---|---:|---:|---:|
| Macro-F1 | 0,5839 | 0,5064 | 0,6096 |
| Balanced Accuracy | 0,5834 | 0,4804 | 0,6281 |
| Kappa | 0,4309 | 0,3621 | 0,4532 |
| Klasse-2-Recall | 0,4364 | 0,2545 | 0,4909 |
| Klasse-2-Precision | 0,6486 | 0,6364 | 0,6750 |

Der Klasse-2-Recall verfehlte das vorab festgelegte Ziel von `0,50` um genau
einen Treffer. Die Symptomarchitektur wird deshalb nicht erneut verändert.

Auf der Kompetenzskala fiel der Macro-F1 von `0,6514` bei V2.4 auf `0,6122`
bei V2.5.1. Die gepaarte Differenz betrug `-0,0393` mit einem
95%-Bootstrap-Konfidenzintervall von `-0,0749` bis `-0,0040`. Die
Verschlechterung konzentrierte sich auf zu großzügige Mehrfachzuordnungen:

- `Fokussiertes Arbeiten`: 19 False Positives statt 4 bei V2.4;
- `Psychomotorische Ausgeglichenheit`: 8 statt 3;
- `Altersangemessenes verbales Verhalten`: 13 statt 9.

## Isolierte Änderung

V2.5.2 behält von V2.5.1 unverändert:

- einen Modellaufruf mit dem vollständigen ID-segmentierten Zeugnis;
- alle elf kriterienspezifischen Symptommarker;
- die Symptomklassen 0, 1 und 2;
- kumulative Klasse-2-Logik aus Stärke, Häufigkeit, Persistenz,
  Unterstützungsbedarf und Beeinträchtigung;
- exakte Evidenz-IDs, Originaltexte und Zeichenpositionen;
- den breiten offiziellen Kompetenzmarker `Arbeitet gerne`, einschließlich
  ausdrücklich beschriebenem Interesse, Freude, Fleiß, Einsatz, Motivation,
  Engagement und aktiver Mitarbeit.

Geändert wird ausschließlich die Kompetenzzuordnung:

1. Indirekte, euphemistische Interpretation gilt primär für Symptome.
2. Positive Kompetenz erfordert einen Wortlaut, der das konkrete
   altersangemessene A-K-Gegenkriterium selbst trägt.
3. Ein Segment darf mehrere Kompetenzen nur belegen, wenn jeder einzelne
   positive Verhaltensaspekt direkt beschrieben ist.
4. Drei in der realen Fehleranalyse auffällige Grenzen werden explizit
   präzisiert.

### C - Aktives Zuhören

Zulässig bleiben direkte Aussagen zu aufmerksamem Zuhören, Reaktion auf
Ansprache sowie bewusstem Aufnehmen von Hinweisen und Arbeitsanweisungen.

Nicht mehr übertragen werden:

- allgemeine Konzentration oder Aufmerksamkeit;
- stilles oder interessiertes Folgen des Unterrichts;
- aktive Mitarbeit und bloße Unterrichtsbeteiligung;
- Fachverständnis, Inhaltszusammenfassung oder gute Leistung.

Diese Begrenzung folgt den V2.5.1-Fehlalarmen, in denen allgemeine
Aufmerksamkeit, Mitarbeit oder Fachverständnis als aktives Zuhören codiert
wurden.

### J - Motorische Aktivitätssteuerung

Zulässig bleiben direkte Aussagen zu ruhigem Sitzen, Am-Platz-Bleiben,
körperlich ruhiger Arbeitshaltung oder situationsangemessen kontrollierter
Bewegung.

Nicht mehr übertragen werden:

- ruhige, stille, zurückhaltende, ausgeglichene oder besonnene Persönlichkeit;
- leises Sprechen oder soziale Unauffälligkeit;
- allgemeine Konzentration;
- die Formulierung, sich bei einer Aufgabe mehr Ruhe zu nehmen.

Diese Grenze entspricht dem offiziellen motorischen Gegenkriterium und
verhindert die in V2.5.1 beobachtete Übertragung von Persönlichkeit auf
Motorik.

### K - Verbale Impulskontrolle

Zulässig bleiben direkte Aussagen zum Einhalten von Gesprächsregeln,
Ausredenlassen, Abwarten sowie zu kontrollierten, reflektierten und
konstruktiven Äußerungen in Gesprächssituationen.

Nicht mehr übertragen werden:

- allgemeine Regelbefolgung und angemessenes Konfliktverhalten;
- Kooperation oder bloße Unterrichtsbeteiligung;
- gute beziehungsweise richtige Beiträge ohne Kontrollbezug;
- Vorträge, Erzählen und Inhaltswiedergabe;
- Wortschatz, altersgerechte Ausdrucksweise und klare Aussprache.

Damit werden die real beobachteten Verwechslungen von Sprachleistung,
allgemeinem Sozialverhalten und verbaler Impulskontrolle getrennt.

## Unverändert

- Modell `kit.qwen3.5-397b-A17b`, Temperatur `0.0`, JSON-Modus und
  deaktiviertes Thinking;
- persistentes Append, Flush und `fsync` nach jedem Zeugnis;
- Resume nur für dieselbe Run-ID und Pipeline;
- rohe Ratings bleiben von späteren Schwellen getrennt;
- Web-Demo, Bulkupload und Browser-Sitzungshistorie;
- kein Zugriff auf `final_test`.

## Lokale Verifikation

Vor der Paketierung wurden ohne Modellaufruf ausgeführt:

- `python3 -m compileall -q app evaluation tests`;
- 36 Unit-Tests, einschließlich identischer
  V2.5.1-/V2.5.2-Symptommarker, isolierter Änderung von genau drei
  Kompetenzleitfäden und exakter ID-Auflösung;
- separater SHA-256-Vergleich des V2.5.1-System- und User-Prompts mit dem
  ausgelieferten V2.5.1-ZIP;
- lokaler Runner-Dry-Run für genau einen `technical_10`-Fall mit
  `--pipeline report-v2.5.2`;
- `npm ci` und produktiver Frontend-Build mit TypeScript und Vite.

Alle Prüfungen waren erfolgreich. Der Dry-Run bestätigte Pipeline,
Development-Split, Stage, neue Run-ID und genau einen ausgewählten Bericht,
ohne die KI-Toolbox aufzurufen oder eine Ergebnisdatei anzulegen.

## VM-Installation

Das ZIP wird lokal in PowerShell übertragen:

```powershell
scp -i "$env:USERPROFILE\.ssh\id_ed25519" `
  ".\ADHS_Analyse_bwCloud_Demo_V2_5_2_VM.zip" `
  "ubuntu@adhs-demo.ka-6baa0d83.vm.ka.bwcloud-os-instance.de:/home/ubuntu/"

ssh -i "$env:USERPROFILE\.ssh\id_ed25519" `
  ubuntu@adhs-demo.ka-6baa0d83.vm.ka.bwcloud-os-instance.de
```

Auf der VM:

```bash
cd /home/ubuntu
unzip -o ADHS_Analyse_bwCloud_Demo_V2_5_2_VM.zip
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo

docker compose stop caddy frontend backend
docker compose build backend
```

Das ZIP enthält keine `.env`-Dateien, Geheimnisse, Entwicklungsresultate oder
finalen Testdaten. Vorhandene Dateien auf der VM werden durch das Entpacken
nicht gelöscht.

## Genau ein Smoke-Test

Run-ID und Ergebnisdatei sind neu und dürfen für eine veränderte Pipeline
nicht wiederverwendet werden.

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.5.2 \
  --stage technical_10 \
  --split development \
  --limit 1 \
  --max-attempts 2 \
  --retry-wait 10 \
  --run-id qwen35-report-v2-5-2-smoke-20260723a \
  --output /code/evaluation_results/smoke_qwen35_report_v2_5_2_20260723a.jsonl
```

Nur wenn `[1/1] OK` erscheint, folgt `format_50`.

## Anschließend dieselben `format_50`-Fälle

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.5.2 \
  --stage format_50 \
  --split development \
  --max-attempts 3 \
  --retry-wait 10 \
  --run-id qwen35-report-v2-5-2-format50-20260723a \
  --output /code/evaluation_results/format50_qwen35_report_v2_5_2_20260723a.jsonl
```

Danach ausschließlich die rohen Metriken berechnen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.calculate_metrics \
  --labels /code/evaluation_data/prepared/labels.csv \
  --results /code/evaluation_results/format50_qwen35_report_v2_5_2_20260723a.jsonl \
  --run-id qwen35-report-v2-5-2-format50-20260723a \
  --stage format_50 \
  --split development \
  --output-dir /code/evaluation_results/metrics_format50_qwen35_report_v2_5_2_20260723a_raw \
  --bootstrap-replicates 1000
```

Website anschließend wieder starten:

```bash
docker compose up -d
```

Vor der Auswertung von V2.5.2 keinen `pilot_200`, keine Schwellenoptimierung
und keinen `final_test` starten.
