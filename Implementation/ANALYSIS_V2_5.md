# Ursachenanalyse von Report-Pipeline V2.5

## Ergebnis

V2.5 scheitert nicht primär an der Leistungsfähigkeit von Qwen 3.5. Die
Pipeline wurde an mehreren Stellen enger formuliert als das offizielle
ADHS-ZEBRA-Marker- und Kodierschema und damit enger als der vorhandene
Goldstandard. Das moderne Modell setzt diese Abgrenzungen konsequent um und
erzeugt dadurch systematisch zu viele negative beziehungsweise zu niedrige
Symptombewertungen.

Die nächste sinnvolle Ablation ist daher **Variante D: vollständiger Text plus
neu kalibrierte Ratinglogik**. Die V2.5-Evidenzstufe darf nicht unverändert
weiterverwendet werden. V2.4 bleibt die eingefrorene Vergleichsbasis.

## 1. Gemessener Effekt auf `format_50`

| Symptommetrik | V2.4 thresholded | V2.5 raw | Veränderung |
|---|---:|---:|---:|
| Accuracy | 0,8091 | 0,8236 | +0,0145 |
| Balanced Accuracy | 0,5834 | 0,4804 | -0,1030 |
| Macro-F1 | 0,5839 | 0,5064 | -0,0775 |
| Kappa | 0,4309 | 0,3621 | -0,0689 |
| Klasse-2-Recall | 0,4364 | 0,2545 | -0,1818 |
| Klasse-2-Precision | 0,6486 | 0,6364 | -0,0123 |

Die höhere Accuracy entsteht durch mehr Klasse-0-Vorhersagen. Von 48
Klasse-1-Symptomen werden 34 als 0 eingestuft. Von 55 Klasse-2-Symptomen
werden 20 als 0 und 21 als 1 eingestuft.

## 2. Goldstandard-Audit der 50 Entwicklungszeugnisse

Die lokalen Quelldaten wurden mit demselben Seed und denselben
Vorbereitungsregeln wie auf der VM erneut aufbereitet. Die resultierende
Verteilung stimmt mit der Metrikausgabe überein: 50 Berichte, 550
Symptomentscheidungen und 550 Kompetenzentscheidungen.

Besonders auffällig sind:

| Kriterium | Positive Goldfälle | Von V2.5 positiv erkannt | Binärer Recall |
|---|---:|---:|---:|
| Planlose Aufgabenorganisation | 12 | 2 | 0,167 |
| Aufgaben nicht fertig bekommen | 19 | 5 | 0,263 |
| Aufgabenvermeidung | 17 | 6 | 0,353 |
| Nicht zuhören | 5 | 2 | 0,400 |
| Vergesslichkeit | 2 | 0 | 0,000 |
| Gegenstände verlieren | 1 | 0 | 0,000 |
| Arbeitet gerne | 10 | 3 | 0,300 |

Die Schwäche betrifft somit nicht nur die vier ursprünglich gezielt
veränderten Kriterien. Die zweistufige Direktheitslogik senkt den Recall auch
bei mehreren unveränderten Symptomkriterien.

## 3. Direkte Widersprüche zwischen V2.5 und ADHS-ZEBRA

### Gegenstände verlieren

V2.5 verlangt ausdrücklich *Verlieren, Verlegen oder Nichtauffindbarkeit* und
schließt bloße Unvollständigkeit aus. Supplement 4 zählt dagegen auch folgende
Marker zum Symptom:

- Materialien wiederholt nicht mitbringen;
- Schwierigkeiten, Materialien dauerhaft geordnet und vollständig zu halten;
- Arbeitsmittel nicht immer vollständig zur Verfügung haben.

Der einzige positive Goldfall in `format_50` enthält sinngemäß genau den
letztgenannten Marker: Es fiel dem Kind nicht immer leicht, bei Arbeitsmitteln
auf Vollständigkeit zu achten. V2.5 musste diesen Fall aufgrund seiner eigenen
Regel ablehnen.

### Planlose Aufgabenorganisation

V2.5 verlangt einen direkten Planlosigkeits- oder Strukturbezug und grenzt
Tempo, unvollständige Bearbeitung und gelegentliche Unordnung ab. Der
offizielle Markerleitfaden fasst das Kriterium breiter. Er nennt unter anderem:

- unverhältnismäßig lange brauchen oder nicht fertig werden;
- Arbeitsmaterialien nicht griffbereit haben;
- Arbeitszeit schlecht einteilen;
- überdurchschnittlich viel Hilfe benötigen, um eine Aufgabe zu beginnen;
- Hefte oder Blätter ungeordnet beziehungsweise unvollständig abgeben.

Mehrere positive Goldfälle enthalten genau solche indirekten Marker, ohne das
Wort *planlos* oder eine synonyme direkte Bewertung. Der Recall von 2/12 ist
deshalb eine erwartbare Folge der V2.5-Regel.

### Arbeitet gerne

V2.5 schließt Fachinteresse, Unterrichtsfreude, mündliche Beteiligung und
isolierten Fleiß ohne ausdrücklichen Aufgaben- oder Anstrengungsbezug aus.
Der offizielle ZEBRA-Text nennt dagegen ausdrücklich *begeisterte Mitarbeit im
Unterricht* als Kompetenzbeispiel. Auch die Goldlabels enthalten unter anderem:

- Interesse an schulischen Aufgaben, Fleiß und rege Mitarbeit;
- Freude an Arbeitsformen eines Unterrichtsfachs;
- lobenswerte Mitarbeit und selbstständige Arbeitsweise;
- aktive oder motivierte Unterrichtsbeteiligung.

Damit wurden mehrere Gold-positive Formulierungen in V2.5 als negative
Kontrastbeispiele definiert. Der Recall von nur 3/10 in `format_50` und der
starke Rückgang gegenüber der fast vollständig sensitiven V2.4-Erkennung im
200er-Lauf sind daher kein überraschender Modellfehler, sondern ein
Zieldefinitionsfehler.

### Vergesslichkeit und Nicht zuhören

V2.5 fordert bei Vergesslichkeit einen expliziten Vergessens- oder
Erinnerungsbezug. Der Markerleitfaden akzeptiert zusätzlich wiederholte
Erinnerungen, Schwierigkeiten mit Routinen sowie das Nichtumsetzen
mehrstufiger Anweisungen. Beim Zuhören zählen auch scheinbare Träumerei,
verpasste Aufgabeneinstiege und nicht bewusst wahrgenommene Arbeitsaufträge.

Die Goldfälle verwenden solche euphemistischen und indirekten
Zeugnisformulierungen. Die starke Direktheitsforderung ist deshalb nicht mit
der im Kuhlmeier-Paper hervorgehobenen `Zeugnissprache` vereinbar.

## 4. Konstruktionsfehler der zweistufigen Pipeline

Die erste Stufe wird als High-Recall-Auswahl bezeichnet, enthält aber zugleich
mehrere präzisionsorientierte Ausschlussregeln:

- nur ausdrücklich beschriebenes konkretes Verhalten;
- keine Auswahl aufgrund allgemeiner semantischer Ähnlichkeit;
- strikte Trennung benachbarter Konstrukte;
- leere Kandidatenliste ausdrücklich erlaubt.

Das ist keine echte High-Recall-Stufe. Bereits hier können indirekte
Zeugnisformulierungen verworfen werden.

Die zweite Stufe sieht ausschließlich die ausgewählten Segmente. Sie kann
weder einen Fehler der ersten Stufe korrigieren noch Kontext aus anderen
Sätzen berücksichtigen. Zusätzlich verlangt sie für Klasse 2 eine deutliche
Ausprägung im einzelnen Wortlaut und erklärt mehrere schwächere Hinweise für
nicht ausreichend. Das verstärkt die systematische Unterschätzung.

## 5. Bedeutung für den Vergleich mit Kuhlmeier

Das Kuhlmeier-Paper betont, dass deutsche Zeugnisse Kritik häufig indirekt und
euphemistisch formulieren und deshalb kontextuelle Interpretation über
Schlüsselwörter hinaus benötigen. V2.5 bewegt sich in die entgegengesetzte
Richtung: Es verlangt direkte Einzelbelege und entfernt den übrigen Kontext
vor der Entscheidung.

Das Paper berichtet die Modellmetriken, veröffentlicht in der vorliegenden
Fassung aber weder den vollständigen Qwen-Prompt noch alle
Nachverarbeitungsschritte. Ein moderneres Modell ist daher kein kontrollierter
Vorteil, solange Eingabe, Markerwissen und Entscheidungslogik nicht
vergleichbar sind.

## 6. Entscheidung zu den Ablationen

| Variante | Bewertung nach dem Audit |
|---|---|
| A: vollständiger Text + V2.4-Logik | Bereits vorhandene Baseline; kein neuer Informationsgewinn |
| B: breite Auswahl + V2.4-Logik | Prüft Retrieval isoliert, behält aber die unkalibrierte Ratinglogik |
| C: breite Auswahl + neue Ratinglogik | Entfernt die härtesten Regeln, behält jedoch einen vermeidbaren Informationsfilter |
| **D: vollständiger Text + neue Ratinglogik** | **Empfohlen: beseitigt den Retrieval-Flaschenhals und erlaubt offizielle indirekte Marker** |

Die neue Ratinglogik darf nicht lediglich lockerer sein. Sie muss aus dem
offiziellen Markerleitfaden abgeleitet werden:

1. pro Kriterium direkte **und indirekte** ZEBRA-Marker zulassen;
2. die offiziellen Überschneidungen zwischen Organisation, Material,
   Fertigstellen und Erinnerung nicht künstlich ausschließen;
3. Kompetenzformulierungen an der tatsächlichen Goldpraxis kalibrieren;
4. Klasse 1 und 2 anhand der Entwicklungsbeispiele und nicht nur anhand
   einzelner Verstärkungswörter unterscheiden;
5. vollständigen Berichtskontext im Rating verfügbar halten;
6. Evidenz-IDs weiterhin exakt auf Originalsegmente auflösen.

## 7. Offline-Diagnoseprogramm

`backend/evaluation/analyze_v25_failures.py` wertet die bereits gespeicherten
V2.4- und V2.5-JSONL-Dateien ohne Modellaufruf aus. Für jede der 1.100
Kriterienentscheidungen speichert es:

- Goldwert;
- V2.4-Rohwert und mit fester Schwelle bewerteten Wert;
- V2.4-Evidenz;
- V2.5-Kandidatenauswahl aus Stufe 1;
- finales V2.5-Rating und -Evidenz;
- Verbesserung oder Regression gegenüber V2.4;
- Fehlerursache:
  `evidence_selection_empty`,
  `evidence_selection_dropped_v24_evidence`,
  `rating_rejected_selected_evidence`,
  `severity_underestimate_2_to_1` oder
  `false_positive_rating`.

Zusätzlich werden gepaarte Bootstrap-Konfidenzintervalle auf Fallcode-Ebene
für die Differenzen zwischen V2.4 und V2.5 berechnet.

Der unangetastete `final_test` wird vom Programm technisch abgewiesen.

Ausführung auf der VM:

```bash
cd ~/ADHS_Analyse_bwCloud_Demo

docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.analyze_v25_failures \
  --v24-results /code/evaluation_results/development_qwen35_report_v2_4.jsonl \
  --v25-results /code/evaluation_results/format50_qwen35_report_v2_5.jsonl \
  --v24-run-id qwen35-report-v2-4 \
  --v25-run-id qwen35-report-v2-5-format50
```

Falls die V2.4-Datei auf der VM anders heißt, kann `--v24-results` entfallen;
das Programm sucht dann selbst nach der einzigen passenden
`report-v2.4`-Datei für `format_50`.

Die vollständige Terminalausgabe steht anschließend zusätzlich in:

`evaluation_results/analysis_v2_5_format50/ANALYSIS_REPORT.md`

## 8. Nächste Implementierung

Nach der quantitativen Zerlegung der beiden V2.5-Stufen wird eine
`report-v2.5.1`-Ablation ausschließlich als Variante D gebaut. Sie soll zuerst
auf `format_50` mindestens folgende Bedingungen erfüllen:

- Symptom-Macro-F1 nicht unter V2.4;
- Klasse-2-Recall mindestens 0,50;
- Klasse-2-Precision nicht unter 0,60;
- keine erhebliche Verschlechterung der Kompetenzskala.

Erst danach wird die Pipeline eingefroren. Da die bisherigen
Entwicklungsstufen bereits mehrfach zur Promptentwicklung verwendet wurden,
dienen sie weiterhin ausschließlich der Modellauswahl. Die abschließende
Leistungsangabe erfolgt einmalig auf dem bis dahin unberührten Testsatz.
