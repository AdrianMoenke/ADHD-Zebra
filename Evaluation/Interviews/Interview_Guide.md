# Interviewleitfaden – ADHS-Anamnese

---

## 1. Einleitung & Vorbereitung

### Ziel des Interviews

Feedback zum Prototypen einholen, insbesondere zu:

- Usability und Verständlichkeit der drei Interaktionsmodi
- Verhältnis von Prüfaufwand und wahrgenommener Ergebnisqualität
- Relevanz, Nachvollziehbarkeit und Darstellung der Analyseergebnisse
- Praktischen Anforderungen der Clinicians
- Validierung der Implementierung und der gewählten Methoden

### Rahmenbedingungen

- Das Meeting wird mit Einwilligung der Teilnehmenden aufgezeichnet und transkribiert.
- **Think-Aloud-Methode:** Die Clinicians werden gebeten, ihre Gedanken, Erwartungen und Unsicherheiten während der Nutzung laut auszusprechen.
- Hilfestellungen möglichst erst geben, nachdem die Person selbst einen Lösungsweg versucht hat.
- Für jeden Reviewmodus nach Möglichkeit Bearbeitungszeit, benötigte Hilfestellungen und erkennbare Fehler notieren.
- Falls mehrere Clinicians teilnehmen, die Reihenfolge der drei Reviewmodi zwischen den Personen variieren, um Reihenfolge- und Lerneffekte zu reduzieren.

---

## 2. Ablauf des Interviews

### Schritt 1: Einführung (5–10 Minuten)

- Vorstellung des Teams und des Projekts.
- Erklärung des Ziels des Interviews und der Think-Aloud-Methode.
- Einwilligung zur Aufzeichnung einholen.
- Klärung von Fragen vorab.

### Schritt 2: Vorstellung des Prototyps (5 Minuten)

- Kurze Demo des Systems mit einem Beispielzeugnis.
- Nur die Grundidee der drei Interaktionsmodi erklären, ohne deren Bewertung vorwegzunehmen:
  - Quick Review Mode
  - Prioritized Review Mode
  - Full Review Mode

### Schritt 3: Praxistest durch die Clinicians (30–40 Minuten)

- Die Clinicians erhalten den Prototypen und ein Beispielzeugnis und führen die Aufgaben aus Abschnitt 3 möglichst selbstständig durch.
- Nach jedem Reviewmodus kurz festhalten:
  - Was wurde tatsächlich geprüft?
  - Wo bestand Unsicherheit?
  - War das Maß an Kontrolle ausreichend?
  - Wie hoch war der wahrgenommene Aufwand?

### Schritt 4: Diskussion & Feedback (15–20 Minuten)

- Klärung der offenen Fragen aus Abschnitt 4.
- Raum für freies Feedback und Verbesserungsvorschläge.

---

## 3. Aufgaben für die Clinicians

Die Clinicians sollen folgende konkrete Aufgaben im Prototypen durchführen:

### Dokumentenmanagement

- Lade ein Zeugnis als PDF hoch.
- Falls vorhanden und technisch unterstützt: Teste zusätzlich einen realistischen Scan oder ein Foto mit nicht vollständig sauberer Texterkennung.
- Vergleiche den erkannten Text mit dem Original und korrigiere mindestens einen Erkennungsfehler.

### Interaktionsmodi testen

- Wähle den **Quick Review Mode** und durchlaufe die Analyse.
- Wähle den **Prioritized Review Mode** und durchlaufe die Analyse.
- Wähle den **Full Review Mode** und durchlaufe die Analyse.
- Erkläre jeweils laut, was aufgrund der Bezeichnung und der angezeigten Informationen geprüft werden soll.

### Analyseergebnisse prüfen

- Wie hoch ist der Symptomscore?
- Wie hoch ist der Integrated Index?
- Wie hoch ist der Kompetenzscore?
- Wie hoch ist die Modellsicherheit und worauf bezieht sich dieser Wert?
- Welcher Verdacht wird angezeigt?
- Wie oft wurde **„planlose Aufgabenorganisation“** erwähnt (Anzahl Dokumente)? Bitte prüfen, ob die Zählung korrekt ist.
- Wie oft wurde **„Aufmerksamkeit“** erwähnt (Anzahl Dokumente)? Bitte prüfen, ob die Zählung korrekt ist.
- Sind die Symptome über die Zeit besser geworden, das heißt, hat sich der Symptomscore verringert?
- Wie hoch war der Symptomscore für **Impulsivität in der zweiten Klasse**?
- Wie hoch war der Symptomscore für **Ablenkung in der dritten Klasse**?
- Welche Passagen im Zeugnis sind irrelevant oder zeigen Kompetenz?
- Überarbeite Kategorie, Subtype und Schweregrad einer Textpassage.
- Versuche, eine Aussage im Ergebnis oder Report bis zur zugrunde liegenden Zeugnispassage zurückzuverfolgen.

### Report & Datenmanagement

- Exportiere den Report als PDF.
- Lass dir alle bisherigen Analysen anzeigen.
- Starte eine neue Analyse.

---

## 4. Offene Kernfragen an die Clinicians

Die früheren Interviews haben den allgemeinen Diagnoseprozess, die grundlegende Bedienung, übliche Dateiformate, den PDF-Export und die Ablage in der Patientenakte bereits ausführlich behandelt. Diese Themen werden daher nicht erneut allgemein abgefragt. Offen sind jedoch noch die zusätzliche Speicherung im Tool und eine mögliche Stapelverarbeitung:

1. **Persistente Speicherung:** Reicht es aus, den Report in der elektronischen Patientenakte abzulegen, oder sollten Dokumente und Analysen zusätzlich dauerhaft im Tool gespeichert und später erneut aufgerufen werden können?

2. **Bulk Upload:** Sollte das Tool den gemeinsamen Upload und die automatische Verarbeitung mehrerer Zeugnisse ermöglichen? Wäre dies vor allem für mehrere Zeugnisse derselben Person oder auch für Dokumente mehrerer Personen hilfreich?

Der weitere Schwerpunkt liegt auf den noch offenen Fragen zu den drei Reviewmodi:

3. **Verständlichkeit und Einsatz:** War klar, worin sich Quick, Prioritized und Full Review unterscheiden? Für welche Fälle würden Sie welchen Modus verwenden?

4. **Auswahl des Modus:** Sollten Clinicians den Modus selbst auswählen oder sollte das System auf Grundlage der Modellunsicherheit einen Modus empfehlen? Müsste diese Empfehlung immer übersteuerbar sein?

5. **Qualität der Priorisierung:** Hat der Prioritized Review tatsächlich die Stellen hervorgehoben, die Sie zuerst oder besonders gründlich prüfen würden? Wurden relevante Stellen nicht ausreichend priorisiert?

6. **Darstellung der Unsicherheit:** Reicht eine Modellsicherheit für die gesamte Analyse oder benötigen Sie Unsicherheitswerte pro Dokument, Kategorie oder Textpassage?

7. **Notwendige Kontrolle:** Welche Fehler dürfen auch im Quick Review keinesfalls ungeprüft bleiben, beispielsweise übersehene Symptome, falsche Evidenzzuordnungen, Doppelzählungen oder falsche Schweregrade?

8. **Aufwand und Qualität:** Welcher Modus bietet das beste Verhältnis zwischen Zeitaufwand und ausreichender Prüfqualität? Wie viel Zeit wäre für einen typischen Fall maximal vertretbar?

9. **Weitere Reduktion des Aufwands:** Welche Prüfschritte könnte das System noch stärker automatisieren oder weglassen, ohne dass die Ergebnisqualität aus Ihrer Sicht zu stark sinkt?

---

## 5. Abschluss & nächste Schritte

### Fragen zum Vertrauen in das Modell

- Stellen Sie sich vor, der Quick Review zeigt eine hohe Modellsicherheit und keine besonders unsicheren Passagen: Würden Sie den Report nach einer kurzen Plausibilitätsprüfung übernehmen? Warum oder warum nicht?
- In welchen Fällen würden Sie unabhängig von der angezeigten Sicherheit immer einen Full Review durchführen?
- Welche Nachweise oder Erklärungen bräuchten Sie, damit die angezeigte Modellsicherheit für Sie handlungsrelevant wird?
- Ist ausreichend klar, dass das Ergebnis nur ein Baustein der Anamnese und keine eigenständige ADHS-Diagnose ist?

### Feedback zur Software

- Was war der größte praktische Mehrwert der Software?
- Was wäre im Arbeitsalltag das größte Hindernis für die Nutzung?
- Wenn vor der nächsten Version nur eine Sache geändert werden könnte: Welche sollte das sein?
- Gab es etwas, das unbedingt unverändert bleiben sollte?

### Sonstiges

- Gibt es einen wichtigen Fall, eine Fehlerquelle oder eine Anforderung, die im Interview noch nicht angesprochen wurde?

### Zusammenfassung & Ausblick

- Wichtigste Erkenntnisse gemeinsam kurz zusammenfassen und von den Teilnehmenden bestätigen oder korrigieren lassen.
- Ausblick auf die nächsten Schritte geben, zum Beispiel Iteration des Prototyps und weitere Tests.
- Für die Teilnahme und das Feedback danken.
