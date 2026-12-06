// Mapping subcategory → main criterion
export const INATTENTION_SUBS = ['A1a', 'A1b', 'A1c', 'A1d', 'A1e', 'A1f', 'A1g', 'A1h', 'A1i'];

// Mapping subcategory → German label for symptom criteria
export const SYMPTOM_SUB_MAP: Record<string, string> = {
    'A1a': 'Flüchtigkeitsfehler',
    'A1b': 'Unaufmerksamkeit',
    'A1c': 'Nicht zuhören',
    'A1d': 'Aufgaben nicht fertig bekommen',
    'A1e': 'Planlose Aufgabenorganisation',
    'A1f': 'Aufgabenvermeidung',
    'A1g': 'Gegenstände verlieren',
    'A1h': 'Ablenkung',
    'A1i': 'Vergesslichkeit',
    'Hyperactivity': 'Hyperaktivität',
    'Impulsivity': 'Impulsivität',
};

// Mapping subcategory → German label for competence criteria
export const COMPETENCE_SUB_MAP: Record<string, string> = {
    'A1a': 'Sorgfältiges Arbeiten',
    'A1b': 'Aufmerksamkeit',
    'A1c': 'Fokussiertes Arbeiten',
    'A1d': 'Vollständige Aufgabenbearbeitung',
    'A1e': 'Gute Aufgabenorganisation',
    'A1f': 'Arbeitet gerne',
    'A1g': 'Vollständigkeit von Arbeitsmaterialien',
    'A1h': 'Lässt sich nicht ablenken',
    'A1i': 'Denkt an Pflichten und Aufgaben',
    'Hyperactivity': 'Psychomotorische Ausgeglichenheit',
    'Impulsivity': 'Altersangemessenes verbales Verhalten',
};

// Reverse Mapping: German Label → Code (A1a etc.)
export const LABEL_TO_CODE: Record<string, string> = {};
Object.entries(SYMPTOM_SUB_MAP).forEach(([code, label]) => {
    LABEL_TO_CODE[label] = code;
});
Object.entries(COMPETENCE_SUB_MAP).forEach(([code, label]) => {
    LABEL_TO_CODE[label] = code;
});
