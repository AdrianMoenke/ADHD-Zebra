# Report-Pipeline V2.5.1 - Variante D

Stand: 23. Juli 2026

`report-v2.5.1` ist eine kontrollierte Ablation:

> vollständiger Zeugnistext plus am offiziellen Markerleitfaden neu
> kalibrierte Ratinglogik

V2.1 bis V2.5 bleiben unverändert und reproduzierbar. Die Web-Demo verwendet
weiterhin `sentence-v1`; OCR, Bulkupload, Review-Modi, Browserhistorie und
Frontend wurden nicht verändert.

## Architekturänderung

V2.5.1 verwendet pro Zeugnis genau einen Modellaufruf. Der vollständige Text
steht dem Modell in Originalreihenfolge als `E001`, `E002`, ... zur Verfügung.
Das Modell bewertet alle 22 Kriterien und gibt nur IDs zurück. Der bestehende
Python-Validator:

- verlangt alle 22 Kriterien genau einmal;
- lehnt unbekannte IDs und positive Ratings ohne ID ab;
- löst IDs auf exakten Originaltext und Zeichenpositionen auf;
- speichert Promptversion, Rohantwort, Kriterienwerte, Confidence und Belege;
- verändert V2.2 bis V2.5 nicht.

Es gibt in V2.5.1 keine vorgeschaltete Kandidatenauswahl. Damit kann das Rating
den vollständigen Kontext nutzen und indirekte Marker nicht bereits vor der
Entscheidung verlieren.

## Begründung jeder inhaltlichen Promptänderung

### 1. Vollständiger Kontext statt V2.5-Evidenzauswahl

Die gepaarte `format_50`-Analyse ordnete 11 neu entstandene
Symptomregressionen einer leeren oder ungeeigneten Evidenzauswahl zu. Unter
allen noch falschen V2.5-Symptomen hatten 46 positive Goldfälle gar keine
Kandidatenevidenz. Die zweite Stufe konnte diese Verluste prinzipbedingt nicht
korrigieren. V2.5.1 entfernt deshalb nur für die neue Pipeline diesen
Flaschenhals.

### 2. Direkte und indirekte Marker aus Supplement 4

V2.5 verlangte bei mehreren Kriterien zu direkte Wörter. Supplement 4 nennt
zusätzlich diplomatische und indirekte Zeugnissprache. V2.5.1 bildet deshalb
für alle elf Symptomkriterien direkte und indirekte Marker ab. Besonders
relevant sind:

- `Nicht zuhören`: auch Träumerei, gedankliche Abwesenheit, verpasste Hinweise
  und verzögerter Aufgabeneinstieg;
- `Vergesslichkeit`: auch wiederholte Erinnerungen, Schwierigkeiten mit
  Routinen und mehrstufigen Anweisungen;
- `Gegenstände verlieren`: auch wiederholt fehlende, auszuleihende oder nicht
  vollständig verfügbare Materialien;
- `Planlose Aufgabenorganisation`: auch fehlende Materialien, Zeitprobleme,
  ungeordnete Unterlagen, Starthilfe und mangelnde Selbstständigkeit;
- `Aufgaben nicht fertig bekommen`: auch verlorene Arbeitszeit,
  unterbrochenes Dranbleiben und wiederholte Impulse zum Fertigstellen.

Unspezifische Kritik, reine Fachleistung und Diagnoseannahmen bleiben
ausgeschlossen, damit die Recall-Korrektur nicht zu beliebiger Übertragung
führt.

### 3. Offizielle Überschneidungen statt künstlicher Exklusivität

Supplement 4 ordnet einzelne Formulierungen mehreren Konstrukten zu. Fehlende
Materialien können beispielsweise Organisation, Verlieren oder
Vergesslichkeit betreffen; verpasste Hinweise können Aufmerksamkeit und
Zuhören betreffen. V2.5.1 erlaubt dieselbe ID für mehrere Kriterien, sofern der
Wortlaut jeden Marker inhaltlich trägt. Das ist keine freie Mehrfachzuordnung:
Jede verwendete ID muss das konkrete Kriterium tatsächlich stützen.

### 4. Neu kalibrierte Klasse 1 und 2

V2.5 erzeugte 21 Symptomfehler `2 -> 1`; 12 davon waren neue Regressionen
gegenüber V2.4. Die V2.5-Regel verlangte eine deutliche Ausprägung im einzelnen
Wortlaut und erklärte mehrere schwächere Belege ausdrücklich für nicht
ausreichend. V2.5.1 bewertet deshalb das Gesamtbild:

- Klasse 1: leichter, abgeschwächter, gelegentlicher, kontextbegrenzter oder
  indirekter Hinweis ohne insgesamt klar starke Ausprägung;
- Klasse 2: explizite Stärke oder Häufigkeit, Persistenz, wiederholter
  Unterstützungsbedarf, funktionale Beeinträchtigung oder mehrere
  konsistente, gemeinsam deutliche Belege.

Ein einzelnes Verstärkungswort ist nicht erforderlich. Umgekehrt begründet die
bloße Anzahl doppelter oder unspezifischer Segmente keine Klasse 2.
Abschwächungen wie `manchmal`, `noch` oder `teilweise` erzwingen nicht
automatisch Klasse 1, wenn der übrige Bericht deutliche Persistenz,
Hilfebedarf oder Beeinträchtigung zeigt.

### 5. Kompetenz `Arbeitet gerne`

V2.5 schloss Fachinteresse, Freude, Fleiß und Beteiligung weitgehend aus.
Supplement 4 nennt begeisterte Mitarbeit ausdrücklich als Kompetenzmarker; in
der dokumentierten Goldpraxis werden Interesse an schulischen Aufgaben,
Fleiß, rege Mitarbeit und fachbezogene Arbeitsfreude positiv codiert.
V2.5.1 lässt diese Marker wieder zu. Gute Noten, Begabung, kreative Ideen oder
reine Fachleistung ohne Interesse, Freude, Fleiß, Einsatz, Motivation oder
Mitarbeit bleiben ausgeschlossen. Die übrigen nützlichen
Kompetenzabgrenzungen aus V2.4 bleiben erhalten.

## Unverändert

- Modell `kit.qwen3.5-397b-A17b`, Temperatur `0.0`, JSON-Modus und
  deaktiviertes Thinking;
- exakte ID-basierte Evidenzauflösung;
- patientenbezogene Entwicklungsstufen;
- persistentes Append, Flush und `fsync` nach jedem Zeugnis;
- Resume nur für dieselbe Run-ID und Pipeline;
- rohe Ratings bleiben von späteren Schwellen getrennt;
- Web-Demo, Bulkupload und Browser-Sitzungshistorie;
- kein Zugriff auf `final_test`.

## Lokale Verifikation

Vor der Paketierung wurden ohne Modellaufruf ausgeführt:

- `python3 -m compileall -q app evaluation tests`;
- 32 Unit-Tests, einschließlich Ganztextprompt, Markerabdeckung,
  kumulierter Evidenzauflösung und Erhalt von V2.5;
- lokaler Runner-Dry-Run für genau einen `technical_10`-Fall mit
  `--pipeline report-v2.5.1`;
- `npm ci` und produktiver Frontend-Build mit TypeScript und Vite.

Alle Prüfungen waren erfolgreich. Der Dry-Run bestätigte Pipeline,
Entwicklungs-Split, Stage, neue Run-ID und genau einen ausgewählten Bericht,
ohne die KI-Toolbox aufzurufen oder eine Ergebnisdatei anzulegen.

## VM-Installation

Das ZIP wird lokal in PowerShell übertragen:

```powershell
scp -i "$env:USERPROFILE\.ssh\id_ed25519" `
  ".\ADHS_Analyse_bwCloud_Demo_V2_5_1_VM.zip" `
  "ubuntu@adhs-demo.ka-6baa0d83.vm.ka.bwcloud-os-instance.de:/home/ubuntu/"
```

Danach per SSH:

```powershell
ssh -i "$env:USERPROFILE\.ssh\id_ed25519" ubuntu@adhs-demo.ka-6baa0d83.vm.ka.bwcloud-os-instance.de
```

Auf der VM werden vorhandene `.env`-, Entwicklungsdaten- und Ergebnisdateien
nicht gelöscht. Das neue ZIP enthält keine Geheimnisse und keinen finalen
Testsatz.

```bash
cd /home/ubuntu
unzip -o ADHS_Analyse_bwCloud_Demo_V2_5_1_VM.zip
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo

docker compose stop caddy frontend backend
docker compose build backend
```

## Genau ein Smoke-Test

Dieser Befehl führt genau ein Zeugnis aus `technical_10` aus. Run-ID und
Ergebnisdatei sind neu und dürfen für eine veränderte Pipeline nicht
wiederverwendet werden.

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.5.1 \
  --stage technical_10 \
  --split development \
  --limit 1 \
  --max-attempts 2 \
  --retry-wait 10 \
  --run-id qwen35-report-v2-5-1-smoke-20260723a \
  --output /code/evaluation_results/smoke_qwen35_report_v2_5_1_20260723a.jsonl
```

Nur wenn `[1/1] OK` erscheint, folgt `format_50`.

## Anschließend `format_50`

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.5.1 \
  --stage format_50 \
  --split development \
  --max-attempts 3 \
  --retry-wait 10 \
  --run-id qwen35-report-v2-5-1-format50-20260723a \
  --output /code/evaluation_results/format50_qwen35_report_v2_5_1_20260723a.jsonl
```

Danach ausschließlich die rohen Metriken berechnen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.calculate_metrics \
  --labels /code/evaluation_data/prepared/labels.csv \
  --results /code/evaluation_results/format50_qwen35_report_v2_5_1_20260723a.jsonl \
  --run-id qwen35-report-v2-5-1-format50-20260723a \
  --stage format_50 \
  --split development \
  --output-dir /code/evaluation_results/metrics_format50_qwen35_report_v2_5_1_20260723a_raw \
  --bootstrap-replicates 1000
```

Website anschließend wieder starten:

```bash
docker compose up -d
```

## Entscheidung nach `format_50`

Die Pipeline wird nur akzeptiert, wenn die rohen Werte folgende vorab
festgelegten Bedingungen erfüllen:

- Symptom-Macro-F1 mindestens `0,5839`;
- Klasse-2-Recall mindestens `0,50`;
- Klasse-2-Precision mindestens `0,60`;
- keine erhebliche Verschlechterung der Kompetenzskala.

Vor dieser Prüfung keinen `pilot_200`, keine Schwellenoptimierung und keinen
`final_test` starten.
