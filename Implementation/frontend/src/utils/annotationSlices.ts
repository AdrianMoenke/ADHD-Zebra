import { Annotation, ValenceType } from '../types';

export interface AnnotationSlice {
    start: number;
    end: number;
    annotations: Annotation[];
}

function sameAnnotationSet(a: Annotation[], b: Annotation[]): boolean {
    if (a.length !== b.length) return false;
    return a.every((annotation, index) => annotation.id === b[index].id);
}

/**
 * Split a text into non-overlapping visual slices.
 *
 * Report-level V3.1 decisions may legitimately attach several criteria to the
 * same sentence. The legacy renderer printed overlapping spans repeatedly.
 * Slices keep the text lossless and render every character exactly once while
 * retaining all criterion annotations for review and scoring.
 */
export function buildAnnotationSlices(
    textLength: number,
    annotations: Annotation[]
): AnnotationSlice[] {
    const valid = annotations
        .filter(annotation =>
            Number.isFinite(annotation.start_offset)
            && Number.isFinite(annotation.end_offset)
            && annotation.start_offset >= 0
            && annotation.start_offset < annotation.end_offset
            && annotation.end_offset <= textLength
        )
        .sort((a, b) =>
            a.start_offset - b.start_offset
            || a.end_offset - b.end_offset
            || a.id.localeCompare(b.id)
        );
    const boundaries = Array.from(new Set([
        0,
        textLength,
        ...valid.flatMap(annotation => [
            annotation.start_offset,
            annotation.end_offset,
        ]),
    ])).sort((a, b) => a - b);

    const slices: AnnotationSlice[] = [];
    for (let index = 0; index < boundaries.length - 1; index += 1) {
        const start = boundaries[index];
        const end = boundaries[index + 1];
        if (start === end) continue;
        const active = valid.filter(annotation =>
            annotation.start_offset < end && annotation.end_offset > start
        );
        const previous = slices[slices.length - 1];
        if (
            previous
            && previous.end === start
            && sameAnnotationSet(previous.annotations, active)
        ) {
            previous.end = end;
        } else {
            slices.push({ start, end, annotations: active });
        }
    }
    return slices;
}

export function pickPrimaryAnnotation(
    annotations: Annotation[],
    preferredId?: string | null
): Annotation {
    const preferred = preferredId
        ? annotations.find(annotation => annotation.id === preferredId)
        : undefined;
    if (preferred) return preferred;
    return [...annotations].sort((a, b) => {
        if (a.confidence !== b.confidence) return a.confidence - b.confidence;
        const priority = (annotation: Annotation) => {
            if (annotation.type === ValenceType.SYMPTOM && annotation.severity === 2) return 0;
            if (annotation.type === ValenceType.SYMPTOM) return 1;
            if (annotation.type === ValenceType.COMPETENCE) return 2;
            return 3;
        };
        return priority(a) - priority(b) || a.id.localeCompare(b.id);
    })[0];
}
