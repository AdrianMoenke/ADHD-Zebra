import { useState, useMemo } from 'react';
import { ChevronDown } from 'lucide-react';
import {
    LineChart,
    Line,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    ResponsiveContainer,
} from 'recharts';
import { AnalysisFile } from '../../../../../types';
import { computeGradesToShow } from '../../../../../utils/chartGrades';
import { CATEGORY_COLORS } from '../../../../../utils/annotationColors';
import InattentionSubCharts from './InattentionSubCharts';
import {
    INATTENTION_SUBS,
    LABEL_TO_CODE,
} from '../chartUtils';
import CustomTooltip from '../CustomTooltip';

// ── Types ──────────────────────────────────────────────────

interface MainCriteriaChartsProps {
    files: AnalysisFile[];
}

interface CriterionDataPoint {
    grade: number;
    name: string;
    symptom: number | null;
    competence: number | null;
}

interface CriterionConfig {
    key: string;
    label: string;
    sublabel: string;
    subsForSymptom: string[];
    subsForCompetence: string[];
    expandable: boolean;
}

const CRITERIA: CriterionConfig[] = [
    {
        key: 'A',
        label: 'A — Inattention (Unaufmerksamkeit)',
        sublabel: 'Um Subkategorien zu sehen, einfach anklicken',
        subsForSymptom: INATTENTION_SUBS,
        subsForCompetence: INATTENTION_SUBS,
        expandable: true,
    },
    {
        key: 'B',
        label: 'B — Hyperactivity (Hyperaktivität)',
        sublabel: '',
        subsForSymptom: ['Hyperactivity'],
        subsForCompetence: ['Hyperactivity'],
        expandable: false,
    },
    {
        key: 'C',
        label: 'C — Impulsivity (Impulsivität)',
        sublabel: '',
        subsForSymptom: ['Impulsivity'],
        subsForCompetence: ['Impulsivity'],
        expandable: false,
    },
];

// ── Data Aggregation ───────────────────────────────────────

function aggregateCriterion(
    files: AnalysisFile[],
    symptomSubs: string[],
    competenceSubs: string[]
): CriterionDataPoint[] {
    // Group by year: per year → per subcategory → max severity (max-pool)
    const yearGroups: Record<number, { symBuckets: Record<string, number>; compBuckets: Record<string, number> }> = {};

    files.forEach(file => {
        if (file.status !== 'done' || !file.result) return;
        const year = file.result.file_metrics.year || file.year;
        if (!year || year < 1 || year > 4) return;

        if (!yearGroups[year]) {
            yearGroups[year] = {
                symBuckets: Object.fromEntries(symptomSubs.map(s => [s, 0])),
                compBuckets: Object.fromEntries(competenceSubs.map(s => [s, 0])),
            };
        }

        const g = yearGroups[year];

        file.result.content.annotations.forEach(ann => {
            // Backend liefert z.B. "Flüchtigkeitsfehler (0.95)" order "Unaufmerksamkeit"
            // Wir extrahieren den Label-Teil vor "(" oder "|"
            const rawLabel = ann.subcategory?.split('|')[0]?.split('(')[0]?.trim();
            if (!rawLabel) return;

            // Map German Label -> Code (A1a)
            // Falls das Backend doch schon den Code liefert (Fallback), nutzen wir rawLabel direkt
            const code = LABEL_TO_CODE[rawLabel] || rawLabel;

            if (ann.type === 'symptom' && symptomSubs.includes(code)) {
                const points = ann.severity === 2 ? 2 : ann.severity === 1 ? 1 : 0;
                if (points > (g.symBuckets[code] || 0)) {
                    g.symBuckets[code] = points;
                }
            } else if (ann.type === 'competence' && competenceSubs.includes(code)) {
                g.compBuckets[code] = 1; // Binary: 0 or 1
            }
        });
    });

    // Format for chart
    const gradesToShow = computeGradesToShow(files);
    return gradesToShow.map(grade => {
        const g = yearGroups[grade];
        if (!g) {
            return { grade, name: `Klasse ${grade}`, symptom: null, competence: null };
        }

        const symValues = Object.values(g.symBuckets);
        const compValues = Object.values(g.compBuckets);

        // Filter out annotations that didn't match any buckets (shouldn't happen if logic is correct)
        // But buckets are initialized with 0. 
        // Logic: if buckets are empty or all 0? No, 0 is a valid score (not mentioned)
        // Actually, for the MEAN calculation, we want the mean of the MAX-POOLED items.
        // We have initialized all buckets to 0. So if a feature is NOT mentioned, it contributes 0.
        // This is consistent with: "0 = feature not mentioned".

        const symMean = symValues.length > 0 ? parseFloat((symValues.reduce((a, b) => a + b, 0) / symValues.length).toFixed(2)) : null;
        const compMean = compValues.length > 0 ? parseFloat((compValues.reduce((a, b) => a + b, 0) / compValues.length).toFixed(2)) : null;

        return { grade, name: `Klasse ${grade}`, symptom: symMean, competence: compMean };
    });
}

// ── Single Chart ───────────────────────────────────────────

// Farbe nach Skala wie im restlichen Tool: Symptome orange, Kompetenzen blau
const SCALES = {
    symptom: { title: 'Symptome', color: CATEGORY_COLORS.symptom },
    competence: { title: 'Kompetenzen', color: CATEGORY_COLORS.competence },
} as const;

function CriterionChart({ data, scale }: { data: CriterionDataPoint[]; scale: keyof typeof SCALES }) {
    const { title, color } = SCALES[scale];
    return (
        <div className="criteria-chart-card">
            <p className="criteria-chart-scale-label">{title}</p>
            <div style={{ height: 200, width: '100%' }}>
                <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data} margin={{ top: 5, right: 15, left: -20, bottom: 5 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                        <XAxis
                            dataKey="name"
                            axisLine={false}
                            tickLine={false}
                            tick={{ fill: '#64748b', fontSize: 11 }}
                            dy={8}
                        />
                        <YAxis
                            domain={[0, 2]}
                            axisLine={false}
                            tickLine={false}
                            tick={{ fill: '#94a3b8', fontSize: 11 }}
                            ticks={[0, 0.5, 1, 1.5, 2]}
                        />
                        <Tooltip content={<CustomTooltip />} />
                        <Line
                            type="monotone"
                            dataKey={scale}
                            name="Schüler"
                            stroke={color}
                            strokeWidth={2.5}
                            dot={{ r: 4, fill: color, strokeWidth: 2, stroke: '#fff' }}
                            activeDot={{ r: 6 }}
                            connectNulls={true}
                        />
                    </LineChart>
                </ResponsiveContainer>
            </div>
        </div>
    );
}

// ── Main Component ─────────────────────────────────────────

export default function MainCriteriaCharts({ files }: MainCriteriaChartsProps) {
    const [expandedInattention, setExpandedInattention] = useState(false);
    // Ein Kriterium auf einmal, damit die Ansicht ohne Scrollen auf den Bildschirm passt
    const [activeKey, setActiveKey] = useState(CRITERIA[0].key);

    // Precompute data for each criterion
    const criteriaData = useMemo(() => {
        return CRITERIA.map(c => ({
            ...c,
            data: aggregateCriterion(files, c.subsForSymptom, c.subsForCompetence),
        }));
    }, [files]);
    const criterion = criteriaData.find(c => c.key === activeKey) ?? criteriaData[0];

    return (
        <div id="categories-chart-section" className="main-criteria-section">
            <div className="criteria-section-content expanded">
                <p className="criteria-section-subtitle">
                    Mittelwert der Bewertungen je Schuljahr, basierend auf den Annotationen
                </p>

                <div className="mb-4 inline-flex rounded-full border border-slate-200 bg-white p-1 shadow-sm" role="tablist">
                    {criteriaData.map(c => (
                        <button
                            key={c.key}
                            role="tab"
                            aria-selected={c.key === criterion.key}
                            onClick={() => setActiveKey(c.key)}
                            className={`rounded-full px-4 py-1.5 text-sm font-semibold transition-colors ${c.key === criterion.key
                                ? 'bg-slate-800 text-white'
                                : 'text-slate-500 hover:text-slate-800'}`}
                        >
                            {c.label}
                        </button>
                    ))}
                </div>

                {/* Row Header */}
                <div
                    className={`criteria-row ${criterion.expandable ? 'criteria-row-clickable' : ''} ${criterion.expandable && expandedInattention ? 'criteria-row-expanded' : ''}`}
                    onClick={criterion.expandable ? () => setExpandedInattention(!expandedInattention) : undefined}
                >
                    <div className="criteria-row-header">
                        <span className="criteria-row-letter bg-slate-100 text-slate-700">
                            {criterion.key}
                        </span>
                        <div className="criteria-row-label-wrap">
                            <span className="criteria-row-label">{criterion.label}</span>
                            {criterion.sublabel && (
                                <span className="criteria-row-sublabel">{criterion.sublabel}</span>
                            )}
                        </div>
                        {criterion.expandable && (
                            <ChevronDown
                                size={18}
                                className={`criteria-row-chevron ${expandedInattention ? 'rotated' : ''}`}
                            />
                        )}
                    </div>

                    {/* Two charts side by side */}
                    <div className="criteria-charts-pair">
                        <CriterionChart data={criterion.data} scale="symptom" />
                        <CriterionChart data={criterion.data} scale="competence" />
                    </div>
                </div>

                {/* Expandable Sub-Charts for Inattention */}
                {criterion.expandable && (
                    <div className={`criteria-sub-expand ${expandedInattention ? 'expanded' : ''}`}>
                        <InattentionSubCharts files={files} />
                    </div>
                )}
            </div>
        </div>
    );
}
