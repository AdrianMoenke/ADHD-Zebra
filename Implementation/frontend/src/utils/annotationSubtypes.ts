// Muss zu SYMPTOM_DEFINITIONS / COMPETENCE_DEFINITIONS in backend/app/core/labels.py passen,
// sonst fließt der Subtyp nicht in den Max-Pooling-Score ein.

export const SYMPTOM_SUBTYPES = [
    "Flüchtigkeitsfehler",
    "Unaufmerksamkeit",
    "Nicht zuhören",
    "Aufgaben nicht fertig bekommen",
    "Planlose Aufgabenorganisation",
    "Aufgabenvermeidung",
    "Gegenstände verlieren",
    "Ablenkung",
    "Vergesslichkeit",
    "Hyperaktivität",
    "Impulsivität",
];

export const COMPETENCE_SUBTYPES = [
    "Sorgfältiges Arbeiten",
    "Aufmerksamkeit",
    "Fokussiertes Arbeiten",
    "Vollständige Aufgabenbearbeitung",
    "Gute Aufgabenorganisation",
    "Arbeitet gerne",
    "Vollständigkeit von Arbeitsmaterialien",
    "Lässt sich nicht ablenken",
    "Denkt an Pflichten und Aufgaben",
    "Psychomotorische Ausgeglichenheit",
    "Altersangemessenes verbales Verhalten",
];

/**
 * Preselection for an edit form: the model stores subtypes as "Hyperaktivität (0.80) | Impulsivität (0.55)",
 * which never equals a list entry verbatim. Falls back to the first subtype of the list.
 */
export function primarySubtype(subcategory: string | undefined, subtypes: string[]): string {
    const first = (subcategory ?? '').split('|')[0].replace(/\s*\([^()]*\)\s*$/, '').trim();
    return subtypes.includes(first) ? first : subtypes[0];
}
