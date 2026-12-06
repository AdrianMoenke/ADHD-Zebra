import React, { useMemo } from 'react';
import { Info } from 'lucide-react';
import {
    Line,
    Bar,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    Legend,
    ResponsiveContainer,
    TooltipProps,
    ComposedChart
} from 'recharts';
import { AnalysisFile } from '../../../../../types';
import { computeGradesToShow } from '../../../../../utils/chartGrades';
import { CATEGORY_COLORS } from '../../../../../utils/annotationColors';

// --- Types & Constants ---

interface DevelopmentChartSectionProps {
    files?: AnalysisFile[];
}

interface ChartDataPoint {
    grade: number;
    name: string;
    studentSym: number | null;
    tdSym: number;
    studentComp: number | null;
    tdComp: number;
}

// Reference values from Waltereit et al. (2024)
const TD_REFERENCE = {
    symptoms: { 1: 1.25, 2: 1.2, 3: 1.4, 4: 1.1 } as Record<number, number>,
    competencies: { 1: 4.375, 2: 3.125, 3: 3.4375, 4: 3 } as Record<number, number>,
};

const DevelopmentChartSection: React.FC<DevelopmentChartSectionProps> = ({ files = [] }) => {
    // --- Data Aggregation Logic ---
    const chartData = useMemo(() => {
        // 1. Group by Year
        const yearGroups: Record<number, { symSum: number; compSum: number; count: number }> = {};

        files.forEach(file => {
            // Only process done files with results
            if (file.status !== 'done' || !file.result) return;

            // Use meta year or specific metric year
            const year = file.result.file_metrics.year || file.year;
            if (!year || year < 1 || year > 4) return;

            if (!yearGroups[year]) {
                yearGroups[year] = { symSum: 0, compSum: 0, count: 0 };
            }

            yearGroups[year].symSum += file.result.file_metrics.symptom_score;
            yearGroups[year].compSum += file.result.file_metrics.competence_score;
            yearGroups[year].count += 1;
        });

        // 2. Format for Recharts
        const gradesToShow = computeGradesToShow(files);
        const developmentData: ChartDataPoint[] = gradesToShow.map(grade => {
            const group = yearGroups[grade];

            const avgSym = group ? parseFloat((group.symSum / group.count).toFixed(2)) : null;
            const avgComp = group ? parseFloat((group.compSum / group.count).toFixed(2)) : null;

            return {
                grade,
                name: `Klasse ${grade}`,
                studentSym: avgSym,
                tdSym: TD_REFERENCE.symptoms[grade],
                studentComp: avgComp,
                tdComp: TD_REFERENCE.competencies[grade],
            };
        });

        return developmentData;
    }, [files]);

    // --- Shared Chart Components (Axis, Tooltip, etc.) ---

    const CustomTooltip = ({ active, payload, label }: TooltipProps<number, string>) => {
        if (active && payload && payload.length) {
            return (
                <div className="bg-white p-3 border border-gray-200 shadow-lg rounded-lg text-sm">
                    <p className="font-bold text-slate-700 mb-2">{label}</p>
                    {payload.map((entry, index: number) => (
                        <div key={index} className="flex items-center gap-2 mb-1">
                            <span className="w-2 h-2 rounded-full" style={{ backgroundColor: entry.stroke || entry.color }} />
                            <span className="text-gray-600">{entry.name}:</span>
                            <span className="font-mono font-medium">{entry.value}</span>
                        </div>
                    ))}
                </div>
            );
        }
        return null;
    };

    return (
        <div id="development-chart-section" className="main-criteria-section">
            <div className="criteria-section-content expanded">
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 my-4">

                    {/* --- CHART 1: SYMPTOMS --- */}
                    <div className="bg-white p-4 rounded-xl shadow-md border border-gray-100 relative group/chart1">
                        <div className="flex justify-between items-start mb-1">
                            <h3 className="text-slate-700 font-bold flex items-center gap-2 text-sm">
                                <i className="fa-solid fa-chart-line text-orange-500"></i> Symptom-Verlauf
                            </h3>
                            <div className="relative group/yinfo">
                                <Info size={16} className="text-slate-600 hover:text-slate-800 cursor-help transition-colors" />
                                <div className="absolute right-0 bottom-full mb-2 w-64 p-3 bg-slate-800 text-white text-xs font-sans normal-case leading-relaxed rounded shadow-lg opacity-0 group-hover/yinfo:opacity-100 transition-opacity pointer-events-none z-20">
                                    <strong>Y-Achse (Skalierung):</strong> Höhere Werte bedeuten mehr Ausprägungen im jeweiligen Bereich (mehr Symptome).
                                    <div className="absolute right-1 bottom-[-4px] w-2 h-2 bg-slate-800 rotate-45"></div>
                                </div>
                            </div>
                        </div>
                        <div className="flex items-center gap-2 mb-6">
                            <p className="text-[10px] text-slate-600 uppercase tracking-wider font-semibold">
                                TD vs. Schüler (Mittelwerte)
                            </p>
                        </div>

                        <div className="h-[min(200px,30vh)] w-full">
                            <ResponsiveContainer width="100%" height="100%">
                                <ComposedChart data={chartData} margin={{ top: 5, right: 20, left: -20, bottom: 5 }}>
                                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#cbd5e1" />
                                    <XAxis
                                        dataKey="name"
                                        axisLine={false}
                                        tickLine={false}
                                        tick={{ fill: '#64748b', fontSize: 11 }}
                                        dy={10}
                                    />
                                    <YAxis
                                        domain={[0, 10]}
                                        axisLine={false}
                                        tickLine={false}
                                        tick={{ fill: '#64748b', fontSize: 11 }}
                                        ticks={[0, 2, 4, 6, 8, 10]}
                                    />
                                    <Tooltip content={<CustomTooltip />} />
                                    <Legend wrapperStyle={{ paddingTop: '15px', fontSize: '11px' }} />

                                    {/* TD Reference Line (Dashed) */}
                                    <Line
                                        type="monotone"
                                        dataKey="tdSym"
                                        name="Referenz (TD)"
                                        stroke="#2dd4bf"
                                        strokeWidth={2}
                                        strokeDasharray="5 5"
                                        dot={{ r: 3, fill: '#2dd4bf' }}
                                        activeDot={false}
                                    />

                                    {/* Student Data (Bar Chart) */}
                                    <Bar
                                        dataKey="studentSym"
                                        name="Schüler"
                                        fill={CATEGORY_COLORS.symptom}
                                        barSize={20}
                                        radius={[4, 4, 0, 0]}
                                    />
                                </ComposedChart>
                            </ResponsiveContainer>
                        </div>
                    </div>

                    {/* --- CHART 2: COMPETENCIES --- */}
                    <div className="bg-white p-4 rounded-xl shadow-md border border-gray-100 relative group/chart2">
                        <div className="flex justify-between items-start mb-1">
                            <h3 className="text-slate-700 font-bold flex items-center gap-2 text-sm">
                                <i className="fa-solid fa-graduation-cap text-blue-500"></i> Kompetenz-Verlauf
                            </h3>
                            <div className="relative group/yinfo2">
                                <Info size={16} className="text-slate-600 hover:text-slate-800 cursor-help transition-colors" />
                                <div className="absolute right-0 bottom-full mb-2 w-64 p-3 bg-slate-800 text-white text-xs font-sans normal-case leading-relaxed rounded shadow-lg opacity-0 group-hover/yinfo2:opacity-100 transition-opacity pointer-events-none z-20">
                                    <strong>Y-Achse (Skalierung):</strong> Höhere Werte bedeuten mehr Ausprägungen im jeweiligen Bereich (mehr Kompetenzen).
                                    <div className="absolute right-1 bottom-[-4px] w-2 h-2 bg-slate-800 rotate-45"></div>
                                </div>
                            </div>
                        </div>
                        <div className="flex items-center gap-2 mb-6">
                            <p className="text-[10px] text-slate-600 uppercase tracking-wider font-semibold">
                                TD vs. Schüler (Mittelwerte)
                            </p>
                        </div>

                        <div className="h-[min(200px,30vh)] w-full">
                            <ResponsiveContainer width="100%" height="100%">
                                <ComposedChart data={chartData} margin={{ top: 5, right: 20, left: -20, bottom: 5 }}>
                                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#cbd5e1" />
                                    <XAxis
                                        dataKey="name"
                                        axisLine={false}
                                        tickLine={false}
                                        tick={{ fill: '#64748b', fontSize: 11 }}
                                        dy={10}
                                    />
                                    <YAxis
                                        domain={[0, 10]}
                                        axisLine={false}
                                        tickLine={false}
                                        tick={{ fill: '#64748b', fontSize: 11 }}
                                        ticks={[0, 2, 4, 6, 8, 10]}
                                    />
                                    <Tooltip content={<CustomTooltip />} />
                                    <Legend wrapperStyle={{ paddingTop: '15px', fontSize: '11px' }} />

                                    {/* TD Reference Line (Dashed) */}
                                    <Line
                                        type="monotone"
                                        dataKey="tdComp"
                                        name="Referenz (TD)"
                                        stroke="#2dd4bf"
                                        strokeWidth={2}
                                        strokeDasharray="5 5"
                                        dot={{ r: 3, fill: '#2dd4bf' }}
                                        activeDot={false}
                                    />

                                    {/* Student Data (Bar Chart) */}
                                    <Bar
                                        dataKey="studentComp"
                                        name="Schüler"
                                        fill={CATEGORY_COLORS.competence}
                                        barSize={20}
                                        radius={[4, 4, 0, 0]}
                                    />
                                </ComposedChart>
                            </ResponsiveContainer>
                        </div>
                    </div>

                </div>
            </div>
        </div>
    );
};

export default DevelopmentChartSection;
