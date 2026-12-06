import { useMemo, useState } from 'react';
import { AnalysisFile } from '../../../types';
import { SYMPTOM_SUB_MAP, COMPETENCE_SUB_MAP, LABEL_TO_CODE } from './statistics/chartUtils';
import { CATEGORY_COLORS } from '../../../utils/annotationColors';
import { Brain, Star } from 'lucide-react';
import {
    Radar,
    RadarChart,
    PolarGrid,
    PolarAngleAxis,
    PolarRadiusAxis,
    ResponsiveContainer,
    Tooltip
} from 'recharts';
import './TopInsights.css';

interface TopInsightsProps {
    files: AnalysisFile[];
    selectedYear?: number | null;
}

export default function TopInsights({ files, selectedYear }: TopInsightsProps) {
    const [activeView, setActiveView] = useState<'symptoms' | 'competencies'>('symptoms');

    const insights = useMemo(() => {
        const doneFiles = files.filter(f => f.status === 'done' && f.result);
        const totalDone = doneFiles.length;

        const aggregate = (type: 'symptom' | 'competence', map: Record<string, string>) => {
            if (totalDone === 0) return [];

            // Count how many files have at least one of each subcategory
            const docCounts: Record<string, number> = {};

            doneFiles.forEach(file => {
                const fileAnnotations = file.result!.content.annotations;
                const uniqueSubsInFile = new Set<string>();

                fileAnnotations.forEach(ann => {
                    if (ann.type === type) {
                        const rawLabel = ann.subcategory?.split('|')[0]?.split('(')[0]?.trim();
                        if (!rawLabel) return;
                        const code = LABEL_TO_CODE[rawLabel] || rawLabel;
                        if (map[code]) {
                            uniqueSubsInFile.add(code);
                        }
                    }
                });

                uniqueSubsInFile.forEach(code => {
                    docCounts[code] = (docCounts[code] || 0) + 1;
                });
            });

            return Object.entries(map).map(([code, label]) => {
                const count = docCounts[code] || 0;
                const percentage = Math.round((count / totalDone) * 100);
                return {
                    code,
                    name: label,
                    fullLabel: `${label} (${percentage}%)`,
                    count: count,
                    value: percentage // For radar chart
                };
            });
        };

        return {
            subtypes: aggregate('symptom', SYMPTOM_SUB_MAP),
            competencies: aggregate('competence', COMPETENCE_SUB_MAP)
        };
    }, [files]);

    if (files.every(f => f.status !== 'done')) {
        return null;
    }

    interface RadarPayload {
        name: string;
        value: number;
        count: number;
    }

    const CustomRadarTooltip = ({ active, payload }: { active?: boolean; payload?: { payload: RadarPayload }[] }) => {
        if (active && payload && payload.length) {
            const data = payload[0].payload;
            return (
                <div className="radar-tooltip">
                    <p className="radar-tooltip-label">{data.name}</p>
                    <p className="radar-tooltip-value">{data.value}% der Dokumente</p>
                    <p className="radar-tooltip-sub">({data.count} Nennungen in verschiedenen Berichten)</p>
                </div>
            );
        }
        return null;
    };

    const isSymptoms = activeView === 'symptoms';
    const chartData = isSymptoms ? insights.subtypes : insights.competencies;
    const chartColor = isSymptoms ? CATEGORY_COLORS.symptom : CATEGORY_COLORS.competence;
    const Icon = isSymptoms ? Brain : Star;
    const yearSuffix = selectedYear ? ` (Klasse ${selectedYear})` : '';
    const title = (isSymptoms ? 'Häufigkeit der Symptom-Subkategorien' : 'Häufigkeit der Kompetenz-Subkategorien') + yearSuffix;

    return (
        <div className="insights-card">
            <div className="insights-header">
                <div className="header-left">
                    <div className={`insights-icon-box ${isSymptoms ? 'bg-symptom-soft' : 'bg-competence-soft'}`}>
                        <Icon size={20} />
                    </div>
                    <h3 className="insights-title">{title}</h3>
                </div>

                <div className="view-toggle-container">
                    <button
                        className={`toggle-btn ${activeView === 'symptoms' ? 'active symptoms' : ''}`}
                        onClick={() => setActiveView('symptoms')}
                    >
                        Symptome
                    </button>
                    <button
                        className={`toggle-btn ${activeView === 'competencies' ? 'active competencies' : ''}`}
                        onClick={() => setActiveView('competencies')}
                    >
                        Kompetenzen
                    </button>
                </div>
            </div>

            <div className="radar-chart-wrapper large-wrapper">
                <ResponsiveContainer width="100%" height="100%">
                    <RadarChart cx="50%" cy="50%" outerRadius="80%" data={chartData}>
                        <PolarGrid stroke="#e2e8f0" />
                        <PolarAngleAxis
                            dataKey="fullLabel"
                            tick={{ fill: '#64748b', fontSize: 11 }}
                        />
                        <PolarRadiusAxis
                            angle={90}
                            domain={[0, 100]}
                            tick={false}
                            axisLine={false}
                        />
                        <Radar
                            name={isSymptoms ? "Symptome" : "Kompetenzen"}
                            dataKey="value"
                            stroke={chartColor}
                            fill={chartColor}
                            fillOpacity={0.4}
                        />
                        <Tooltip content={<CustomRadarTooltip />} />
                    </RadarChart>
                </ResponsiveContainer>
            </div>
        </div>
    );
}
