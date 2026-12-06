/**
 * Frontend score recalculation — mirrors backend max_pool_scoring.py + services.py
 *
 * Max-pool scoring per subtype criterion:
 *   Symptom:    11 subtypes, severity 2→2pts / severity 1→1pt, keep MAX per subtype. Max total = 22
 *   Competence: 11 subtypes, 1pt each (max-pooled). Max total = 11
 *
 * integrated_index = symptom_score - competence_score
 */

import { Annotation, AnalysisFile, AnalysisMetrics, YearMetric, ValenceType } from '../types';

// Must match backend SYMPTOM_DEFINITIONS keys exactly
const SYMPTOM_SUBTYPES = [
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

// Must match backend COMPETENCE_DEFINITIONS keys exactly
const COMPETENCE_SUBTYPES = [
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
 * Extract the top-1 label from a subcategory string.
 * Mirrors backend top1_label(): strips everything after "|" or "(" and trims.
 * e.g. "Flüchtigkeitsfehler (85%)" → "Flüchtigkeitsfehler"
 *      "Ablenkung|Vergesslichkeit"  → "Ablenkung"
 */
function top1Label(subcategory: string | undefined): string {
    if (!subcategory || subcategory.trim() === '-') return '-';
    return subcategory.split('|')[0].split('(')[0].trim() || '-';
}

/**
 * Recalculate per-file metrics from its annotations (max-pool scoring).
 */
export function recalculateFileMetrics(
    annotations: Annotation[],
    year: number
): YearMetric {
    const symptomBuckets: Record<string, number> = {};
    SYMPTOM_SUBTYPES.forEach(k => { symptomBuckets[k] = 0; });

    const competenceBuckets: Record<string, number> = {};
    COMPETENCE_SUBTYPES.forEach(k => { competenceBuckets[k] = 0; });

    for (const ann of annotations) {
        const label = top1Label(ann.subcategory);

        if (ann.type === ValenceType.SYMPTOM) {
            if (!(label in symptomBuckets)) continue;
            const points = ann.severity === 2 ? 2 : 1;
            if (points > symptomBuckets[label]) {
                symptomBuckets[label] = points;
            }
        } else if (ann.type === ValenceType.COMPETENCE) {
            if (!(label in competenceBuckets)) continue;
            competenceBuckets[label] = 1;
        }
    }

    const symptomScore = Object.values(symptomBuckets).reduce((a, b) => a + b, 0);
    const competenceScore = Object.values(competenceBuckets).reduce((a, b) => a + b, 0);

    return {
        year,
        symptom_score: Math.round(symptomScore * 10000) / 10000,
        competence_score: Math.round(competenceScore * 10000) / 10000,
        integrated_index: Math.round((symptomScore - competenceScore) * 10000) / 10000,
    };
}

/**
 * Recalculate aggregated metrics from all finished files.
 * Mirrors backend calculate_aggregation() in services.py.
 */
export function recalculateAggregatedMetrics(files: AnalysisFile[]): AnalysisMetrics {
    const doneFiles = files.filter(f => f.status === 'done' && f.result);
    if (doneFiles.length === 0) {
        return {
            integrated_index: 0,
            dominant_subtype: 'N/A',
            timeline: [],
            avg_symptom_score: 0,
            avg_competence_score: 0,
        };
    }

    // 1. Group by year
    const yearMap: Record<number, { sym: number[]; comp: number[] }> = {};
    for (const f of doneFiles) {
        const y = f.result!.file_metrics.year;
        if (!yearMap[y]) yearMap[y] = { sym: [], comp: [] };
        yearMap[y].sym.push(f.result!.file_metrics.symptom_score);
        yearMap[y].comp.push(f.result!.file_metrics.competence_score);
    }

    // 2. Yearly means + timeline
    const sortedYears = Object.keys(yearMap).map(Number).sort((a, b) => a - b);
    const yearlySym: number[] = [];
    const yearlyComp: number[] = [];
    const timeline: YearMetric[] = [];

    for (const y of sortedYears) {
        const vals = yearMap[y];
        const symMean = vals.sym.reduce((a, b) => a + b, 0) / vals.sym.length;
        const compMean = vals.comp.reduce((a, b) => a + b, 0) / vals.comp.length;
        yearlySym.push(symMean);
        yearlyComp.push(compMean);
        timeline.push({
            year: y,
            symptom_score: Math.round(symMean * 100) / 100,
            competence_score: Math.round(compMean * 100) / 100,
            integrated_index: Math.round((symMean - compMean) * 100) / 100,
        });
    }

    // 3. Overall means
    const nYears = sortedYears.length;
    const avgSym = nYears > 0
        ? Math.round((yearlySym.reduce((a, b) => a + b, 0) / nYears) * 100) / 100
        : 0;
    const avgComp = nYears > 0
        ? Math.round((yearlyComp.reduce((a, b) => a + b, 0) / nYears) * 100) / 100
        : 0;
    const integratedIndex = Math.round((avgSym - avgComp) * 100) / 100;

    // 4. Dominant subtype classification
    const isSymAuffaellig = avgSym > 2.94;
    const isCompAuffaellig = avgComp < 1.93;
    const isCombAuffaellig = integratedIndex > 0.59;

    let dominantSubtype: string;
    if (isCombAuffaellig) {
        dominantSubtype = 'Verdacht: ADHS-Risiko';
    } else if (isSymAuffaellig || isCompAuffaellig) {
        dominantSubtype = 'Auffällig in Teilbereichen';
    } else {
        dominantSubtype = 'Unauffällig / Ressourcenorientiert';
    }

    return {
        integrated_index: integratedIndex,
        dominant_subtype: dominantSubtype,
        timeline,
        avg_symptom_score: avgSym,
        avg_competence_score: avgComp,
    };
}
