// frontend/src/i18n/translations.ts

export type UILanguage = "de" | "en";
export type ZeugnisLanguage = "de"; // Only German available for now

export interface Translations {
  // Header
  appTitle: string;
  appDescription: string;
  loadingSchema: string;

  // Language panel
  languageSettings: string;
  uiLanguage: string;
  zeugnisLanguage: string;
  german: string;
  english: string;

  // Personal data
  personalData: string;
  firstName: string;
  lastName: string;
  classLabel: string;
  school: string;
  supportFocus: string;
  gender: string;
  genderSelect: string;
  genderMale: string;
  genderFemale: string;
  genderDiverse: string;
  classRepeated: string;
  patientId: string;
  patientIdHint: string;
  patientIdPlaceholder: string;

  // Reports
  report: string;
  reportText: string;
  reportTextPlaceholder: string;
  remove: string;
  addReport: string;
  evidenceHighlighted: string;
  selectedText: string;
  addEvidenceFromSelection: string;
  chooseItem: string;
  alsoSetRating: string;

  // Meta fields
  reportType: string;
  reportTypeSelect: string;
  otherType: string;
  otherTypePlaceholder: string;
  semester: string;
  schoolYear: string;
  otherYear: string;
  otherYearPlaceholder: string;

  // ZEBRA items
  zebraItems: string;
  searchItems: string;
  allGroups: string;
  onlyRated: string;
  itemsOf: string;
  rated: string;
  items: string;
  rating: string;
  evidence: string;
  evidencePlaceholder: string;
  evidenceSelectionHint: string;
  addEvidence: string;
  hoverToHighlight: string;
  noItemsLoaded: string;
  ratingSymptomNone: string;
  ratingSymptomMild: string;
  ratingSymptomStrong: string;
  ratingCompetenceNone: string;
  ratingCompetencePresent: string;
  copy: string;
  copied: string;
  polaritySymptom: string;
  polarityCompetence: string;
  evidenceMissing: string;
  evidenceMissingSummary: string;

  // Steps
  stepLabel: string;
  step1Title: string;
  step1Desc: string;
  step2Title: string;
  step2Desc: string;
  step3Title: string;
  step3Desc: string;
  back: string;
  continue: string;
  continueWithPrediction: string;
  continueWithoutPrediction: string;
  predictionHint: string;
  newAnalysis: string;

  // Text tabs
  extractedText: string;
  originalText: string;
  originalPreview: string;
  openPdf: string;

  // Upload
  uploadDocument: string;
  uploadHint: string;
  uploadHintImages: string;
  uploadHintPdfOnly: string;
  uploadExtracting: string;
  uploadTooLarge: string;
  uploadFailed: string;

  // Model & Actions
  predictionModel: string;
  autoPredict: string;
  predicting: string;
  aiFeatureHint: string;
  devSettingsTitle: string;
  devSettingsDesc: string;
  reasoningMode: string;
  reasoningModeWarning: string;
  summaryModel: string;
  summaryModelUnavailable: string;
  ocrSettingsTitle: string;
  ocrModel: string;
  ocrModelHint: string;
  ocrModelUnavailable: string;
  publicModelWarningTitle: string;
  publicModelWarningText: string;
  computeScore: string;
  computing: string;
  exportPdf: string;
  exportJson: string;
  importJson: string;
  saveSession: string;
  loadSession: string;
  saveSessionDesc: string;
  lastModel: string;
  autoPredictOverwrite: string;

  // Notes & Summary
  notes: string;
  notesPlaceholder: string;
  aiSummary: string;
  generateSummary: string;
  generating: string;
  summaryDescription: string;
  summaryPlaceholder: string;
  summaryOutdated: string;
  summaryOutdatedDesc: string;

  // Help
  helpTab: string;
  zebraExplanationTab: string;
  whatIsZebra: string;
  formTab: string;

  // Results
  result: string;
  diagnosis: string;
  symptomScore: string;
  competenceScore: string;
  combinationScore: string;
  cutoff: string;
  rawScores: string;
  symptoms: string;
  competences: string;
  combination: string;
  clinical: string;
  subclinical: string;
  neurotypical: string;
  reports: string;
  criterionMet: string;
  criterionNotMet: string;
  resultsHeadline: string;
  resultsDisclaimer: string;
  resultsReference: string;

  // Step 3 Results Redesign
  itemDistribution: string;
  technicalDetails: string;
  basedOnReports: string;
  criteriaOverview: string;
  allCriteriaMet: string;
  someCriteriaMet: string;
  noCriteriaMet: string;
  thresholdExceeded: string;
  thresholdOk: string;

  // Score calculation template
  evaluation: string;
  rawScoreCalculation: string;
  sumClinicalCriteria: string;
  sumSubclinicalCriteria: string;
  sumSymptoms: string;
  sumTotal: string;
  numberOfReports: string;
  sumNeurotypicalCriteria: string;
  cutoffValuesInterpretation: string;
  rawValue: string;

  // Errors
  errorLoadSchema: string;
  errorPrediction: string;
  errorScore: string;
  errorScoreFirst: string;
  errorPdfExport: string;
  errorNoRatedItems: string;
  errorSummary: string;
  errorSummaryModel: string;
  errorImport: string;
  errorNoValidReports: string;

  // Notifications
  notificationPredictionComplete: string;
  notificationPredictionBody: string;
  notificationPredictionFailed: string;
  notificationPredictionFailedBody: string;

  // Progress
  processingReport: string;
  of: string;
  aiAnalyzing: string;
}

export const translations: Record<UILanguage, Translations> = {
  de: {
    // Header
    appTitle: "Analysiere Schulzeugnisse nach Hinweisen auf ADHS",
    appDescription: "Füge Zeugnisse hinzu, bewerte ADHS-ZEBRA-Items unterstützt durch KI-Vorschläge und erhalte eine strukturierte Auswertung.",
    loadingSchema: "Lade ZEBRA-Schema…",

    // Language panel
    languageSettings: "Spracheinstellungen",
    uiLanguage: "Oberfläche",
    zeugnisLanguage: "Zeugnis-Sprache",
    german: "Deutsch",
    english: "English",

    // Personal data
    personalData: "Personenbezogene Daten",
    firstName: "Vorname",
    lastName: "Nachname",
    classLabel: "Klasse",
    school: "Schule",
    supportFocus: "Förderschwerpunkt",
    gender: "Geschlecht",
    genderSelect: "– Bitte wählen –",
    genderMale: "männlich",
    genderFemale: "weiblich",
    genderDiverse: "divers",
    classRepeated: "Klasse wiederholt",
    patientId: "Patienten-ID (optional)",
    patientIdHint: "Optional: Pseudonymisierte Fall-ID für Dokumentation",
    patientIdPlaceholder: "z.B. Fall-2024-017",

    // Reports
    report: "Zeugnis",
    reportText: "Zeugnistext",
    reportTextPlaceholder: "Zeugnistext hier einfügen",
    remove: "Entfernen",
    addReport: "Zeugnis hinzufügen",
    evidenceHighlighted: "(Evidenz hervorgehoben)",
    selectedText: "Markierter Text",
    addEvidenceFromSelection: "Als Evidenz hinzufügen",
    chooseItem: "Item auswählen",
    alsoSetRating: "Rating automatisch setzen (falls noch 0)",

    // Meta fields
    reportType: "Zeugnisart",
    reportTypeSelect: "-- Auswählen --",
    otherType: "Sonstige Art",
    otherTypePlaceholder: "Bitte angeben...",
    semester: "Halbjahr",
    schoolYear: "Schuljahr",
    otherYear: "Sonstiges Jahr",
    otherYearPlaceholder: "z.B. 1975/76",

    // ZEBRA items
    zebraItems: "ZEBRA-Items",
    searchItems: "🔍 Items suchen...",
    allGroups: "Alle Gruppen",
    onlyRated: "Nur bewertete",
    itemsOf: "von",
    rated: "bewertet",
    items: "Items",
    rating: "Bewertung",
    evidence: "Evidenz (bearbeitbar)",
    evidencePlaceholder: "Evidenz-Zitat",
    evidenceSelectionHint: "Markieren Sie Text im Zeugnis und fügen Sie ihn als Evidenz hinzu.",
    addEvidence: "+ Evidenz hinzufügen",
    hoverToHighlight: "Hover um Evidenz im Text hervorzuheben",
    noItemsLoaded: "Keine ZEBRA-Items geladen.",
    ratingSymptomNone: "Nicht vorhanden",
    ratingSymptomMild: "Leicht ausgeprägt (subklinisch)",
    ratingSymptomStrong: "Stark ausgeprägt (klinisch)",
    ratingCompetenceNone: "Nicht erkennbar",
    ratingCompetencePresent: "Vorhanden",
    copy: "Kopieren",
    copied: "Kopiert!",
    polaritySymptom: "Symptom",
    polarityCompetence: "Kompetenz",
    evidenceMissing: "Bewertung ohne Evidenz",
    evidenceMissingSummary: "{n} Item(s) haben eine Bewertung > 0, aber keine verknüpfte Evidenz.",

    // Steps
    stepLabel: "Schritt",
    step1Title: "Patient & Dokument",
    step1Desc: "Stammdaten und Upload",
    step2Title: "Review & Analyse",
    step2Desc: "Items prüfen",
    step3Title: "Ergebnisse",
    step3Desc: "Auswertung & Bericht",
    back: "Zurück",
    continue: "Weiter",
    continueWithPrediction: "Weiter mit Vorhersage",
    continueWithoutPrediction: "Weiter ohne Vorhersage",
    predictionHint: "Vorhersage füllt die ZEBRA-Items automatisch vor. Du kannst alles anpassen.",
    newAnalysis: "Neue Analyse",

    // Text tabs
    extractedText: "Extrahierter Text",
    originalText: "Original",
    originalPreview: "Original-Vorschau",
    openPdf: "PDF öffnen",

    // Upload
    uploadDocument: "Dokument hochladen",
    uploadHint: "PDF oder Bild hier ablegen oder klicken",
    uploadHintImages: "Unterstützt: PDF, PNG, JPG, WEBP",
    uploadHintPdfOnly: "Nur PDF-Upload verfügbar (Bild-OCR nicht aktiv)",
    uploadExtracting: "Text wird extrahiert...",
    uploadTooLarge: "Datei ist zu groß. Maximal",
    uploadFailed: "Dokument konnte nicht extrahiert werden.",

    // Model & Actions
    predictionModel: "Vorhersage-Modell",
    autoPredict: "Items automatisch ausfüllen",
    predicting: "Analysiere…",
    aiFeatureHint: "KI-gestützte Funktion",
    devSettingsTitle: "Dev-Einstellungen",
    devSettingsDesc: "Nur sichtbar im Dev-Modus",
    reasoningMode: "Reasoning-Modus",
    reasoningModeWarning: "Erhöht Inferenzzeit deutlich!",
    summaryModel: "Zusammenfassungsmodell",
    summaryModelUnavailable: "Kein Zusammenfassungsmodell verfügbar",
    ocrSettingsTitle: "OCR-Einstellungen",
    ocrModel: "OCR-Modell",
    ocrModelHint: "Gilt für neue Uploads in Schritt 1.",
    ocrModelUnavailable: "Kein OCR-Modell verfügbar",
    publicModelWarningTitle: "Hinweis: Öffentliches Modell",
    publicModelWarningText: "Es wird ein öffentliches OpenAI-Modell verwendet. Bitte keine sensiblen Daten hochladen.",
    computeScore: "ZEBRA-Score berechnen",
    computing: "Berechne…",
    exportPdf: "PDF exportieren",
    exportJson: "Report zwischenspeichern (JSON)",
    importJson: "Report laden (JSON)",
    saveSession: "Report zwischenspeichern",
    loadSession: "Report laden",
    saveSessionDesc: "Speichert den aktuellen Report als JSON-Datei zur späteren Wiederherstellung",
    lastModel: "Letztes Vorhersage-Modell",
    autoPredictOverwrite: "Hinweis: „Items automatisch ausfüllen“ überschreibt frühere manuelle Änderungen an Items/Evidenzen.",

    // Notes & Summary
    notes: "Anmerkungen (optional)",
    notesPlaceholder: "Klinische Notizen, die auch im PDF-Export erscheinen…",
    aiSummary: "KI-Zusammenfassung",
    generateSummary: "Generieren",
    generating: "Generiere…",
    summaryDescription: "Erstellt automatisch eine Zusammenfassung der Auffälligkeiten basierend auf den Ratings und Evidenzen. Der Text ist editierbar und wird in den PDF-Export übernommen.",
    summaryPlaceholder: "Hier erscheint die KI-generierte Zusammenfassung. Sie können den Text nach der Generierung bearbeiten...",
    summaryOutdated: "Warnung: Zusammenfassung basiert auf alter Datenlage",
    summaryOutdatedDesc: "Der Zeugnistext hat sich signifikant geändert. Die KI-Zusammenfassung basiert auf den ursprünglichen Daten. Bitte regenerieren Sie die Zusammenfassung.",

    // Help
    helpTab: "Hilfe",
    zebraExplanationTab: "Erklärung ZEBRA",
    whatIsZebra: "Was ist ZEBRA?",
    formTab: "Analyse-Formular",

    // Results
    result: "Ergebnis",
    diagnosis: "Resultat",
    symptomScore: "Symptomscore",
    competenceScore: "Kompetenzscore",
    combinationScore: "Kombinationsscore",
    cutoff: "Cutoff",
    rawScores: "Rohwerte",
    symptoms: "Symptome",
    competences: "Kompetenzen",
    combination: "Kombination",
    clinical: "klinisch",
    subclinical: "subklinisch",
    neurotypical: "neurotypisch",
    reports: "Zeugnisse",
    criterionMet: "Kriterium erfüllt",
    criterionNotMet: "Kriterium nicht erfüllt",
    resultsHeadline: "Auswertung: Hinweise aus Schulzeugnissen",
    resultsDisclaimer: "Diese Auswertung ersetzt keine klinische Diagnostik. Die Ergebnisse dienen ausschließlich als strukturierte Entscheidungshilfe im Rahmen einer fachärztlichen Beurteilung.",
    resultsReference: "Grundlage: Waltereit et al. – ZEBRA (Zeugnis-Beurteilungs-Algorithmus für ADHS)",

    // Step 3 Results Redesign
    itemDistribution: "Item-Verteilung",
    technicalDetails: "Technische Details",
    basedOnReports: "Basierend auf {n} Zeugnissen",
    criteriaOverview: "Kriterien-Übersicht",
    allCriteriaMet: "Alle 3 Kriterien erfüllt",
    someCriteriaMet: "Teilweise erfüllt",
    noCriteriaMet: "Keine Kriterien erfüllt",
    thresholdExceeded: "Grenzwert überschritten",
    thresholdOk: "Im Normalbereich",

    // Score calculation template
    evaluation: "Auswertung",
    rawScoreCalculation: "1. Bildung Rohwerte",
    sumClinicalCriteria: "Summe klinische Kriterien",
    sumSubclinicalCriteria: "Summe subklinische Kriterien",
    sumSymptoms: "Summe Symptome",
    sumTotal: "Summe",
    numberOfReports: "Anzahl Zeugnisse",
    sumNeurotypicalCriteria: "Summe neurotypische Kriterien",
    cutoffValuesInterpretation: "2. Cut-off-Werte und Interpretation",
    rawValue: "Rohwert",

    // Errors
    errorLoadSchema: "ZEBRA-Schema konnte nicht geladen werden.",
    errorPrediction: "Vorhersage fehlgeschlagen. Prüfen Sie das Backend.",
    errorScore: "Score-Berechnung fehlgeschlagen. Prüfen Sie das Backend.",
    errorScoreFirst: "Bitte zuerst Score berechnen.",
    errorPdfExport: "PDF-Export fehlgeschlagen. Prüfen Sie das Backend.",
    errorNoRatedItems: "Keine bewerteten Items gefunden. Bitte zuerst Vorhersage ausführen.",
    errorSummary: "Zusammenfassung konnte nicht generiert werden.",
    errorSummaryModel: "Kein Zusammenfassungsmodell verfügbar.",
    errorImport: "Sitzungsdatei konnte nicht importiert werden. Ungültiges Format.",
    errorNoValidReports: "Keine gültigen Zeugnisse vorhanden. Bitte fügen Sie Zeugnistext hinzu (mind. 20 Zeichen).",

    // Notifications
    notificationPredictionComplete: "Analyse abgeschlossen",
    notificationPredictionBody: "Die ZEBRA-Analyse ist fertig. Klicken Sie, um die Ergebnisse zu sehen.",
    notificationPredictionFailed: "Analyse fehlgeschlagen",
    notificationPredictionFailedBody: "Bei der Analyse ist ein Fehler aufgetreten. Bitte versuchen Sie es erneut.",

    // Progress
    processingReport: "Analysiere Zeugnis",
    of: "von",
    aiAnalyzing: "KI analysiert Zeugnis...",
  },

  en: {
    // Header
    appTitle: "Analyse School Reports for Signs of ADHD",
    appDescription: "Add reports, rate ADHD-ZEBRA items supported by AI suggestions and receive a structured evaluation.",
    loadingSchema: "Loading ZEBRA schema…",

    // Language panel
    languageSettings: "Language Settings",
    uiLanguage: "Interface",
    zeugnisLanguage: "Report Language",
    german: "Deutsch",
    english: "English",

    // Personal data
    personalData: "Personal Data",
    firstName: "First Name",
    lastName: "Last Name",
    classLabel: "Class",
    school: "School",
    supportFocus: "Support Focus",
    gender: "Gender",
    genderSelect: "– Please select –",
    genderMale: "male",
    genderFemale: "female",
    genderDiverse: "diverse",
    classRepeated: "Class repeated",
    patientId: "Patient ID (optional)",
    patientIdHint: "Optional pseudonym for documentation",
    patientIdPlaceholder: "e.g. Case-2024-017",

    // Reports
    report: "Report",
    reportText: "Report text",
    reportTextPlaceholder: "Paste report text here",
    remove: "Remove",
    addReport: "Add report",
    evidenceHighlighted: "(highlighting evidence)",
    selectedText: "Selected text",
    addEvidenceFromSelection: "Add as evidence",
    chooseItem: "Select item",
    alsoSetRating: "Set rating automatically (if still 0)",

    // Meta fields
    reportType: "Report type",
    reportTypeSelect: "-- Select --",
    otherType: "Other type",
    otherTypePlaceholder: "Please specify...",
    semester: "Semester",
    schoolYear: "School year",
    otherYear: "Other year",
    otherYearPlaceholder: "e.g. 1975/76",

    // ZEBRA items
    zebraItems: "ZEBRA Items",
    searchItems: "🔍 Search items...",
    allGroups: "All groups",
    onlyRated: "Only rated",
    itemsOf: "of",
    rated: "rated",
    items: "items",
    rating: "Rating",
    evidence: "Evidence (editable)",
    evidencePlaceholder: "Evidence snippet",
    evidenceSelectionHint: "Select text in the report and add it as evidence.",
    addEvidence: "+ Add evidence",
    hoverToHighlight: "Hover to highlight in text",
    noItemsLoaded: "No ZEBRA items loaded.",
    ratingSymptomNone: "Not present",
    ratingSymptomMild: "Mild (subclinical)",
    ratingSymptomStrong: "Strong (clinical)",
    ratingCompetenceNone: "Not detected",
    ratingCompetencePresent: "Present",
    copy: "Copy",
    copied: "Copied!",
    polaritySymptom: "Symptom",
    polarityCompetence: "Competence",
    evidenceMissing: "Rating without evidence",
    evidenceMissingSummary: "{n} item(s) have a rating > 0 but no linked evidence.",

    // Steps
    stepLabel: "Step",
    step1Title: "Patient & Document",
    step1Desc: "Details and upload",
    step2Title: "Review & Analysis",
    step2Desc: "Check items",
    step3Title: "Results",
    step3Desc: "Evaluation & report",
    back: "Back",
    continue: "Continue",
    continueWithPrediction: "Continue with prediction",
    continueWithoutPrediction: "Continue without prediction",
    predictionHint: "Prediction pre-fills the ZEBRA items. You can adjust everything later.",
    newAnalysis: "New analysis",

    // Text tabs
    extractedText: "Extracted text",
    originalText: "Original",
    originalPreview: "Original preview",
    openPdf: "Open PDF",

    // Upload
    uploadDocument: "Upload document",
    uploadHint: "Drop PDF or image here, or click to browse",
    uploadHintImages: "Supported: PDF, PNG, JPG, WEBP",
    uploadHintPdfOnly: "PDF only (image OCR unavailable)",
    uploadExtracting: "Extracting text...",
    uploadTooLarge: "File too large. Maximum",
    uploadFailed: "Document extraction failed.",

    // Model & Actions
    predictionModel: "Prediction model",
    autoPredict: "Auto predict items",
    predicting: "Predicting…",
    aiFeatureHint: "AI-powered feature",
    devSettingsTitle: "Dev settings",
    devSettingsDesc: "Visible in dev mode only",
    reasoningMode: "Reasoning Mode",
    reasoningModeWarning: "Significantly increases inference time!",
    summaryModel: "Summary model",
    summaryModelUnavailable: "No summary model available",
    ocrSettingsTitle: "OCR settings",
    ocrModel: "OCR model",
    ocrModelHint: "Applies to new uploads in step 1.",
    ocrModelUnavailable: "No OCR model available",
    publicModelWarningTitle: "Warning: Public model",
    publicModelWarningText: "A public OpenAI model is selected. Do not upload sensitive data.",
    computeScore: "Compute ZEBRA score",
    computing: "Computing…",
    exportPdf: "Export PDF",
    exportJson: "Save session (JSON)",
    importJson: "Load session (JSON)",
    saveSession: "Save session",
    loadSession: "Load session",
    saveSessionDesc: "Saves the current report as a JSON file for later restoration",
    lastModel: "Last prediction model",
    autoPredictOverwrite: "Note: “Auto predict items” overwrites previous manual changes to items/evidence.",

    // Notes & Summary
    notes: "Notes (optional)",
    notesPlaceholder: "Clinical notes that will also appear in the PDF export…",
    aiSummary: "AI Summary",
    generateSummary: "Generate",
    generating: "Generating…",
    summaryDescription: "Automatically creates a summary of findings based on ratings and evidence. The text is editable and will be included in the PDF export.",
    summaryPlaceholder: "The AI-generated summary will appear here. You can edit the text after generation...",
    summaryOutdated: "Warning: Summary based on outdated data",
    summaryOutdatedDesc: "The report text has changed significantly. The AI summary is based on the original data. Please regenerate the summary.",

    // Help
    helpTab: "Help",
    zebraExplanationTab: "ZEBRA explanation",
    whatIsZebra: "What is ZEBRA?",
    formTab: "Analysis Form",

    // Results
    result: "Result",
    diagnosis: "Result",
    symptomScore: "Symptom score",
    competenceScore: "Competence score",
    combinationScore: "Combination score",
    cutoff: "Cutoff",
    rawScores: "Raw scores",
    symptoms: "Symptoms",
    competences: "Competences",
    combination: "Combination",
    clinical: "clinical",
    subclinical: "subclinical",
    neurotypical: "neurotypical",
    reports: "Reports",
    criterionMet: "criterion met",
    criterionNotMet: "criterion not met",
    resultsHeadline: "Evaluation: Indicators from School Reports",
    resultsDisclaimer: "This evaluation does not replace clinical diagnostics. The results serve solely as a structured decision aid within a specialist assessment.",
    resultsReference: "Based on: Waltereit et al. – ZEBRA (School Report Assessment Algorithm for ADHD)",

    // Step 3 Results Redesign
    itemDistribution: "Item Distribution",
    technicalDetails: "Technical Details",
    basedOnReports: "Based on {n} reports",
    criteriaOverview: "Criteria Overview",
    allCriteriaMet: "All 3 criteria met",
    someCriteriaMet: "Partially met",
    noCriteriaMet: "No criteria met",
    thresholdExceeded: "Threshold exceeded",
    thresholdOk: "Within normal range",

    // Score calculation template
    evaluation: "Evaluation",
    rawScoreCalculation: "1. Raw Score Calculation",
    sumClinicalCriteria: "Sum clinical criteria",
    sumSubclinicalCriteria: "Sum subclinical criteria",
    sumSymptoms: "Sum symptoms",
    sumTotal: "Sum",
    numberOfReports: "Number of reports",
    sumNeurotypicalCriteria: "Sum neurotypical criteria",
    cutoffValuesInterpretation: "2. Cut-off Values and Interpretation",
    rawValue: "Raw value",

    // Errors
    errorLoadSchema: "Could not load ZEBRA schema.",
    errorPrediction: "Prediction failed. Check backend.",
    errorScore: "Score calculation failed. Check backend.",
    errorScoreFirst: "Please compute score first.",
    errorPdfExport: "PDF export failed. Check backend.",
    errorNoRatedItems: "No rated items found. Please run prediction first.",
    errorSummary: "Summary generation failed.",
    errorSummaryModel: "No summary model available.",
    errorImport: "Could not import session file. Invalid format.",
    errorNoValidReports: "No valid reports found. Please add report text (at least 20 characters).",

    // Notifications
    notificationPredictionComplete: "Analysis complete",
    notificationPredictionBody: "ZEBRA analysis has finished. Click to view results.",
    notificationPredictionFailed: "Analysis failed",
    notificationPredictionFailedBody: "An error occurred during analysis. Please try again.",

    // Progress
    processingReport: "Processing report",
    of: "of",
    aiAnalyzing: "AI analyzing report...",
  },
};
