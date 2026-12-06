import { Annotation, AnalysisCategory, ValenceType } from '../types';
import { CONFIDENCE_HIGH, CONFIDENCE_MEDIUM } from './explanations';

// Einheitliche Farbgebung nach dem Kliniker-Interview vom 22.09.: Die Ampel steht nur für die
// Ausprägung (klinisch/auffällig = rot, subklinisch = gelb, unauffällig = grün); Symptom und
// Kompetenz haben eigene Farben (orange, blau). Kein Symptom/Kompetenz = grau, die Modellsicherheit
// ist neutral (Graustufen), „Überprüfung erforderlich" violett.
// CSS-Dateien und der PDF-Report nutzen dieselben Werte.
export const CATEGORY_COLORS = {
    symptom: '#f97316',
    competence: '#3b82f6',
    klinisch: '#ef4444',
    subklinisch: '#f59e0b',
    none: '#94a3b8',
} as const;

/**
 * Tailwind-Klassen für markierte Textstellen (Details-Tab und Review-Seite): die Füllung zeigt die
 * Kategorie, bei Symptomen zeigt die Unterstreichung die Ausprägung (klinisch rot, subklinisch gelb).
 */
export function annotationHighlightClasses(ann: Pick<Annotation, 'type' | 'category' | 'severity'>): string {
    if (ann.type === ValenceType.COMPETENCE) {
        return 'bg-blue-100 text-blue-900 border-blue-400';
    }
    if (ann.type === ValenceType.IRRELEVANT || ann.category === AnalysisCategory.IRRELEVANT) {
        return 'bg-slate-100 text-slate-500 border-slate-300 line-through decoration-slate-400';
    }
    return `bg-orange-100 text-orange-900 ${ann.severity >= 2 ? 'border-red-500' : 'border-amber-400'}`;
}

/** Tailwind-Klassen für das Klinisch/Subklinisch-Badge eines Symptoms. */
export function severityBadgeClasses(severity: number): string {
    return severity >= 2
        ? 'bg-red-100 border-red-300 text-red-800'
        : 'bg-amber-100 border-amber-300 text-amber-800';
}

export type ConfidenceLevel = 'high' | 'medium' | 'low';

export function confidenceLevel(confidence: number): ConfidenceLevel {
    return confidence >= CONFIDENCE_HIGH ? 'high' : confidence >= CONFIDENCE_MEDIUM ? 'medium' : 'low';
}

/** Neutrale Graustufen, damit die Modellsicherheit nicht mit der Ampel der Ausprägung verwechselt wird. */
export function confidenceBadgeClasses(confidence: number): string {
    return {
        high: 'bg-slate-700 text-white border-slate-800',
        medium: 'bg-slate-200 text-slate-800 border-slate-300',
        low: 'bg-white text-slate-600 border-slate-300',
    }[confidenceLevel(confidence)];
}

/** Markierung „Überprüfung erforderlich" – violett, weil Blau für Kompetenzen steht. */
export const REVIEW_NEEDED_RING = 'ring-2 ring-violet-500 ring-opacity-70';
export const REVIEW_NEEDED_ICON = 'text-violet-600';
