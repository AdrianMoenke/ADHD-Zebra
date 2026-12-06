// Grenzwerte und Erklärtexte an einer Stelle, damit Tooltips, Nutzungsanleitung und Product Tour
// dasselbe sagen. Die Cut-offs müssen zu calculate_aggregation in backend/app/core/services.py passen.
import { LOW_CONFIDENCE_THRESHOLD, PRIORITIZED_MIN_REVIEW_COUNT } from '../types';

export const CUTOFF_INTEGRATED = 0.59;
export const CUTOFF_SYMPTOM = 2.94;
export const CUTOFF_COMPETENCE = 1.93;

/** Modellsicherheit ab hier „hoch" bzw. „mittel" */
export const CONFIDENCE_HIGH = 0.9;
export const CONFIDENCE_MEDIUM = 0.7;

const decimal = (value: number) => value.toFixed(2).replace('.', ',');
const percent = (value: number) => `${Math.round(value * 100)} %`;

export const SCORE_HELP = {
    integrated: `Symptomscore minus Kompetenzscore. Ein Wert über ${decimal(CUTOFF_INTEGRATED)} gilt als klinisch auffällig. `
        + 'Hinweis: Der Cut-off basiert ausschließlich auf sächsischen Grundschulzeugnissen und ist möglicherweise nicht auf andere Bundesländer übertragbar.',
    symptom: 'Punkte der als Symptom erkannten Kriterien (je Kriterium subklinisch 1, klinisch 2 Punkte), gemittelt über die Schuljahre. '
        + `Ein Durchschnitt über ${decimal(CUTOFF_SYMPTOM)} gilt als auffällig.`,
    competence: 'Punkte der erkannten Kompetenzen (je Kriterium 1 Punkt), gemittelt über die Schuljahre. '
        + `Ein Durchschnitt unter ${decimal(CUTOFF_COMPETENCE)} gilt als auffällig, weil dann nur wenige Ressourcen beschrieben sind.`,
    confidence: 'Wie sicher sich das Modell bei seinen Annotationen ist – je Textpassage, je Dokument und im Durchschnitt über alle Annotationen. '
        + `Ab ${percent(CONFIDENCE_HIGH)} hoch, ab ${percent(CONFIDENCE_MEDIUM)} mittel, darunter niedrig. `
        + 'Sie beschreibt das Modell, nicht die Wahrscheinlichkeit einer ADHS-Diagnose.',
    irrelevant: 'Passagen ohne Bezug zu Symptomen oder Kompetenzen (grau durchgestrichen). Sie fließen nicht in die Scores ein.',
};

/** Scores eines einzelnen Zeugnisses (Details-Tab) */
export const FILE_SCORE_HELP = {
    symptom: 'Punkte dieses Zeugnisses: je erkanntem Symptom-Kriterium subklinisch 1, klinisch 2 Punkte. '
        + 'Die Grenzwerte gelten für den Durchschnitt über alle Zeugnisse (siehe Übersicht).',
    competence: 'Punkte dieses Zeugnisses: 1 Punkt je erkanntem Kompetenz-Kriterium. '
        + 'Die Grenzwerte gelten für den Durchschnitt über alle Zeugnisse (siehe Übersicht).',
};

/** Kurze Grenzwert-Übersicht für Tour und Hilfe */
export const CUTOFF_SUMMARY = `Auffällig ist ein Integrated Index über ${decimal(CUTOFF_INTEGRATED)}, `
    + `ein Symptomscore über ${decimal(CUTOFF_SYMPTOM)} oder ein Kompetenzscore unter ${decimal(CUTOFF_COMPETENCE)}.`;

export const REVIEW_MODE_HELP = {
    full: 'Alle Annotationen werden geprüft, unabhängig von der Modellsicherheit. Die Sicherheit steht bei jedem Eintrag.',
    prioritized: `Geprüft werden alle Annotationen unter ${percent(LOW_CONFIDENCE_THRESHOLD)} Sicherheit, `
        + `mindestens aber die ${PRIORITIZED_MIN_REVIEW_COUNT} unsichersten.`,
    quick: 'Keine manuelle Prüfung: Die Modellergebnisse werden unverändert übernommen und der PDF-Report sofort heruntergeladen.',
    recommendation: `Empfehlung: Liegt die durchschnittliche Modellsicherheit unter ${percent(LOW_CONFIDENCE_THRESHOLD)}, das Vollständige Review; `
        + `liegt sie darüber, aber einzelne Annotationen darunter, das Priorisierte Review; liegen alle Annotationen bei mindestens ${percent(LOW_CONFIDENCE_THRESHOLD)}, das Schnelle Review. `
        + 'Die Wahl bleibt bei Ihnen.',
};
