# Evaluation · ADHS-ZEBRA

**Stand: 28. September 2026**

Technische Evaluation der automatischen Bewertung von Grundschulzeugnissen. Untersucht wurden direkte LLM-Bewertungen, eine zusätzliche Evidenz-/Regressionsarchitektur sowie ein deutscher Encoder mit trainiertem Klassifikationskopf, jeweils mit und ohne LoRA-Anpassung des Encoders.

**[Vollständige Excel-Gesamtauswertung öffnen](ADHS_Gesamtauswertung_20260928.xlsx)** — inklusive früher Versionen, Klassen- und Kriterienwerten, Konfusionsmatrizen, Fold-Ergebnissen, Konfidenzintervallen und Quellen.

> **Leseregel:** Fett markiert den höchsten beobachteten Wert innerhalb der jeweiligen Tabelle. Unterschiede sind damit nicht automatisch statistisch abgesichert. Ergebnisse verschiedener Datensätze oder Evaluationsprotokolle ergeben keine gemeinsame Rangliste. Alle Scores sind auf der Skala 0–1 angegeben; `n. a.` bedeutet „nicht verfügbar“ und ist von einem tatsächlichen Wert `0,0000` zu unterscheiden.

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

„Zusätzliche Architektur“ umfasst Evidenzextraktion, Embeddings, Regressionskomponenten und je nach gewählter Konfiguration die Mischung mit direkten Modellbewertungen. Der Vergleich isoliert daher nicht ausschließlich den Effekt einer logistischen Regression.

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
- **Die ursprünglichen, selbstgesetzten Erfolgskriterien wurden nur teilweise erreicht.** Qwen v3.1 verfehlte Kappa ≥ 0,60 sowie mindestens 20 % relative Macro-F1-Verbesserung; erreicht wurden etwa 0,525 bzw. 11,3 %. Die Ziele für Klasse-2-Precision/Recall ≥ 0,60 und mindestens 70 % Fehlererfassung im 30%-Review-Budget wurden erreicht.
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

Die Namen der Ergebnisarchive dienen als Quellenangabe; ihre Verfügbarkeit im Repository hängt vom abgelegten Exportstand ab. Die Excel-Datei muss für den Link am Anfang dieser README im selben Ordner liegen. Die Modellbezeichnungen DeepSeek V4 Flash und GLM-5.3 entsprechen der Projektzuordnung der Toolbox-Aliase `alias.medium-local` und `alias.complex-local`; ein Alias garantiert keine dauerhaft unveränderte Modellversion.
