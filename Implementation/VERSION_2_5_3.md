# Report-Pipeline V2.5.3 - Schweregrad-Kalibrierung

Stand: 23. Juli 2026

`report-v2.5.3` ist eine kontrollierte Folgevariante von V2.5.2:

> unveränderte V2.5.2-Ganztext- und Kompetenzlogik plus operationalisierte
> kumulative Symptomklasse-2-Regel

V2.1 bis V2.5.2 bleiben unverändert und reproduzierbar. Die Web-Demo verwendet
weiterhin `sentence-v1`; OCR, Bulkupload, Review-Modi, Browserhistorie und
Frontend wurden nicht verändert.

## Entscheidung nach V2.5.2

V2.5.2 reparierte die Kompetenzverschlechterung von V2.5.1:

| Kompetenzmetrik | V2.4 | V2.5.1 | V2.5.2 |
|---|---:|---:|---:|
| Macro-F1 | 0,6514 | 0,6122 | 0,6543 |
| Accuracy | 0,7709 | 0,7200 | 0,7927 |

Der gepaarte Gewinn von V2.5.2 gegenüber V2.5.1 war stabil:

- Macro-F1: `+0,0422`, 95%-KI `+0,0163` bis `+0,0692`;
- Accuracy: `+0,0727`, 95%-KI `+0,0482` bis `+0,0983`;
- False Positives: `146 -> 97`.

Die Kompetenzlogik von V2.5.2 wird deshalb vollständig eingefroren.

Auf der Symptomskala blieb V2.5.2 über der V2.4-Baseline, verfehlte aber das
vorab festgelegte Klasse-2-Recall-Ziel um genau einen Treffer:

| Symptommetrik | V2.4 | V2.5.1 | V2.5.2 |
|---|---:|---:|---:|
| Macro-F1 | 0,5839 | 0,6096 | 0,6024 |
| Balanced Accuracy | 0,5834 | 0,6281 | 0,6204 |
| Kappa | 0,4309 | 0,4532 | 0,4451 |
| Klasse-2-Recall | 0,4364 | 0,4909 | 0,4909 |
| Klasse-2-Precision | 0,6486 | 0,6750 | 0,6585 |

Von 55 schweren Goldfällen bewertete V2.5.2:

- 27 korrekt als Klasse 2;
- 20 zu niedrig als Klasse 1;
- 8 fälschlich als Klasse 0.

Ein zusätzlicher Klasse-2-Treffer ergibt `28/55 = 0,5091` und erfüllt damit
das Mindestziel von `0,50`.

## Reale Fehlerbegründung

Mehrere der verbliebenen `2 -> 1`-Fälle enthielten bereits im offiziellen
Markerleitfaden vorgesehene Schweregradsignale, die über den Bericht verteilt
waren:

- zunehmende beziehungsweise wiederkehrende Unterbrechung des Lernprozesses;
- kurze Konzentrationsphasen zusammen mit Ablenkbarkeit und Träumerei;
- stark wechselhafte Mitarbeit in Abhängigkeit von Interesse oder Stimmung;
- wiederholt nötige Erklärungen, persönliche Hilfe oder Impulse;
- verlorene Arbeitszeit und unvollständige Bearbeitung;
- mehrere konsistente Impulsivitätsmarker im selben Zeugnis.

Die V2.5.2-Regel erlaubte solche Kumulation zwar abstrakt, erklärte aber nicht
operational, welche Kombination aus mehreren Belegen Klasse 2 tragen soll.
Eine Wiederholung desselben Laufs wäre deshalb keine kontrollierte
Weiterentwicklung, sondern würde die Freigabe von Laufvariation abhängig
machen.

## Isolierte Änderung

V2.5.3 erzeugt zunächst den vollständigen V2.5.2-Prompt und ändert danach
ausschließlich:

1. die Versionskennung;
2. die Definition von Symptomklasse 2;
3. die vier allgemeinen Entscheidungsregeln zur Symptomklasse 2.

Unverändert bleiben:

- Systemprompt und Ein-Aufruf-Ganztextarchitektur;
- alle elf kriterienspezifischen Symptommarker und Abgrenzungen;
- Symptomklassen 0 und 1;
- sämtliche Kompetenz-Ratings und Kompetenzleitfäden aus V2.5.2;
- Ausgabeformat, Evidenzkatalog und Reihenfolge der 22 Kriterien;
- exakte Evidenz-IDs, Originaltexte und Zeichenpositionen.

## Operationalisierte Klasse-2-Regel

V2.5.3 prüft zwei zulässige Wege zu Symptomklasse 2:

1. Ein einzelner kriterienspezifischer Beleg zeigt bereits klare Stärke,
   Häufigkeit, Persistenz, wiederholten Unterstützungsbedarf oder funktionale
   Beeinträchtigung.
2. Mindestens zwei voneinander unabhängige, nicht nur semantisch doppelte und
   kriterienspezifische Belege bilden gemeinsam ein konsistentes Muster.
   Mindestens einer davon zeigt Wiederholung, Persistenz, wiederholten
   Hilfebedarf oder eine konkrete funktionale Auswirkung.

Beim zweiten Weg muss kein einzelnes Segment für sich allein deutlich
formuliert sein. Das Modell muss alle für die Kumulation entscheidenden
`evidence_ids` zurückgeben.

Als Schweregradsignale werden neben ausdrücklichen Häufigkeitswörtern auch
wiederholt nötige Erklärungen oder Hilfe, anhaltend kurze
Konzentrationsphasen, konsistent wechselhaftes Verhalten sowie
wiederkehrender Zeit- oder Aufgabenverlust berücksichtigt, sofern der Wortlaut
das konkrete Kriterium trägt.

## Präzisionsgrenzen

V2.5.3 stuft nicht automatisch hoch:

- einen isolierten schwachen Hinweis;
- eine einmalige Abschwächung;
- das Wort `unruhig` ohne weiteren motorischen Kontext;
- eine einzelne allgemeine Verbesserungsempfehlung;
- mehrere unspezifische, unpassende oder semantisch doppelte Segmente.

Damit bleibt die Klasse-2-Precision-Anforderung von mindestens `0,60`
ausdrücklich Teil der Freigabeentscheidung.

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
- 39 Unit-Tests, einschließlich isolierter Klasse-2-Änderung,
  unveränderter V2.5.2-Marker und Kompetenzen sowie exakter ID-Auflösung;
- SHA-256-Vergleich der unveränderten V2.5.1- und V2.5.2-Prompts;
- lokaler Runner-Dry-Run für genau einen `technical_10`-Fall mit
  `--pipeline report-v2.5.3`;
- produktiver Frontend-Build mit TypeScript und Vite.

Der Dry-Run bestätigt Pipeline, Development-Split, Stage, neue Run-ID und
genau einen ausgewählten Bericht, ohne die KI-Toolbox aufzurufen oder eine
Ergebnisdatei anzulegen.

## VM-Installation

Das ZIP wird lokal in PowerShell übertragen:

```powershell
scp -i "$env:USERPROFILE\.ssh\id_ed25519" `
  "$env:USERPROFILE\Downloads\ADHS_Analyse_bwCloud_Demo_V2_5_3_VM.zip" `
  "ubuntu@adhs-demo.ka-6baa0d83.vm.ka.bwcloud-os-instance.de:/home/ubuntu/"

ssh -i "$env:USERPROFILE\.ssh\id_ed25519" `
  ubuntu@adhs-demo.ka-6baa0d83.vm.ka.bwcloud-os-instance.de
```

Auf der VM:

```bash
cd /home/ubuntu
unzip -o ADHS_Analyse_bwCloud_Demo_V2_5_3_VM.zip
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
  --pipeline report-v2.5.3 \
  --stage technical_10 \
  --split development \
  --limit 1 \
  --max-attempts 2 \
  --retry-wait 10 \
  --run-id qwen35-report-v2-5-3-smoke-20260723a \
  --output /code/evaluation_results/smoke_qwen35_report_v2_5_3_20260723a.jsonl
```

Nur wenn `[1/1] OK` erscheint, folgt `format_50`.

## Anschließend dieselben `format_50`-Fälle

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.run_qwen \
  --pipeline report-v2.5.3 \
  --stage format_50 \
  --split development \
  --max-attempts 3 \
  --retry-wait 10 \
  --run-id qwen35-report-v2-5-3-format50-20260723a \
  --output /code/evaluation_results/format50_qwen35_report_v2_5_3_20260723a.jsonl
```

Danach ausschließlich die rohen Metriken berechnen:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.calculate_metrics \
  --labels /code/evaluation_data/prepared/labels.csv \
  --results /code/evaluation_results/format50_qwen35_report_v2_5_3_20260723a.jsonl \
  --run-id qwen35-report-v2-5-3-format50-20260723a \
  --stage format_50 \
  --split development \
  --output-dir /code/evaluation_results/metrics_format50_qwen35_report_v2_5_3_20260723a_raw \
  --bootstrap-replicates 1000
```

Website anschließend wieder starten:

```bash
docker compose up -d
```

Vor der Auswertung von V2.5.3 keinen `pilot_200`, keine Schwellenoptimierung
und keinen `final_test` starten.
