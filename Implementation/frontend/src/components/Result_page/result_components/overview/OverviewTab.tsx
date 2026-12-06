import { useMemo } from 'react';
import { AnalysisFile, AnalysisMetrics } from '../../../../types';
import CapsuleChart from '../statistics/charts/CapsuleChart';
import { calcFileModelConfidence } from '../../../../utils/modelConfidence';

import {
    TrendingUp,
    TrendingDown,
    ShieldCheck,
    AlertTriangle,
    Brain,
} from 'lucide-react';
import InfoTooltip from '../../../InfoTooltip';
import { CONFIDENCE_HIGH, CONFIDENCE_MEDIUM, CUTOFF_COMPETENCE, CUTOFF_INTEGRATED, CUTOFF_SYMPTOM, SCORE_HELP } from '../../../../utils/explanations';

interface OverviewTabProps {
    files: AnalysisFile[];
    metrics: AnalysisMetrics | null;
    onNavigateToStatistics: () => void;
}

export default function OverviewTab({ files, metrics, onNavigateToStatistics }: OverviewTabProps) {
    // Aggregate all segments for confidence
    const confidenceValue = useMemo(() => {
        if (!files) return null;
        const segments = files
            .filter((f) => f.status === 'done' && f.result)
            .flatMap((f) =>
                f.result!.content.annotations
                    .filter((ann) => {
                        const l = ann.category ? ann.category.toUpperCase() : '';
                        return l !== 'O' && l !== 'NEUTRAL' && l !== 'NONE';
                    })
                    .map((ann) => ann.confidence)
            );
        if (segments.length === 0) return null;
        return segments.reduce((a, b) => a + b, 0) / segments.length;
    }, [files]);

    const confidenceText = confidenceValue !== null
        ? `${Math.round(confidenceValue * 100)}%`
        : 'N/A';

    // Neutral eingefärbt: die Ampel steht nur für auffällig/unauffällig
    const confidenceStatus = {
        label: confidenceValue === null ? '—'
            : confidenceValue >= CONFIDENCE_HIGH ? 'Hoch'
                : confidenceValue >= CONFIDENCE_MEDIUM ? 'Mittel' : 'Niedrig',
        className: 'status-gray',
    };

    const integratedStatus = metrics?.integrated_index !== undefined
        ? metrics.integrated_index > CUTOFF_INTEGRATED
            ? { label: 'Auffällig', className: 'status-red' }
            : { label: 'Unauffällig', className: 'status-green' }
        : { label: '—', className: 'status-gray' };

    const symStatus = metrics?.avg_symptom_score !== undefined
        ? metrics.avg_symptom_score > CUTOFF_SYMPTOM
            ? { label: 'Auffällig', className: 'status-red' }
            : { label: 'Unauffällig', className: 'status-green' }
        : { label: '—', className: 'status-gray' };

    const compStatus = metrics?.avg_competence_score !== undefined
        ? metrics.avg_competence_score < CUTOFF_COMPETENCE
            ? { label: 'Auffällig', className: 'status-red' }
            : { label: 'Unauffällig', className: 'status-green' }
        : { label: '—', className: 'status-gray' };

    return (
        <div>
            {/* Header */}
            <div className="result-content-header">
                <h1>Übersicht</h1>
                <p>Zusammenfassung der Analyse-Ergebnisse</p>
            </div>


            {/* Split Layout: 2/3 info list + 1/3 capsule chart */}
            <div className="overview-split">
                {/* Left: Metrics info list */}
                <div className="overview-split-left">
                    <div className="overview-info-panel">
                        <h3 className="overview-info-title">Kennzahlen</h3>
                        <ul className="overview-info-list">
                            {/* Integrated Index */}
                            <li className="overview-info-item">
                                <div className="info-item-left">
                                    <TrendingUp size={16} className="info-item-icon" />
                                    <span className="info-item-label">
                                        Integrated Index
                                        <InfoTooltip text={SCORE_HELP.integrated} />
                                    </span>
                                </div>
                                <div className="info-item-right">
                                    <span className="info-item-value">
                                        {metrics?.integrated_index?.toFixed(2) ?? '—'}
                                    </span>
                                    <span className={`info-item-badge ${integratedStatus.className}`}>
                                        {integratedStatus.label}
                                    </span>
                                </div>
                            </li>

                            {/* Symptom Ø */}
                            <li className="overview-info-item">
                                <div className="info-item-left">
                                    <AlertTriangle size={16} className="info-item-icon" />
                                    <span className="info-item-label">
                                        Symptomscore Ø
                                        <InfoTooltip text={SCORE_HELP.symptom} />
                                    </span>
                                </div>
                                <div className="info-item-right">
                                    <span className="info-item-value">
                                        {metrics?.avg_symptom_score?.toFixed(2) ?? '—'}
                                    </span>
                                    <span className={`info-item-badge ${symStatus.className}`}>
                                        {symStatus.label}
                                    </span>
                                </div>
                            </li>

                            {/* Kompetenz Ø */}
                            <li className="overview-info-item">
                                <div className="info-item-left">
                                    <TrendingDown size={16} className="info-item-icon" />
                                    <span className="info-item-label">
                                        Kompetenzscore Ø
                                        <InfoTooltip text={SCORE_HELP.competence} />
                                    </span>
                                </div>
                                <div className="info-item-right">
                                    <span className="info-item-value">
                                        {metrics?.avg_competence_score?.toFixed(2) ?? '—'}
                                    </span>
                                    <span className={`info-item-badge ${compStatus.className}`}>
                                        {compStatus.label}
                                    </span>
                                </div>
                            </li>

                            {/* Modell-Sicherheit */}
                            <li className="overview-info-item">
                                <div className="info-item-left">
                                    <ShieldCheck size={16} className="info-item-icon" />
                                    <span className="info-item-label">
                                        Modell-Sicherheit
                                        <InfoTooltip text={SCORE_HELP.confidence} />
                                    </span>
                                </div>
                                <div className="info-item-right">
                                    <span className="info-item-value">{confidenceText}</span>
                                    <span className={`info-item-badge ${confidenceStatus.className}`}>
                                        {confidenceStatus.label}
                                    </span>
                                </div>
                            </li>

                            {/* Dominanter Subtyp */}
                            <li className="overview-info-item">
                                <div className="info-item-left">
                                    <Brain size={16} className="info-item-icon" />
                                    <span className="info-item-label">Ergebnis</span>
                                </div>
                                <div className="info-item-right">
                                    <span className="info-item-value" style={{ fontSize: 13 }}>
                                        {metrics?.dominant_subtype || '—'}
                                    </span>
                                </div>
                            </li>
                        </ul>
                    </div>
                </div>

                {/* Right: Capsule Chart (compact, clickable) */}
                <div className="overview-split-right max-h-[60vh] overflow-hidden">
                    <CapsuleChart
                        files={files}
                        metrics={metrics}
                        mode="years"
                        compact={true}
                        onClick={onNavigateToStatistics}
                    />
                </div>
            </div>

            <section className="overview-info-panel mt-6">
                <div className="flex items-center justify-between gap-3 mb-3">
                    <h3 className="overview-info-title" style={{ margin: 0 }}>Modellsicherheit je Dokument</h3>
                    <InfoTooltip text="Durchschnitt der Annotation-Sicherheiten innerhalb des jeweiligen Dokuments. Die Werte sind Schätzungen des Modells und keine klinische Gewissheit." />
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                    {files.filter(file => file.status === 'done').map(file => {
                        const confidence = calcFileModelConfidence(file);
                        return (
                            <div key={file.file_id} className="flex items-center justify-between gap-3 rounded-lg border border-slate-100 px-3 py-2">
                                <span className="min-w-0 truncate text-sm text-slate-600" title={file.filename}>{file.filename}</span>
                                <span className="shrink-0 text-sm font-bold text-slate-800">{confidence == null ? 'N/A' : `${Math.round(confidence * 100)}%`}</span>
                            </div>
                        );
                    })}
                </div>
                <p className="mt-3 text-xs text-slate-400">Passagen-Sicherheit wird direkt an jeder markierten Textpassage angezeigt.</p>
            </section>


        </div>
    );
}
