import { useState, useMemo, useRef } from 'react';
import { AnalysisFile, AnalysisMetrics } from '../../../../../types';
import { Maximize2 } from 'lucide-react';
import './CapsuleChart.css';

import { CUTOFF_INTEGRATED as CUTOFF } from '../../../../../utils/explanations';

type ChartMode = 'years' | 'zeugnisse';

interface CapsuleChartProps {
    files: AnalysisFile[];
    metrics: AnalysisMetrics | null;
    mode?: ChartMode;
    compact?: boolean;
    onToggle?: (mode: ChartMode) => void;
    onClick?: () => void;
    selectedYear?: number | null;
    onBarSelect?: (year: number | null) => void;
}

interface BarData {
    label: string;
    value: number;
    isAboveCutoff: boolean;
    year: number | null;
}

export default function CapsuleChart({
    files,
    metrics,
    mode: controlledMode,
    compact = false,
    onToggle,
    onClick,
    selectedYear,
    onBarSelect,
}: CapsuleChartProps) {
    const [internalMode, setInternalMode] = useState<ChartMode>('years');
    const mode = controlledMode ?? internalMode;

    const [hoveredIndex, setHoveredIndex] = useState<number | null>(null);
    const barRefs = useRef<(HTMLDivElement | null)[]>([]);

    const handleToggle = (newMode: ChartMode) => {
        if (onToggle) {
            onToggle(newMode);
        } else {
            setInternalMode(newMode);
        }
    };

    // Sorted finished files
    const sortedFiles = useMemo(() => {
        return files
            .filter((f) => f.status === 'done' && f.result)
            .sort((a, b) => {
                const yearA = a.year || 0;
                const yearB = b.year || 0;
                if (yearA !== yearB) return yearA - yearB;
                if (a.isHalfYear === b.isHalfYear) return 0;
                return a.isHalfYear ? -1 : 1;
            });
    }, [files]);

    // Build bar data from mode
    const bars: BarData[] = useMemo(() => {
        if (mode === 'years') {
            // Use timeline from aggregated metrics (pre-computed by backend)
            if (!metrics?.timeline?.length) return [];
            return metrics.timeline.map((ym) => ({
                label: `Klasse ${ym.year}`,
                value: ym.integrated_index,
                isAboveCutoff: ym.integrated_index > CUTOFF,
                year: ym.year,
            }));
        } else {
            // Per zeugnis — use each file's file_metrics
            return sortedFiles.map((file) => {
                const idx = file.result!.file_metrics.integrated_index;
                const yearLabel = file.year ? `Kl. ${file.year}` : file.filename;
                const suffix = file.isHalfYear ? ' HJ' : '';
                return {
                    label: `${yearLabel}${suffix}`,
                    value: idx,
                    isAboveCutoff: idx > CUTOFF,
                    year: file.year ?? null,
                };
            });
        }
    }, [mode, metrics, sortedFiles]);

    // Dynamic Y-axis scaling
    const maxVal = useMemo(() => {
        if (bars.length === 0) return 2;
        const dataMax = Math.max(...bars.map((b) => Math.abs(b.value)));
        return Math.max(Math.ceil(dataMax * 1.3 * 2) / 2, 1.5); // round to 0.5 steps, min 1.5
    }, [bars]);

    const yTicks = useMemo(() => {
        const ticks: number[] = [];
        const step = maxVal <= 2 ? 0.5 : maxVal <= 5 ? 1 : 2;
        for (let i = 0; i <= maxVal; i += step) {
            ticks.push(parseFloat(i.toFixed(1)));
        }
        return ticks;
    }, [maxVal]);

    // Height percentage for a value
    const valueToPercent = (val: number) => {
        return Math.min(Math.max((Math.abs(val) / maxVal) * 100, 0), 100);
    };

    const cutoffPercent = (CUTOFF / maxVal) * 100;

    if (bars.length === 0) {
        return (
            <div className={`capsule-chart-container${compact ? ' compact' : ''}`}>
                <div className="capsule-chart-header">
                    <div>
                        <h3 className="capsule-chart-title">Integrated Index</h3>
                        <p className="capsule-chart-subtitle">Verlaufsansicht</p>
                    </div>
                </div>
                <div className="capsule-no-data">Keine Daten verfügbar</div>
            </div>
        );
    }



    return (
        <div
            className={`capsule-chart-container${compact ? ' compact' : ''}`}
            onClick={compact && onClick ? onClick : undefined}
        >
            {/* Header with toggle */}
            <div className="capsule-chart-header">
                <div>
                    <h3 className="capsule-chart-title">Integrated Index</h3>
                    <p className="capsule-chart-subtitle">
                        Cut-off: &gt; {CUTOFF.toFixed(2)} → auffällig
                    </p>
                </div>
                {!compact && (
                    <div className="capsule-toggle">
                        <button
                            className={`capsule-toggle-btn ${mode === 'years' ? 'active' : ''}`}
                            onClick={(e) => { e.stopPropagation(); handleToggle('years'); }}
                        >
                            4 Jahre
                        </button>
                        <button
                            className={`capsule-toggle-btn ${mode === 'zeugnisse' ? 'active' : ''}`}
                            onClick={(e) => { e.stopPropagation(); handleToggle('zeugnisse'); }}
                        >
                            Alle Zeugnisse
                        </button>
                    </div>
                )}
            </div>

            {/* Chart area */}
            <div className="capsule-chart-area">
                {/* Y-Axis */}
                <div className="capsule-y-axis" style={{ bottom: 28 }}>
                    {yTicks.map((tick) => (
                        <span
                            key={tick}
                            className="capsule-y-tick"
                            style={{ position: 'absolute', bottom: `${(tick / maxVal) * 100}%`, transform: 'translateY(50%)' }}
                        >
                            {tick.toFixed(1)}
                        </span>
                    ))}
                </div>

                {/* Grid lines + Cut-off line */}
                <div className="capsule-grid-lines">
                    {yTicks.map((tick) => (
                        <div
                            key={tick}
                            className="capsule-grid-line"
                            style={{ bottom: `${(tick / maxVal) * 100}%` }}
                        />
                    ))}

                    {/* Cut-off line (inside grid-lines container for correct positioning) */}
                    <div
                        className="capsule-cutoff-line group/cutoff"
                        style={{ bottom: `${cutoffPercent}%` }}
                    >
                        <span className="capsule-cutoff-label">Cut-off {CUTOFF}</span>
                        {/* Hover tooltip */}
                        <span className="pointer-events-none absolute left-1/2 -translate-x-1/2 bottom-full mb-2 w-72 rounded-lg bg-slate-800 px-3 py-2 text-xs text-white leading-relaxed shadow-xl opacity-0 group-hover/cutoff:opacity-100 transition-opacity whitespace-normal text-center"
                            style={{ zIndex: 9999 }}>
                            Der Cut-off score basiert auf sächsischen Grundschulzeugnissen und ist daher nicht unbedingt auf andere Bundesländer anwendbar.
                        </span>
                    </div>
                </div>

                {/* Bars */}
                <div className="capsule-bars">
                    {bars.map((bar, i) => {
                        const fillPercent = valueToPercent(bar.value);
                        const colorClass = bar.isAboveCutoff ? 'red' : 'green';

                        return (
                            <div key={i} className="capsule-bar-wrapper">
                                {/* Tooltip */}
                                {hoveredIndex === i && (
                                    <div
                                        className="capsule-tooltip visible"
                                        style={{ bottom: `${fillPercent + 12}%` }}
                                    >
                                        <div className="capsule-tooltip-title">{bar.label}</div>
                                        <div className="capsule-tooltip-value">
                                            {bar.value.toFixed(2)}
                                        </div>
                                        <div className="capsule-tooltip-status">
                                            {bar.isAboveCutoff ? '⚠ Auffällig' : '✓ Unauffällig'}
                                        </div>
                                        <div className="capsule-tooltip-arrow" />
                                    </div>
                                )}

                                {/* Track (background capsule) */}
                                <div
                                    ref={(el) => { barRefs.current[i] = el; }}
                                    className={[
                                        'capsule-bar-track',
                                        selectedYear != null && bar.year === selectedYear ? 'selected' : '',
                                        selectedYear != null && bar.year !== selectedYear ? 'dimmed' : '',
                                    ].filter(Boolean).join(' ')}
                                    onMouseEnter={() => setHoveredIndex(i)}
                                    onMouseLeave={() => setHoveredIndex(null)}
                                    onClick={(e) => {
                                        e.stopPropagation();
                                        if (!compact && onBarSelect && bar.year != null) {
                                            onBarSelect(selectedYear === bar.year ? null : bar.year);
                                        }
                                    }}
                                >
                                    {/* Colored fill */}
                                    <div
                                        className={`capsule-bar-fill ${colorClass}`}
                                        style={{ height: `${fillPercent}%` }}
                                    />
                                    {/* Hatched overlay */}
                                    <div
                                        className="capsule-bar-hatch"
                                        style={{ height: `${fillPercent}%` }}
                                    />
                                    {/* Dot on top */}
                                    <div
                                        className={`capsule-bar-dot ${colorClass}`}
                                        style={{ top: `${100 - fillPercent - 3}%` }}
                                    />
                                </div>

                                {/* X-axis label */}
                                <span className="capsule-bar-label">{bar.label}</span>
                            </div>
                        );
                    })}
                </div>
            </div>

            {/* Click hint for compact mode */}
            {compact && (
                <div className="capsule-click-hint">
                    <Maximize2 size={12} />
                    <span>Vergrößern</span>
                </div>
            )}
        </div>
    );
}
