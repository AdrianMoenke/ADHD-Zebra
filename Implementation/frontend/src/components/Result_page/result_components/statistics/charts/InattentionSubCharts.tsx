import { useMemo } from 'react';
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
import {
    INATTENTION_SUBS,
    SYMPTOM_SUB_MAP,
    COMPETENCE_SUB_MAP,
    LABEL_TO_CODE
} from '../chartUtils';
import CustomTooltip from '../CustomTooltip';
import { computeGradesToShow } from '../../../../../utils/chartGrades';
import { CATEGORY_COLORS } from '../../../../../utils/annotationColors';

// ── Types ──────────────────────────────────────────

interface InattentionSubChartsProps {
    files: AnalysisFile[];
}

interface SubDataPoint {
    grade: number;
    name: string;
    symptom: number | null;
    competence: number | null;
}

// ── Data Aggregation per Sub-Criterion ─────────────

function aggregateSubCriterion(files: AnalysisFile[], sub: string): SubDataPoint[] {
    // Per year: max-pool for symptom and competence
    const yearData: Record<number, { symMax: number; compMax: number; hasFile: boolean }> = {};

    files.forEach(file => {
        if (file.status !== 'done' || !file.result) return;
        const year = file.result.file_metrics.year || file.year;
        if (!year || year < 1 || year > 4) return;

        if (!yearData[year]) {
            yearData[year] = { symMax: 0, compMax: 0, hasFile: true };
        }

        const currentYear = yearData[year];

        file.result.content.annotations.forEach(ann => {
            const rawLabel = ann.subcategory?.split('|')[0]?.split('(')[0]?.trim();
            if (!rawLabel) return;

            const annSub = LABEL_TO_CODE[rawLabel] || rawLabel;
            if (annSub !== sub) return;

            currentYear.hasFile = true;

            if (ann.type === 'symptom') {
                const points = ann.severity === 2 ? 2 : ann.severity === 1 ? 1 : 0;
                if (points > currentYear.symMax) {
                    currentYear.symMax = points;
                }
            } else if (ann.type === 'competence') {
                currentYear.compMax = 1;
            }
        });
    });

    return computeGradesToShow(files).map(grade => {
        const d = yearData[grade];
        return {
            grade,
            name: `Klasse ${grade}`,
            symptom: d?.hasFile ? d.symMax : null,
            competence: d?.hasFile ? d.compMax : null,
        };
    });
}

// ── Single Sub Chart ───────────────────────────────

function SubChart({ data, subKey, scaleType }: {
    data: SubDataPoint[];
    subKey: string;
    scaleType: 'symptom' | 'competence';
}) {
    const isSymptom = scaleType === 'symptom';
    const yMax = isSymptom ? 2 : 1;
    const ticks = isSymptom ? [0, 1, 2] : [0, 0.5, 1];
    const label = isSymptom
        ? (SYMPTOM_SUB_MAP[subKey] || subKey)
        : (COMPETENCE_SUB_MAP[subKey] || subKey);

    const isAllZero = useMemo(() => {
        return data.every(d => (isSymptom ? d.symptom === 0 : d.competence === 0) || d.symptom === null || d.competence === null);
    }, [data, isSymptom]);

    // Gradient IDs
    const gradId = `grad-${subKey}-${scaleType}`;

    return (
        <div className={`sub-chart-card ${isAllZero ? 'is-deemphasized' : ''}`}>
            <div className="sub-chart-header">
                <span className="sub-chart-key">{subKey}</span>
                <span className="sub-chart-label" title={label}>{label}</span>
            </div>
            <div style={{ height: 140, width: '100%' }}>
                <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data} margin={{ top: 5, right: 10, left: -25, bottom: 5 }}>
                        <defs>
                            {isSymptom ? (
                                <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                                    <stop offset="0%" stopColor={CATEGORY_COLORS.klinisch} /> {/* Klinisch at 2 */}
                                    <stop offset="50%" stopColor={CATEGORY_COLORS.subklinisch} /> {/* Subklinisch at 1 */}
                                    <stop offset="100%" stopColor="#cbd5e1" /> {/* Grey at 0 */}
                                </linearGradient>
                            ) : (
                                <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                                    <stop offset="0%" stopColor={CATEGORY_COLORS.competence} /> {/* Kompetenz at 1 */}
                                    <stop offset="100%" stopColor="#cbd5e1" /> {/* Grey at 0 */}
                                </linearGradient>
                            )}
                        </defs>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                        <XAxis
                            dataKey="grade"
                            axisLine={false}
                            tickLine={false}
                            tick={{ fill: '#94a3b8', fontSize: 10 }}
                            dy={5}
                        />
                        <YAxis
                            domain={[0, yMax]}
                            axisLine={false}
                            tickLine={false}
                            tick={{ fill: '#cbd5e1', fontSize: 10 }}
                            ticks={ticks}
                        />
                        <Tooltip content={<CustomTooltip />} />
                        <Line
                            type="monotone"
                            dataKey={scaleType}
                            name={isSymptom ? 'Symptom' : 'Kompetenz'}
                            stroke={`url(#${gradId})`}
                            strokeWidth={isAllZero ? 1.5 : 2.5}
                            dot={(props: { cx: number; cy: number; payload: SubDataPoint }) => {
                                const { cx, cy, payload } = props;
                                const val = isSymptom ? payload.symptom : payload.competence;
                                if (val === null) return <path d="" />; // No dot for missing data

                                let dotColor = '#cbd5e1'; // Default grey for 0
                                if (isSymptom) {
                                    if (val >= 1.5) dotColor = CATEGORY_COLORS.klinisch;
                                    else if (val >= 0.5) dotColor = CATEGORY_COLORS.subklinisch;
                                } else {
                                    if (val >= 0.5) dotColor = CATEGORY_COLORS.competence;
                                }

                                return (
                                    <circle
                                        cx={cx} cy={cy} r={isAllZero ? 2 : 3}
                                        fill={dotColor} stroke="#fff" strokeWidth={1}
                                    />
                                );
                            }}
                            activeDot={{ r: 6 }}
                            connectNulls={true}
                        />
                    </LineChart>
                </ResponsiveContainer>
            </div>
        </div>
    );
}

// ── Main Component ─────────────────────────────────

export default function InattentionSubCharts({ files }: InattentionSubChartsProps) {
    const subData = useMemo(() => {
        return INATTENTION_SUBS.map(sub => ({
            sub,
            data: aggregateSubCriterion(files, sub),
        }));
    }, [files]);

    return (
        <div className="inattention-sub-section">
            <div className="sub-section-header">
                <h4 className="sub-section-title">Sub-Criteria of Inattention (A1a – A1i)</h4>
                <p className="sub-section-subtitle">Individuelle Subkriterien der Unaufmerksamkeit</p>
            </div>

            {/* Symptoms scale grid */}
            <div className="sub-scale-group">
                <p className="sub-scale-label">Symptoms scale</p>
                <div className="sub-charts-grid">
                    {subData.map((item) => (
                        <SubChart
                            key={`sym-${item.sub}`}
                            data={item.data}
                            subKey={item.sub}
                            scaleType="symptom"
                        />
                    ))}
                </div>
            </div>

            {/* Competencies scale grid */}
            <div className="sub-scale-group">
                <p className="sub-scale-label">Competencies scale</p>
                <div className="sub-charts-grid">
                    {subData.map((item) => (
                        <SubChart
                            key={`comp-${item.sub}`}
                            data={item.data}
                            subKey={item.sub}
                            scaleType="competence"
                        />
                    ))}
                </div>
            </div>
        </div>
    );
}
