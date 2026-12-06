import { AnalysisFile, Annotation } from '../types';

/**
 * Sammelt alle Annotationen aus den fertig analysierten Dateien.
 */
export function collectAnnotations(files: AnalysisFile[]): Annotation[] {
    return files
        .filter(f => f.status === 'done' && f.result)
        .flatMap(f => f.result!.content.annotations);
}

/**
 * Erklärt die angezeigte Sicherheit, wenn sie per Uncertainty Sampling aus mehreren
 * Durchläufen kombiniert wurde. Gibt undefined zurück, wenn es nur einen Durchlauf gab.
 */
export function confidenceExplanation(annotation: Annotation): string | undefined {
    if (!annotation.n_samples || annotation.n_samples < 2) return undefined;
    return `Kombiniert aus der Übereinstimmung von ${annotation.n_samples} Durchläufen `
        + 'und der Selbsteinschätzung des Modells';
}

/**
 * Berechnet die durchschnittliche Modellsicherheit (0..1) über alle
 * Annotationen der fertig analysierten Dateien.
 *
 * Gibt null zurück, wenn keine Annotationen vorhanden sind.
 */
export function calcModelConfidence(files: AnalysisFile[]): number | null {
    const annotations = collectAnnotations(files);
    if (annotations.length === 0) return null;
    const sum = annotations.reduce((acc, a) => acc + (a.confidence ?? 0), 0);
    return sum / annotations.length;
}

export function calcFileModelConfidence(file: AnalysisFile): number | null {
    if (file.status !== 'done' || !file.result) return null;
    const annotations = file.result.content.annotations;
    if (annotations.length === 0) return null;
    return annotations.reduce((sum, annotation) => sum + (annotation.confidence ?? 0), 0) / annotations.length;
}
