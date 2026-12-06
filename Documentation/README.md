# Evaluation · ADHS-ZEBRA

**Stand: 29. September 2026** · Architektur ergänzt; Ergebnisstand der Gesamtauswertung unverändert.

Technische Evaluation der automatischen Bewertung von Grundschulzeugnissen. Untersucht wurden direkte LLM-Bewertungen, eine zusätzliche Evidenz-/Regressionsarchitektur sowie ein deutscher Encoder mit trainiertem Klassifikationskopf, jeweils mit und ohne LoRA-Anpassung des Encoders.

**[Vollständige Excel-Gesamtauswertung öffnen](https://gitlab.kit.edu/kit/win/h-lab/students/practicalseminars/seminar-sose-26-adhd-zebra/-/blob/b99e84faf3d185a0d4cfbd0b682f3bcd4d1e81f0/Evaluation/Technical%20Evaluation/ADHS_Gesamtauswertung_20260928.xlsx)** — inklusive früher Versionen, Klassen- und Kriterienwerten, Konfusionsmatrizen, Fold-Ergebnissen, Konfidenzintervallen und Quellen.

> **Leseregel:** Fett markiert den höchsten beobachteten Wert innerhalb der jeweiligen Tabelle. Unterschiede sind damit nicht automatisch statistisch abgesichert. Ergebnisse verschiedener Datensätze oder Evaluationsprotokolle ergeben keine gemeinsame Rangliste. Alle Scores sind auf der Skala 0–1 angegeben; `n. a.` bedeutet „nicht verfügbar“ und ist von einem tatsächlichen Wert `0,0000` zu unterscheiden.

**Direkt zu:** [Architektur](#architektur-des-prototyps) · [Datengrundlage](#1-datengrundlage-und-evaluationsmethoden) · [LLM-Vergleich](#2-llms-und-zusätzliche-architektur-vergleich-auf-998-zeugnissen) · [Lockbox B](#3-transfer-des-bestehenden-kopfes-lockbox-b) · [Encoder](#4-moderngbert-1b-frozen-gegenüber-lora) · [Literatur](#wissenschaftliche-einordnung-der-architektur)

## Architektur des Prototyps

**Die umgesetzte Architektur verbindet ein externes LLM mit einem lokal ausgeführten, überwacht trainierten Klassifikator.** Das LLM liefert eine erste Bewertung und extrahiert Textbelege. Ein externes Embedding-Modell übersetzt die kriterienspezifischen Belege in Zahlenvektoren. Auf der VM werden diese komprimiert, mit strukturierten Merkmalen verbunden und durch logistische Regressionen bewertet. Kompetenzen bleiben im direkten LLM-Pfad; die zusätzliche Architektur bearbeitet die elf Symptomkriterien.

### Vom ursprünglichen Proposal zur umgesetzten Lösung

Ursprünglich sollte ein lokaler deutscher Encoder zusätzlich zum LLM dieselben Zeugnisse bewerten. Unterschiede zwischen beiden sollten auf prüfbedürftige Entscheidungen hinweisen. Für den bereitgestellten Prototyp standen jedoch **eine vCPU und 1 GB RAM** zur Verfügung. Der untersuchte ModernGBERT-1B-Encoder benötigt bereits für seine FP32-Gewichte ungefähr 4 GB, zusätzlich zu Laufzeit, Zwischenberechnungen, OCR und Webanwendung. Er war deshalb für diese VM kein tragfähiger zweiter Modellpfad.

Wir verlagerten die aufwendige Sprachverarbeitung auf die **KIT-KI-Toolbox** und verwendeten lokal kleine, regularisierte Klassifikationsmodelle. ModernGBERT wurde als separater Forschungszweig auf der lokalen AMD-GPU untersucht, einschließlich LoRA und finalem Test. Eine gemeinsame LLM-/ModernGBERT-Inferenz wurde nicht in den Prototyp integriert.

> **Was hier „parallel“ bedeutet:** Es gibt verschiedene Informationspfade und mehrere Regressionskomponenten. Der Regressionskopf benötigt jedoch zuvor erzeugte LLM-Ausgaben und Embeddings. Der Adapter führt die Schritte nacheinander aus. Es handelt sich somit um eine **mehrstufige Architektur mit zusammengeführten Merkmalen**, nicht um zwei unabhängig urteilende Sprachmodelle. LLM und Kopf können gemeinsame Fehler haben.

### Gesamtfluss: Was läuft wo?

```mermaid
flowchart TB
    A["Upload eines Patienten"] --> T["OCR und geprüfter Zeugnistext"]
    subgraph API["KIT-KI-Toolbox · externe Modellinferenz"]
        B["LLM: direkte Bewertungen"]
        E["LLM: Evidenzextraktion"]
        M["Embedding-Modell: 4096 Dimensionen"]
    end
    T --> B
    T --> E
    subgraph VM["bw-cloud · lokale Verarbeitung auf der CPU"]
        V["Evidenzschema und Textbelege prüfen"]
        S["Strukturierte Evidenzmerkmale"]
        P["Signed Feature Hashing: 64 Dimensionen"]
        X["97 Merkmale pro Symptomkriterium"]
        H["Trainierter Regressionskopf"]
        U["Symptomklasse und Modellscore"]
        C["Kompetenzen aus direktem LLM-Pfad"]
    end
    E --> V
    V --> S
    V -->|"Kriterium und Evidenz"| M
    M --> P
    B -->|"Symptomklasse als Merkmal"| X
    S --> X
    P --> X
    X --> H --> U
    B --> C
    U --> R["Review und manuelle Korrektur"]
    C --> R
    R --> O["Scores, Verlauf und Ergebnisübersicht"]
    classDef remote fill:#eaf2ff,stroke:#6785b7,color:#172b4d;
    classDef local fill:#eaf6ef,stroke:#6b957c,color:#173d29;
    classDef human fill:#fff4dc,stroke:#b59453,color:#553f12;
    class B,E,M remote;
    class V,S,P,X,H,U,C local;
    class R human;
```

**Blau:** externe Modellberechnung. **Grün:** lokale Merkmalsbildung und Inferenz. **Gelb:** menschliche Prüfung. Die Pfeile zeigen Datenabhängigkeiten, keine gleichzeitige Ausführung. Die folgenden Details beschreiben den v3.1-Symptompfad; OCR und die anschließende Scoreberechnung sind davon getrennte Anwendungsschritte.

| Baustein | Konkrete Aufgabe | Warum diese Aufteilung? |
|---|---|---|
| Generatives LLM | Historisch Qwen3.5; im Modellvergleich DeepSeek V4 Flash bzw. GLM-5.3 über die Toolbox-Aliase. Getrennte Aufrufe für direkte Bewertung und Evidenzextraktion. | Sprachverständnis und komplexe Textinterpretation außerhalb der kleinen VM. |
| Embedding-Modell | `kit.qwen3-embedding-8b`; im vorliegenden Aufbau 4.096 Werte pro kriterienspezifischer Eingabe. | Liefert zusätzliche semantische Merkmale. Dies ist ein anderer Modelltyp als das generative Qwen3.5 und kein weiterer direkter LLM-Vergleichsarm. |
| Lokaler Kopf | Skalierung, lineare Scores, Sigmoid/Softmax und die gespeicherte Entscheidungsregel. | Wenige numerische Operationen; keine lokalen Transformer-Gewichte erforderlich. Die portable v3.1-Inferenz benötigt selbst weder PyTorch noch scikit-learn. |
| Review-Oberfläche | Textbelege, Bewertung und Modellscore; fachliche Kontrolle und Korrektur. | Die maschinelle Bewertung bleibt überprüfbar. Der Modellscore ist keine Diagnosewahrscheinlichkeit. |

### Aus Textbelegen werden 97 Merkmale

Die **Lerneinheit ist ein Zeugnis × ein Symptomkriterium**. Ein Zeugnis erzeugt elf Merkmalszeilen. Die Regressionsmodelle werden gemeinsam über alle Kriterien trainiert; eine Kriterienkennung unterscheidet die Aufgaben. Es werden also nicht elf separate Köpfe trainiert.

1. **Direkte Bewertung:** Das LLM liefert Symptom- und Kompetenzklassen. Für den Symptomkopf wird ausschließlich die jeweilige Symptomklasse als dreistellige One-Hot-Kodierung verwendet, beispielsweise Klasse 1 als `[0, 1, 0]`.
2. **Bewertungsfreie Evidenzextraktion:** Ein eigener Prompt fordert für alle elf Symptome Originaltextbelege und Merkmale wie Häufigkeit, Unterstützungsbedarf oder Verneinung an. Dieser Aufruf soll keine endgültigen Klassen oder Konfidenzwerte erzeugen. Beleg-IDs und Textstellen werden gegen den Zeugnistext geprüft.
3. **Kriterienspezifisches Embedding:** Die Eingabe enthält Kriterienname, Definition, Bewertungshinweise und die extrahierten Belege samt Markern. Es wird nicht einfach das gesamte Zeugnis einmal eingebettet. Pro Zeugnis entstehen elf Embeddings.
4. **Merkmalsbildung:** Die komprimierten Embeddings werden mit den Evidenzmerkmalen, der Kriterienkennung und der direkten LLM-Klasse verbunden.

| Merkmalsblock | Dimensionen | Inhalt |
|---|---:|---|
| Strukturierte Evidenz | 19 | Beleganzahl; direkte, indirekte und euphemistische Marker; Spezifität; Häufigkeit, Persistenz, Unterstützungsbedarf, funktionale Auswirkungen, Verneinung und reine Verbesserungsaussagen; zusammenfassende Zähler und Indikatoren. |
| Kriterium | 11 | One-Hot-Kodierung des gerade bewerteten Symptomkriteriums. |
| Direkte LLM-Klasse | 3 | One-Hot-Kodierung von 0/1/2; keine Tokenwahrscheinlichkeiten des LLM. |
| Projiziertes Embedding | 64 | Komprimierte semantische Repräsentation der kriterienspezifischen Evidenz. |
| **Gesamteingabe bei `feature_set=all`** | **97** | **19 + 11 + 3 + 64.** |

Die Modellauswahl berücksichtigt außerdem `structured_baseline` mit **33** und `structured_embedding` mit **94** Merkmalen. In allen exportierten äußeren DeepSeek- und GLM-Folds wurde `all` gewählt. Fall-ID, Dateiname, Diagnosegruppe und Goldlabel sind keine Eingabemerkmale des Kopfes. Die Fall-ID dient ausschließlich der Datentrennung.

<details>
<summary><strong>Technisches Detail: Was bedeutet die Projektion von 4.096 auf 64 Dimensionen?</strong></summary>

Die Implementierung heißt **`signed-feature-hash-v1`**. Jede ursprüngliche Koordinate wird über ihren Index einem von 64 Fächern zugeordnet und mit einem festen Vorzeichen addiert. Anschließend wird der Vektor auf die euklidische Länge 1 normiert, sofern er nicht vollständig null ist.

```python
# Inhaltlich identisch zur Projektion in report_v3.py.
z = [0.0] * 64
for i, value in enumerate(embedding):
    bucket = ((i * 2654435761 + 1013904223) & 0xFFFFFFFF) % 64
    sign_bits = (i * 2246822519 + 3266489917) & 0xFFFFFFFF
    sign = 1 if sign_bits & 0x80000000 else -1
    z[bucket] += sign * float(value)

norm = sum(value * value for value in z) ** 0.5
if norm > 0:
    z = [value / norm for value in z]
z = [round(value, 10) for value in z]
```

Dadurch werden mehrere Koordinaten zusammengeführt. **Die Abbildung ist fest und wird nicht trainiert.** Sie ist weder eine gelernte PCA noch das Abschneiden auf die ersten 64 Werte. Gleiche Eingaben erhalten dieselbe Projektion; es müssen keine Projektionsparameter aus Testdaten geschätzt werden.

Der Embedding-Anteil wird um den Faktor **64** verkleinert. Zusammen mit den übrigen 33 Merkmalen entstehen 97 statt 4.129 Eingabewerte. Das reduziert Speicherbedarf und die Zahl zu schätzender Regressionsparameter. Die Entscheidung für 64 Dimensionen ist ein Ressourcenkompromiss: Hash-Kollisionen können Information verlieren; eine optimale Dimension oder Verlustfreiheit wurde im Projekt nicht nachgewiesen. Feature Hashing hat eine etablierte methodische Grundlage [3], deren theoretische Annahmen nicht automatisch die konkrete feste Abbildung und Dimension unseres Prototyps absichern.

Embedding-Modell, Ursprungsdimension, Projektionsverfahren und Merkmalsreihenfolge müssen beim Training und späteren Einsatz übereinstimmen. Ein anderes Embedding-Modell kann deshalb nicht beliebig unter einen bestehenden Kopf geschaltet werden.

</details>

### Wie entscheiden die logistischen Regressionen?

Die Symptomklassen sind geordnet: **0 = kein entsprechender Hinweis, 1 = subklinischer Hinweis, 2 = klinisch ausgeprägter Hinweis** innerhalb des verwendeten Annotationsschemas. Eine Klasse 2 für ein Textkriterium ist für sich genommen keine ADHS-Diagnose.

v3.1 enthält drei trainierte Komponenten. Alle erhalten dieselben ausgewählten Merkmale; vor der Regression wird mit den auf Trainingsdaten bestimmten Mittelwerten und Skalen standardisiert.

```mermaid
flowchart TB
    X["Ausgewählte und standardisierte Merkmale"]
    X --> D["Multinomiale Regression: Klassen 0, 1, 2"]
    X --> P["Binäre Regression: y mindestens 1"]
    X --> S["Binäre Regression: y gleich 2"]
    P --> O["Ordinale Klassenverteilung"]
    S --> O
    D -->|"Gewicht alpha"| M["Gewichtete Mischung"]
    O -->|"Gewicht 1 minus alpha"| M
    M --> W["Klassenmultiplikatoren und Normierung"]
    W --> Y["Klasse, Modellscore und Entscheidungsspanne"]
    classDef head fill:#eaf2ff,stroke:#6785b7,color:#172b4d;
    classDef mix fill:#eaf6ef,stroke:#6b957c,color:#173d29;
    class D,P,S head;
    class O,M,W,Y mix;
```

| Komponente | Lernziel und Funktion |
|---|---|
| **Direkter Drei-Klassen-Kopf** | Multinomiale logistische Regression mit Softmax; liefert `d = (d0, d1, d2)`. „Direkt“ bezeichnet hier diesen trainierten Kopf, nicht die rohe LLM-Antwort. |
| **Präsenzkopf** | Binäre logistische Regression für `a = P(y ≥ 1)`: Gibt es mindestens einen subklinischen Hinweis? |
| **Schweregradkopf** | Binäre logistische Regression für `P(y = 2)`, in v3.1 auf **allen** Trainingsklassen gelernt. |
| **Ordinale Rekonstruktion** | Mit `b = min(a, P(y = 2))` ergeben sich `o = (1 − a, a − b, b)`. So ist die geschätzte Wahrscheinlichkeit für Klasse 2 nie größer als die für mindestens Klasse 1. |
| **Gespeicherte Entscheidungsregel** | Mischt `d` und `o`, wendet positive Klassenmultiplikatoren an und normiert wieder auf Summe 1. Die größte Komponente bestimmt die Klasse. |

Für Klasse `k` lautet die Regel:

```text
q[k] = m[k] × (alpha × d[k] + (1 − alpha) × o[k])
p[k] = q[k] / (q[0] + q[1] + q[2])
Vorhersage = Klasse mit dem größten p[k]
```

`alpha` und die Multiplikatoren werden während der Modellauswahl bestimmt. Die Ordinalzerlegung nutzt die Reihenfolge der Klassen; der direkte Kopf kann ergänzend Unterschiede zwischen allen drei Klassen lernen. Die Kombination ist eine zusätzliche Modelloption, kein garantiert besseres Verfahren. Das Prinzip binärer Schwellenentscheidungen für ordinale Klassen ist unter anderem bei Frank und Hall beschrieben [4]. Anders als v3.0 schätzt v3.1 den Schweregrad **nicht nur unter bereits positiven Fällen**.

**Die tatsächlich aktive Mischung hängt vom Artefakt ab.** Bei `alpha=1` entscheidet nur der direkte Regressionskopf, bei `alpha=0` nur das ordinale Paar. Für den auf allen 998 Entwicklungszeugnissen angepassten Qwen-Kopf wurde im Projektverlauf `direct_weight=1,0` dokumentiert; bei dieser Einstellung erhält das ordinale Paar kein Entscheidungsgewicht. Dieser historische Konfigurationswert konnte für diese README nicht erneut an der Originalparameterdatei geprüft werden. Verbindlich ist `decision_rule.direct_weight` der eingesetzten Kopfdatei; die Ergebnisexporte enthalten deren Hash, ersetzen aber nicht die vollständige Parameterdatei.

Bei den neu trainierten CV-Köpfen sind die Gewichte unmittelbar im Ergebnisexport dokumentiert:

| Äußerer Fold | DeepSeek: Gewicht des direkten Kopfes | GLM: Gewicht des direkten Kopfes |
|---|---:|---:|
| 1 | 0,50 | 0,00 |
| 2 | 0,50 | 0,25 |
| 3 | 0,75 | 0,25 |
| 4 | 0,75 | 0,00 |
| 5 | 0,50 | 0,75 |

Die direkte **LLM-Klasse ist bereits ein Eingabemerkmal**. Es wird nicht nachträglich ein LLM-Klassenwert mit einer Regressionswahrscheinlichkeit gemittelt. Ebenso werden keine unabhängigen Modellstimmen gezählt.

### Warum ein kleiner Kopf sinnvoll sein kann

| Entscheidung | Begründung im Projekt | Grenze der Aussage |
|---|---|---|
| LLM plus trainierter Kopf | Das LLM liefert sprachliche Repräsentationen und ein erstes Urteil. Der Kopf lernt anhand der annotierten Beispiele die aufgabenspezifische Zuordnung zu 0/1/2. Dafür muss er Sprachverständnis nicht von Grund auf lernen. | Er kann fehlerhafte oder fehlende Evidenz nicht zuverlässig rekonstruieren und ist nicht unabhängig vom LLM. |
| Logistische Regression | Geringer Rechenaufwand, explizite Koeffizienten und L2-Regularisierung; passend zur kleinen VM und begrenzten Zahl unabhängiger Fälle. | Eine generelle Überlegenheit gegenüber neuronalen Netzen oder Baumverfahren wurde hier nicht untersucht. Embedding-Koordinaten sind trotz linearem Kopf nicht unmittelbar fachlich interpretierbar. |
| Standardisierung und Regularisierung | Zähler, One-Hot-Werte und Embeddings haben unterschiedliche Skalen. Standardisierung und begrenzte Koeffizienten sollen instabile Anpassungen reduzieren. | Ihre Einstellungen müssen auf Trainingsdaten gewählt werden. |
| Klassenbalance und Multiplikatoren | Seltene Klassen, insbesondere Klasse 1, sollen beim Lernen und Entscheiden angemessen berücksichtigt werden. | Trainingsgewichte und nachträgliche Multiplikatoren sind verschiedene Eingriffe; die endgültigen Scores sind nicht automatisch kalibriert. |
| Externe Embeddings und 64 Dimensionen lokal | Die teure Modellinferenz erfolgt auf dem Toolbox-Server; auf der VM bleiben kleine Vektoren und Koeffizienten. | Die externe API bleibt für Verfügbarkeit und Laufzeit entscheidend. Die Projektion beschleunigt nicht die vorherige LLM- oder Embedding-Inferenz. |

Bei 97 Merkmalen besitzen die drei Regressionen zusammen lediglich **490 Koeffizienten einschließlich Intercepts**, zuzüglich Skalierungswerten und Metadaten. Die gesamte Anwendung benötigt natürlich mehr Speicher; die Zahl beschreibt nur die trainierten linearen Entscheidungsfunktionen. Sie erklärt, weshalb dieser Kopf auf der CPU praktikabel ist, während ein zusätzlicher 1B-Transformer unter dem gegebenen Speicherbudget nicht sinnvoll betrieben werden konnte.

### Training und Evaluation gehören nicht in den Live-Aufruf

Die **Nested Cross-Validation wurde wegen der trainierten Regressionsarchitektur benötigt**, nicht wegen der API selbst. Bei einer einzigen Aufteilung würde die wiederholte Auswahl von Merkmalen, Regularisierung, Klassenbalance und Mischgewichten die Auswertung leicht an genau diese Aufteilung anpassen.

| Ebene | Was geschieht? | Welche Daten bleiben außen vor? |
|---|---|---|
| Merkmalsgewinnung | LLM-Ausgaben und Embeddings werden ohne Goldlabels im Prompt gesammelt und gespeichert. | Goldlabels fließen erst in das überwachte Kopftraining ein. |
| Innere CV: 4 Folds | Auswahl von Merkmalsatz, Regularisierung `C`, Klassengewichten, Mischgewicht und Klassenmultiplikatoren. Skalierung und Modelle werden jeweils auf dem inneren Trainingsteil angepasst. | Der aktuelle innere Validierungsfold. |
| Äußere CV: 5 Folds | Mit der intern gewählten Konfiguration auf dem äußeren Trainingsteil neu trainieren und den äußeren Testfold vorhersagen. | Die Fall-IDs des äußeren Testfolds. Die bekannte Textduplikat-Grenze des historischen Protokolls ist in Abschnitt 1 dokumentiert. |
| Modell für spätere Anwendung | Nach der Entwicklung auf den 998 Entwicklungszeugnissen anpassen und als Parameterartefakt speichern. | Lockbox B und der separate finale Test gehören nicht in dieses Kopftraining. |
| Live-Prototyp | Gespeicherte Parameter auf neue Merkmale anwenden. | Keine erneute CV und kein Nachtraining beim Upload. |

Die gespeicherten API-Merkmale können in allen Folds wiederverwendet werden, weil ihre Erzeugung nicht auf den jeweiligen Goldlabels trainiert wird. **Neue DeepSeek-/GLM-CV-Köpfe und der bestehende Qwen-Kopf sind unterschiedliche Versuche:** In Abschnitt 2 werden die Köpfe innerhalb der Folds neu gelernt; Abschnitt 3 prüft den unveränderten bestehenden Kopf auf Lockbox B.

### Modellscore, Uneinigkeit und menschliche Prüfung

Der v3.1-Kopf berechnet auf Ebene **Zeugnis × Symptomkriterium**:

| Größe | Berechnung | Aussage |
|---|---|---|
| Confidence | `max(p0, p1, p2)` | Wie stark die ausgegebene Klassenverteilung eine Klasse bevorzugt. |
| Uncertainty | `1 − Confidence` | Gegenläufige Darstellung derselben Verteilung. |
| Entscheidungsspanne | Höchster minus zweithöchster Wert | Wie knapp die Entscheidung zwischen den zwei führenden Klassen ausfällt. |
| Uneinigkeit | Direkte LLM-Klasse unterscheidet sich von der Kopfklasse | Zusätzlicher Anlass zur Prüfung; kein Beweis, welches Urteil richtig ist. |

Im Adapter können Uneinigkeit, hohe Unsicherheit, geringe Entscheidungsspanne und Evidenzkonflikte eine Prüfung markieren. Der Code enthält auch eine optionale weitere LLM-Prüfung solcher Konflikte. **Diese automatische Nachprüfung ist im verwendeten v3.1-Kandidatenmodus deaktiviert** und kein zusätzlicher aktiver Modellschritt der hier beschriebenen Kandidateninferenz.

**UI-Stand 29.09.:** Confidence und Uncertainty werden in einer gemeinsamen Score-Darstellung zusammengeführt; die separate Uncertainty-Checkbox entfällt und die Berücksichtigung bleibt immer aktiv. Das ist keine neue, zusätzlich trainierte Unsicherheitsschätzung. Die oben genannten Formeln beschreiben den Kopfwert pro Kriterium. Eine Zusammenfassung auf Dokument- oder Patientenebene ist eine gesonderte UI-Aggregation; sie lässt sich nicht ohne deren konkrete Implementierung aus diesen Formeln ableiten.

Die UI-Entscheidung für eine Review-Empfehlung bei **90 % Modellsicherheit** ist von den technischen Konfliktregeln des Kopfes zu unterscheiden. Quick Review bleibt nach dem letzten UI-Stand bis zu ausreichenden Tests deaktiviert. Hervorgehobene Passagen übernehmen kriteriumsbezogene Informationen; es wurde kein eigenständiges Unsicherheitsmodell für jede Textpassage trainiert. **90 % angezeigter Score bedeutet ohne Kalibrierungsnachweis nicht 90 % tatsächliche Trefferwahrscheinlichkeit.**

### Wissenschaftliche Einordnung der Architektur

Die folgenden Arbeiten stützen einzelne Designprinzipien und liefern empirische Anknüpfungspunkte. Sie werden zur **nachträglichen methodischen Einordnung** herangezogen; sie waren nicht nachweislich die ursprüngliche Grundlage unserer Implementierung.

| Arbeit | Befund | Bezug zu unserem Aufbau |
|---|---|---|
| **Zhang et al. (2025) [1]** | Zweistufige Sentimentanalyse medizinischer Texte: LLM-Ausgaben fließen mit weiteren Merkmalen in einen interpretierbaren Klassifikator. Auf PatientInfo berichten die Autoren Macro-F1 **0,802 für Stufe 1 allein** und **0,871 für die vollständige LR-Pipeline**. Das getestete MLP erreicht **0,858**. | Besonders nah an der Idee, das LLM-Urteil als Merkmal eines kleinen nachgeschalteten Modells zu nutzen. Andere Aufgabe und Daten; keine Validierung unserer ADHS-Kriterien, Projektion oder Review-Logik. |
| **Buckmann & Hill (2025) [2]** | Regularisierte logistische Regression auf Sprachmodell-Embeddings erzielt in einer Untersuchung von 17 Textklassifikationsaufgaben starke Ergebnisse mit wenigen Dutzend gelabelten Beispielen pro Klasse und kann größere gepromptete Modelle erreichen oder übertreffen. | Stützt die Kombination reichhaltiger Sprachrepräsentationen mit einem kleinen überwachten Kopf. Untersucht nicht unsere gesamte Evidenz-/LLM-/Ordinalkombination. |
| **Weinberger et al. (2009) [3]** | Untersuchen Feature Hashing als speichersparende Darstellung für große Lernprobleme. | Methodischer Bezug für vorzeichenbehaftete Dimensionskompression; kein Nachweis, dass genau 64 Dimensionen für unsere Embeddings optimal sind. |
| **Frank & Hall (2001) [4]** | Nutzen binäre Klassifikationsaufgaben, um die Ordnung von Klassen auszuschöpfen, und zeigen Vorteile gegenüber nominaler Behandlung in ihren Experimenten mit Entscheidungsbäumen. | Bezug zur ordinalen Zerlegung. Keine direkte empirische Bestätigung unserer logistischen Mischung. |

Die stärkste Evidenz für **unseren konkreten Aufbau** bleibt der eigene Vergleich: Der Macro-F1 steigt auf CV998 mit der zusätzlichen Architektur bei DeepSeek von **0,5024 auf 0,6061** und bei GLM von **0,5233 auf 0,5934**. Auch der Transfer des bestehenden Kopfes verbessert den Macro-F1 auf Lockbox B. Diese Vergleiche bewerten das Gesamtpaket; sie beweisen nicht, welcher einzelne Baustein den Gewinn verursacht.

<details>
<summary><strong>Literaturangaben und überprüfbare Implementierungsstellen</strong></summary>

1. Zhang, Y., Wen, S., Zhu, Y., Li, Z. & Wang, X. (2025). *Combining large language models with interpretable models for explainable aspect-based sentiment analysis in the medical domain.* Journal of King Saud University Computer and Information Sciences, 37, 175. [Artikel und DOI](https://doi.org/10.1007/s44443-025-00194-0). Siehe insbesondere Abschnitte 4.4 und 4.5.
2. Buckmann, M. & Hill, E. (2025). *Improving text classification: logistic regression makes small LLMs strong and explainable ‘tens-of-shot’ classifiers.* Bank of England, Staff Working Paper No. 1127. [Publikation und Volltext](https://www.bankofengland.co.uk/working-paper/2025/improving-text-classification-logistic-regression-llms-tens-of-shot-classifiers).
3. Weinberger, K., Dasgupta, A., Attenberg, J., Langford, J. & Smola, A. (2009). *Feature Hashing for Large Scale Multitask Learning.* ICML. [Originalarbeit](https://arxiv.org/abs/0902.2206).
4. Frank, E. & Hall, M. (2001). *A Simple Approach to Ordinal Classification.* [Volltext im Repositorium der University of Waikato](https://researchcommons.waikato.ac.nz/items/ce0009f5-92fa-4113-b8b2-7ac929cfd32c).

Die Architektur wurde mit den vorliegenden v3.1-Codequellen und den Ergebnisexporten abgeglichen. Pfade beziehen sich auf den jeweiligen `backend/`-Ordner der Implementierung; neuere UI-Änderungen sind als Projektstand gekennzeichnet.

| Datei / Funktion | Nachvollziehbarer Inhalt |
|---|---|
| `app/ml/report_v3.py`: `build_v3_embedding_text`, `project_embedding`, `build_v3_feature_vector` | Embedding-Eingabe, genaue 64-Dimensionen-Projektion und vollständiger Merkmalsvertrag. |
| `app/ml/report_v31.py`: `v31_feature_indices`, `predict_v31` | Merkmalsauswahl, direkte und binäre Regressionen, Mischung, Klassenmultiplikatoren und Unsicherheit. |
| `app/ml/report_v31_adapter.py`: `predict` | Reihenfolge der Modellaufrufe, Artefaktprüfung, Symptom-/Kompetenzpfade, Textbelege und Review-Kennzeichnung. |
| `evaluation/train_v31.py` | Verschachtelte CV, Training, Suchraum und Speicherung der Modelle. |
| `ADHS_CV998_Evaluation.zip`: `comparison.json`, `protocol.json` | Gewählte Konfiguration je äußerem Fold, Datengrundlage und reproduzierbare Verweise auf die verwendeten Quellen. |
| `report_v3_1_candidate_20260726a.json` im Deployment | Verbindliche Parameter des bestehenden Gesamtmodells, insbesondere `feature_set`, `embedding`, `models` und `decision_rule`. |

</details>

---

## 1. Datengrundlage und Evaluationsmethoden

Die Projektdaten sind **synthetisch**. Insgesamt liegen 1.970 Zeugnisse aus 362 Fall-IDs vor: 1.582 Entwicklungszeugnisse und ursprünglich 388 finale Testzeugnisse. Der Entwicklungspool enthält die 998 Trainings-/CV-Zeugnisse sowie Lockbox A und B.

| Auswertung | Bewertete Zeugnisse | Fall-IDs | Symptom­bewertungen | Methode / Datennutzung |
|---|---:|---:|---:|---|
| LLM-Vergleich auf Development | 998 | 181 | 10.978 | Direkte LLM-Ausgaben; zusätzliche Köpfe über Nested Group-CV mit 5 äußeren und 4 inneren Folds |
| Lockbox A, historisch | 291 | 55 | 3.201 | Qwen/v3.0-Holdout; später für weitere Entwicklung betrachtet |
| Lockbox B, bereinigt | 285 | 54 | 3.135 | DeepSeek/GLM direkt und mit bestehendem, auf Qwen-Ausgaben trainiertem v3.1-Kopf; kein Refit |
| Encoder-CV, bereinigt | 998 | 181 | 10.976 | 5 äußere Folds über 180 Fall-/Textgruppen; Frozen-Kopf mit innerer CV, LoRA mit festem Trainingsrezept |
| Finaler Encoder-Test, bereinigt | 374 | 68 | 4.114 | Abschlussmodelle auf den bereinigten 998 trainiert; unabhängiger Holdout mit 67 Fallfamilien |

Pro Zeugnis werden elf Symptomkriterien mit den Klassen 0/1/2 bewertet. Für die Encoder-CV wurden zwei widersprüchliche Bewertungen ausgeschlossen; die Zahl der Zeugnisse blieb 998. Aus Lockbox B wurden acht Zeugnisse einer Fall-ID und aus dem finalen Test 14 Zeugnisse aus drei Fall-IDs wegen Verbindungen zu Entwicklungsdaten ausgeschlossen. Diese Holdout-Ausschlüsse beruhten auf Fall-IDs und Textüberschneidungen, nicht auf Testlabels.

**LLM-CV und Encoder-CV sind unterschiedliche Protokolle:** Der LLM-Vergleich übernimmt die historischen Qwen-Folds. Ein bekanntes Textduplikat zwischen unterschiedlichen Fall-IDs liegt dabei in verschiedenen Folds. Die Encoder-Auswertung gruppiert verbundene Fälle dagegen gemeinsam. Diese Einschränkung bleibt auch bei gleichen 998 Zeugnissen relevant.

## 2. LLMs und zusätzliche Architektur: Vergleich auf 998 Zeugnissen

| Modell / Variante | Macro-F1 | Balanced Accuracy | Accuracy | Cohen-κ |
|---|---:|---:|---:|---:|
| Qwen3.5 direkt · v2.5.3 | 0,5564 | 0,5905 | 0,7875 | 0,4103 |
| Qwen3.5 + Architektur · v3.0¹ | 0,6133 | 0,6223 | 0,8532 | 0,5235 |
| Qwen3.5 + Architektur · v3.1 | **0,6191** | **0,6273** | **0,8543** | **0,5249** |
| DeepSeek V4 Flash direkt | 0,5024 | 0,5168 | 0,8103 | 0,3888 |
| DeepSeek V4 Flash + neuer CV-Kopf | 0,6061 | 0,6140 | 0,8502 | 0,5125 |
| GLM-5.3 direkt | 0,5233 | 0,5351 | 0,8075 | 0,3971 |
| GLM-5.3 + neuer CV-Kopf | 0,5934 | 0,5913 | 0,8513 | 0,4985 |

¹ v3.0 ist ein historischer, teilweise gerundet überlieferter Stand. Die vollständigen neueren Exportwerte stehen in der Excel-Datei.

Die Kopfwerte sind **gepoolte Out-of-fold-Ergebnisse**: Jede Bewertung stammt aus einem äußeren Testfold, dessen eigene Fall-ID beim Training dieses Kopfes ausgeschlossen war. Die direkten LLM-Ausgaben werden auf denselben 998 Zeugnissen ausgewertet; die LLMs selbst wurden nicht trainiert.

„Zusätzliche Architektur“ umfasst Evidenzextraktion, Embeddings, strukturierte Merkmale und Regressionskomponenten. In v3.1 können ein direkter Drei-Klassen-Regressionskopf und ein ordinales Regressionspaar gemischt werden; die direkte LLM-Klasse geht bereits als Merkmal ein. Der Vergleich isoliert daher nicht ausschließlich den Effekt einer logistischen Regression.

**Ergebnis:** Der Macro-F1 steigt bei DeepSeek von **0,5024 auf 0,6061**, bei GLM von **0,5233 auf 0,5934**. Qwen v3.1 erreicht den höchsten beobachteten Gesamt-Macro-F1 dieses Vergleichs (**0,6191**). Die neuen Modelle verwenden allerdings überarbeitete Antwortschemata; der Unterschied zu Qwen ist deshalb kein ausschließlich durch den Modellwechsel verursachter Effekt.

### Klassen 1 und 2

| Modell / Variante | F1 Klasse 1 | F1 Klasse 2 |
|---|---:|---:|
| Qwen3.5 + Architektur · v3.1 | **0,3167** | 0,6114 |
| DeepSeek V4 Flash + neuer CV-Kopf | 0,2699 | **0,6226** |
| GLM-5.3 + neuer CV-Kopf | 0,2484 | 0,6046 |

Qwen erzielt den höchsten Klasse-1-F1, DeepSeek den höchsten Klasse-2-F1. **Klasse 1 bleibt bei allen Varianten eine Schwäche.** Eine reine Klasse-0-Vorhersage würde auf diesen Daten bereits 82,78 % Accuracy erreichen; Accuracy allein ist daher kein geeigneter Hauptmaßstab.

Der beobachtete Macro-F1-Vorsprung von DeepSeek mit Kopf gegenüber GLM mit Kopf beträgt 0,0127. Ein ergänzender gepaarter Bootstrap der OOF-Vorhersagen ergibt ein 95%-Intervall von ungefähr **[−0,0010; 0,0259]**. Es umfasst null; eine generelle Überlegenheit von DeepSeek ist damit nicht belegt. Die Analyse ist bedingt auf die vorhandenen Fold-Modelle und beseitigt keine Trainingsüberschneidungen.

## 3. Transfer des bestehenden Kopfes: Lockbox B

Hier wird der **bestehende Qwen-v3.1-Kopf unverändert** auf DeepSeek- und GLM-Ausgaben angewendet. Anders als in Abschnitt 2 wird kein neuer Kopf für das jeweilige LLM trainiert. Alle vier Varianten beziehen sich auf dieselben 285 bereinigten Lockbox-B-Zeugnisse.

| Modell / Variante | Macro-F1 | Balanced Accuracy | Accuracy | Cohen-κ |
|---|---:|---:|---:|---:|
| DeepSeek V4 Flash roh | 0,5406 | 0,5508 | 0,8357 | 0,4228 |
| DeepSeek V4 Flash + bestehender Qwen-Kopf | 0,5760 | 0,5799 | **0,8386** | 0,4441 |
| GLM-5.3 roh | 0,5393 | 0,5520 | 0,8239 | 0,4083 |
| GLM-5.3 + bestehender Qwen-Kopf | **0,5866** | **0,6062** | 0,8344 | **0,4526** |

**Ergebnis:** Die bestehende Architektur erhöht den Macro-F1 gegenüber der jeweiligen direkten LLM-Ausgabe um **0,0354 bei DeepSeek** und **0,0473 bei GLM**. GLM mit bestehendem Kopf erzielt hier den höchsten beobachteten Macro-F1. Diese Rangfolge bezieht sich auf Lockbox B und ersetzt nicht die anders angelegte CV-Auswertung.

Für GLM war eine dokumentierte Korrektur des Antwortschemas nötig; danach lagen für alle 285 Zeugnisse vollständige Antworten vor. Frühere Fehlversuche sind in den Laufprotokollen erhalten.

## 4. ModernGBERT 1B: Frozen gegenüber LoRA

Bei **Frozen** bleiben die Encoder-Gewichte unverändert; der Klassifikationskopf wird trainiert. Bei **LoRA** werden zusätzlich Adapter im Encoder trainiert. Der Encoder-Zweig bewertet die elf Symptomkriterien.

### Bereinigte Kreuzvalidierung

| Modell / Variante | Macro-F1 | Balanced Accuracy | Accuracy | Cohen-κ |
|---|---:|---:|---:|---:|
| Frozen Encoder + trainierter Kopf | 0,4620 | 0,5383 | 0,6699 | 0,2539 |
| LoRA-Encoder + trainierter Kopf | **0,5436** | **0,5434** | **0,8306** | **0,4249** |

Beide Varianten verwenden dieselben 10.976 Bewertungen und äußeren Testfolds. LoRA erhöht den Macro-F1 um **0,0815**. Der Klasse-1-F1 bleibt dabei mit ungefähr **0,1859** praktisch unverändert. Der ältere Frozen-Lauf mit Macro-F1 0,4694 verwendete noch 10.978 Bewertungen und ist deshalb nicht die passende Kontrollbedingung für diese Differenz.

### Finaler Holdout: 374 Zeugnisse

| Modell / Variante | Macro-F1 | Balanced Accuracy | Accuracy | Cohen-κ |
|---|---:|---:|---:|---:|
| Frozen Encoder + trainierter Kopf | 0,4739 | 0,5590 | 0,7042 | 0,2674 |
| LoRA-Encoder + trainierter Kopf | **0,5834** | **0,5863** | **0,8709** | **0,5058** |

Der Macro-F1 steigt um **0,1095**. Das gepaarte 95%-Bootstrap-Intervall für diese Differenz beträgt **[0,0815; 0,1350]** und spricht im vorliegenden synthetischen Test für eine Verbesserung. Verwendet wurden 2.000 Ziehungen ganzer Fallfamilien. Für die Balanced Accuracy umfasst das Differenzintervall dagegen null: **[−0,0052; 0,0621]**.

Der finale LoRA-Klasse-1-F1 beträgt nur **0,1967**; der Recall liegt bei **17,0 %**. Klasse 2 erreicht hingegen einen F1 von **0,6165**. Der Gesamtgewinn löst die Schwäche der mittleren Klasse somit nicht.

Die lokale LoRA-Inferenz benötigte im Median ungefähr **4,92 Sekunden pro Zeugnis** auf einer AMD Radeon RX 6750 XT mit Vulkan. OCR, Modellstart und Netzwerk sind darin nicht enthalten. Das aktuelle Encoder-Modell ist für die vorhandene bw-cloud-VM mit 1 GB RAM nicht geeignet. Eine parallele LLM-/Encoder-Auswertung wurde nicht integriert oder gemeinsam evaluiert.

## 5. Unsicherheit und Prioritized Review

Die folgende Analyse sortiert einzelne Kriteriumsentscheidungen nach `1 − höchster Klassenwahrscheinlichkeit`. Sie misst, welcher Anteil der Fehler in den 30 % unsichersten Bewertungen liegt.

| Auswertung | Modell / Architektur | Anteil aller Fehler in den unsichersten 30 % |
|---|---|---:|
| CV998 | Qwen3.5 + Kopf · v3.1 | 74,0 % |
| CV998 | DeepSeek V4 Flash + neuer CV-Kopf | 76,0 % |
| CV998 | GLM-5.3 + neuer CV-Kopf | 78,7 % |
| Final-Test 374 | ModernGBERT frozen | 53,5 % |
| Final-Test 374 | ModernGBERT lora | 81,9 % |

Das unterstützt die Idee einer priorisierten Prüfung. Es bedeutet **nicht**, dass nur 30 % der Zeugnisse gelesen werden müssen, dass dieser Fehleranteil tatsächlich durch Reviewer korrigiert wird oder dass bereits eine bestimmte Zeitersparnis nachgewiesen ist. Die Modellwahrscheinlichkeiten sind dadurch auch nicht als verlässliche Prozentangaben kalibriert. Die Encoder-Analyse ist eine ergänzende, explorative Auswertung des bereits geöffneten Finaltests.

## 6. Historische Ergebnisse und externe Referenz

<details>
<summary><strong>Frühe Versionen: Format-50 und Pilot-200</strong></summary>

Die folgenden Werte stammen aus einem wiederholt verwendeten Entwicklungstest mit 50 Zeugnissen, 49 Fall-IDs und 550 Bewertungen je Skala. Sie sind nicht direkt mit den CV998-Werten vergleichbar.

| Version | Macro-F1 Symptome | Macro-F1 Kompetenzen |
|---|---:|---:|
| v2.3 | n. a. | 0,6165 |
| v2.4 | 0,5839 | 0,6514 |
| v2.5 | 0,5064 | 0,6755 |
| v2.5.1 | 0,6096 | 0,6122 |
| v2.5.2 | 0,6024 | 0,6543 |
| v2.5.3 | 0,6053 | n. a. |

Die v2.3-Kompetenzwerte wurden aus dokumentierten Zählwerten rekonstruiert. v2.5.1 bis v2.5.3 sind hier nur gerundet überliefert. Für v2.1/v2.2 liegen keine vollständigen Ergebnisexporte vor. Auf dem separaten Pilot-200 erreichte v2.4 einen Symptom-Macro-F1 von **0,5499**.

Auf **Lockbox A** erreichte Qwen direkt historisch Macro-F1 **0,5400**, die v3.0-Architektur **0,5566**. Lockbox A wurde später für Entwicklungsentscheidungen betrachtet und ist daher kein unberührter Test für diese späteren Änderungen.

</details>

<details>
<summary><strong>Kuhlmeier et al.: externe Ausgangsreferenz</strong></summary>

| Modell / Variante | Macro-F1 | Accuracy | Kappa laut Paper |
|---|---:|---:|---:|
| Qwen2.5 235B | **0,5580** | 0,7110 | **0,5360** |
| GPT-OSS 120B | 0,5210 | 0,7970 | 0,5040 |
| Mixtral 8x22B | 0,5080 | 0,6940 | 0,4700 |
| TiME-de-xs 22M | 0,4720 | **0,8220** | 0,4540 |

Quelle: Kuhlmeier et al. (2026), Tabelle 2, [DOI: 10.1145/3772363.3798770](https://doi.org/10.1145/3772363.3798770). Publizierte, gerundete Werte.

Das Paper verwendet andere, klinisch annotierte Daten und eine Aggregation über 22 Items. Die Werte dienen der Einordnung, nicht als kontrollierter direkter Vergleich mit unseren synthetischen Daten. Der TiME-de-xs-Encoder wurde im Paper feintrainiert; er ist kein untrainierter Encoder. Weitere Paperwerte und Quellenhinweise stehen in der Excel-Datei.

</details>

## 7. Fazit und Grenzen

- **Die zusätzliche LLM-Architektur verbessert den Gesamt-Macro-F1** beider neuen Modelle sowohl im jeweiligen CV-Vergleich als auch beim Transfer des bestehenden Kopfes auf Lockbox B. Nicht jede einzelne Klassenkennzahl verbessert sich.
- **LoRA verbessert ModernGBERT gegenüber Frozen** auf denselben finalen Testdaten. Der unabhängige Vergleich mit den LLMs fehlt, weil diese hier auf anderen Testpopulationen ausgewertet wurden.
- **Seltene Klasse-1-Bewertungen bleiben problematisch.** Beispiel: Auf Lockbox B wurden bei „Gegenstände verlieren“ keine der zwei und bei „Hyperaktivität“ keine der vier Klasse-1-Referenzbewertungen korrekt erkannt – bei allen vier LLM-Varianten. Der entsprechende F1 ist tatsächlich 0, nicht fehlend.
- **Die ursprünglichen Erfolgskriterien wurden nur teilweise erreicht.** Qwen v3.1 verfehlte Kappa ≥ 0,60 sowie mindestens 20 % relative Macro-F1-Verbesserung; erreicht wurden etwa 0,525 bzw. 11,3 %. Die Ziele für Klasse-2-Precision/Recall ≥ 0,60 und mindestens 70 % Fehlererfassung im 30%-Review-Budget wurden erreicht.
- **Synthetische Daten begrenzen die Übertragbarkeit.** Die Ergebnisse belegen Übereinstimmung mit synthetischen Goldlabels, keine klinische Diagnosegüte oder gemessene Verbesserung menschlicher Entscheidungen. Ein widersprüchliches Text/Kriterium-Paar blieb im finalen Encoder-Test erhalten und wurde nicht nachträglich anhand der Labels entfernt.
- **Mögliche Weiterarbeit:** zusätzliche, vielfältige und fachlich geprüfte Klasse-1-Beispiele; gezielte Gewichtung; Prüfung der Wahrscheinlichkeitskalibrierung; reale Review-Evaluation. Ein Nutzen von LLM-/Encoder-Uneinigkeit ist bislang nicht nachgewiesen. Weiteres Tuning anhand bereits betrachteter Testresultate benötigt einen neuen unabhängigen Abschlusstest.

Die Regressionsarchitektur verändert die **Symptombewertungen**. Kompetenzen werden weiterhin direkt vom LLM übernommen; ihre Metriken sind für die jeweiligen Varianten mit und ohne Kopf identisch und in der Excel-Datei separat ausgewiesen.

## Quellen und Nachvollziehbarkeit

| Ergebnisbereich | Primäre Ergebnisdateien / Dokumentation |
|---|---|
| Gesamtübersicht und frühere Versionen | `ADHS_Gesamtauswertung_20260928.xlsx`, Blatt „Quellen“; historische Versionsdokumentation und Exporte |
| LLM-CV998 | `ADHS_CV998_Evaluation.zip`: `comparison.json`, `protocol.json`, Modellmetriken und OOF-Vorhersagen; ergänzende Analyse: `ADHS_CV998_Auswertung.md` |
| Lockbox B | `ADHS_LLM_Evaluation.zip`: `comparison.json`, Protokoll und dokumentierte Schema-Korrektur |
| Encoder-CV | `ModernGBERT_LoRA_Vulkan_Evaluation_20260926.zip`: Gesamt- und Foldmetriken |
| Encoder-Finaltest | `ModernGBERT_Final_Evaluation.zip`: `metrics.json`, `split_audit.json`, Vorhersagen; ergänzende Analyse: `ModernGBERT_Final_Auswertung.md` |

Die Namen der Ergebnisarchive dienen als Quellenangabe; ihre Verfügbarkeit im Repository hängt vom abgelegten Exportstand ab. Der Excel-Link am Anfang dieser README verweist auf die Datei unter `Evaluation/Technical Evaluation/` im GitLab-Repository und ist auf den Commit `b99e84faf3d185a0d4cfbd0b682f3bcd4d1e81f0` festgelegt. Die Modellbezeichnungen DeepSeek V4 Flash und GLM-5.3 entsprechen der Projektzuordnung der Toolbox-Aliase `alias.medium-local` und `alias.complex-local`; ein Alias garantiert keine dauerhaft unveränderte Modellversion.
