import { useMemo, useState } from 'react';
import { AnalysisFile, AnalysisMetrics, ReviewMode, LOW_CONFIDENCE_THRESHOLD, PRIORITIZED_MIN_REVIEW_COUNT, QUICK_REVIEW_ENABLED } from '../../types';
import { calcModelConfidence, collectAnnotations } from '../../utils/modelConfidence';
import { REVIEW_MODE_HELP, SCORE_HELP } from '../../utils/explanations';
import { Info } from 'lucide-react';

interface ReviewModeSelectionProps {
    files: AnalysisFile[];
    metrics: AnalysisMetrics | null;
    analysisStartTime?: number | null;
    onSelectMode: (mode: ReviewMode) => void;
}

const QUICK_DISABLED_HINT = 'Der Schnelle Review Modus ist derzeit deaktiviert, bis dem Modell genug vertraut werden kann und die entsprechenden Tests abgeschlossen sind mit positiven Ergebnissen.';

export default function ReviewModeSelection({ files, metrics, onSelectMode }: ReviewModeSelectionProps) {
    const [showHelp, setShowHelp] = useState(false);
    const modelConfidence = useMemo(() => calcModelConfidence(files), [files]);

    // Anzahl der Annotationen, die im jeweiligen Modus überprüft werden müssten.
    const reviewCounts = useMemo(() => {
        const annotations = collectAnnotations(files);
        const total = annotations.length;
        const lowConf = annotations.filter(a => (a.confidence ?? 0) < LOW_CONFIDENCE_THRESHOLD).length;
        const prioritized = Math.min(total, Math.max(lowConf, PRIORITIZED_MIN_REVIEW_COUNT));
        return { total, lowConf, prioritized };
    }, [files]);

    const confidencePct = modelConfidence != null ? Math.round(modelConfidence * 100) : null;
    // Empfehlung nach der 90%-Regel (ungerundet verglichen, damit 89,6 % nicht als 90 % zählt).
    // Solange das Schnelle Review gesperrt ist, übernimmt im dritten Fall das Priorisierte Review.
    const idealMode: ReviewMode = modelConfidence == null || modelConfidence < LOW_CONFIDENCE_THRESHOLD
        ? 'full'
        : reviewCounts.lowConf > 0 ? 'prioritized' : 'quick';
    const quickWouldFit = idealMode === 'quick' && !QUICK_REVIEW_ENABLED;
    const recommendedMode: ReviewMode = quickWouldFit ? 'prioritized' : idealMode;

    const metricCards = [
        {
            label: 'Diagnose (Modell)',
            value: metrics?.dominant_subtype ?? 'N/A',
            icon: 'fa-solid fa-clipboard-check',
            isText: true,
        },
        {
            label: 'Integrated Index',
            value: metrics ? metrics.integrated_index.toFixed(2) : 'N/A',
            icon: 'fa-solid fa-scale-balanced',
            help: SCORE_HELP.integrated,
        },
        {
            label: 'Symptom-Score',
            value: metrics ? metrics.avg_symptom_score.toFixed(2) : 'N/A',
            icon: 'fa-solid fa-triangle-exclamation',
            help: SCORE_HELP.symptom,
        },
        {
            label: 'Kompetenz-Score',
            value: metrics ? metrics.avg_competence_score.toFixed(2) : 'N/A',
            icon: 'fa-solid fa-star',
            help: SCORE_HELP.competence,
        },
        {
            label: 'Ø Modellsicherheit',
            value: confidencePct != null ? `${confidencePct}%` : 'N/A',
            icon: 'fa-solid fa-shield-halved',
            help: `${SCORE_HELP.confidence} Grundlage: ${reviewCounts.total} Annotationen.`,
        },
    ];

    const modeCards: {
        mode: ReviewMode;
        title: string;
        subtitle: string;
        description: string;
        icon: string;
        badge: string;
    }[] = [
            {
                mode: 'quick',
                title: 'Schnelles Review',
                subtitle: 'Quick Review',
                description: REVIEW_MODE_HELP.quick,
                icon: 'fa-solid fa-bolt',
                badge: '0 Einträge zu prüfen',
            },
            {
                mode: 'prioritized',
                title: 'Priorisiertes Review',
                subtitle: 'Prioritized Review',
                description: REVIEW_MODE_HELP.prioritized,
                icon: 'fa-solid fa-list-check',
                badge: `${reviewCounts.prioritized} Einträge zu prüfen`,
            },
            {
                mode: 'full',
                title: 'Vollständiges Review',
                subtitle: 'Full Review',
                description: REVIEW_MODE_HELP.full,
                icon: 'fa-solid fa-clipboard-list',
                badge: `${reviewCounts.total} Einträge zu prüfen`,
            },
        ];

    const recommendedTag = <span className="rounded-full bg-slate-800 px-2 py-1 text-[11px] font-bold text-white">Empfohlen</span>;

    return (
        <div className="max-w-6xl mx-auto px-6 py-4 space-y-5 animate-fade-in-quick">
            {/* HEADER */}
            <div className="text-center">
                <div className="inline-flex items-center gap-2 text-emerald-600 mb-1">
                    <i className="fa-solid fa-check-circle text-xl"></i>
                    <span className="font-semibold">Analyse abgeschlossen</span>
                </div>
                <h2 className="text-2xl font-bold text-slate-800 mb-1">Vorläufiges Ergebnis</h2>
                <p className="text-slate-500 max-w-2xl mx-auto text-sm">
                    Das Modell hat folgende Einschätzung getroffen. Wählen Sie anschließend,
                    wie umfangreich Sie die Ergebnisse überprüfen möchten.
                </p>
            </div>

            {/* METRICS OVERVIEW */}
            <div id="review-mode-metrics" className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
                {metricCards.map(card => (
                    <div key={card.label} className="bg-white rounded-xl shadow-sm border border-slate-100 p-4 flex flex-col gap-1.5">
                        <div className="flex items-center gap-2 text-slate-400">
                            <i className={`${card.icon} text-sm`}></i>
                            <span className="text-xs font-semibold uppercase tracking-wide">{card.label}</span>
                            {card.help && (
                                <span className="group/info relative" tabIndex={0}>
                                    <Info className="w-4 h-4 text-slate-400" aria-label={`Informationen zu ${card.label}`} />
                                    <span role="tooltip" className="pointer-events-none absolute top-full right-0 z-20 mt-2 hidden w-72 rounded-lg bg-slate-800 p-3 text-left text-xs font-normal normal-case tracking-normal text-white shadow-xl group-hover/info:block group-focus-within/info:block">
                                        {card.help}
                                    </span>
                                </span>
                            )}
                        </div>
                        <span className={`font-bold text-slate-800 ${card.isText ? 'text-base leading-snug' : 'text-2xl tabular-nums'}`}>
                            {card.value}
                        </span>
                    </div>
                ))}
            </div>

            <div className="flex justify-center">
                <button type="button" onClick={() => setShowHelp(value => !value)} className="inline-flex items-center gap-2 text-sm font-semibold text-slate-600 hover:text-slate-900">
                    <Info className="w-4 h-4" /> Was bedeuten die Scores und Review-Modi?
                </button>
            </div>
            {showHelp && (
                <div className="mx-auto max-w-4xl rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-700 space-y-2">
                    <p><strong>Integrated Index:</strong> {SCORE_HELP.integrated}</p>
                    <p><strong>Symptom-Score:</strong> {SCORE_HELP.symptom}</p>
                    <p><strong>Kompetenz-Score:</strong> {SCORE_HELP.competence}</p>
                    <p><strong>Modellsicherheit:</strong> {SCORE_HELP.confidence}</p>
                    <p>
                        <strong>Review-Modi:</strong> Vollständig – {REVIEW_MODE_HELP.full} Priorisiert – {REVIEW_MODE_HELP.prioritized} Schnell – {REVIEW_MODE_HELP.quick}
                    </p>
                    <p>{REVIEW_MODE_HELP.recommendation}</p>
                </div>
            )}

            {/* REVIEW MODE CHOICE */}
            <div id="review-mode-choice">
                <h3 className="text-center text-lg font-bold text-slate-700 mb-1">Wie möchten Sie überprüfen?</h3>
                <p className="text-center text-xs text-slate-500 mb-4">
                    {quickWouldFit
                        ? 'Alle Annotationen liegen bei mindestens 90 % Sicherheit – das Schnelle Review wäre möglich, ist aber derzeit deaktiviert. Empfohlen wird daher das Priorisierte Review.'
                        : 'Die Empfehlung folgt der 90%-Regel zur Modellsicherheit; die Wahl bleibt bei Ihnen.'}
                </p>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {modeCards.map(card => {
                        const disabled = card.mode === 'quick' && !QUICK_REVIEW_ENABLED;
                        const content = (
                            <>
                                <div className="flex items-start justify-between gap-2">
                                    <div className="w-10 h-10 rounded-xl flex items-center justify-center mb-3 bg-slate-100 text-slate-700">
                                        <i className={`${card.icon} text-lg`}></i>
                                    </div>
                                    {recommendedMode === card.mode && recommendedTag}
                                </div>
                                <h4 className="text-lg font-bold text-slate-800">{card.title}</h4>
                                <p className="text-xs text-slate-400 font-medium mb-2">{card.subtitle}</p>
                                <p className="text-sm text-slate-600 leading-relaxed flex-1">{card.description}</p>
                                <div className="mt-3 flex items-center justify-between">
                                    <span className="text-xs font-semibold text-slate-500 bg-slate-50 border border-slate-100 rounded-full px-3 py-1">
                                        {card.badge}
                                    </span>
                                    <i className={`fa-solid ${card.mode === 'quick' ? 'fa-download' : 'fa-arrow-right'} text-slate-300 group-hover:text-slate-600 transition-colors`}></i>
                                </div>
                            </>
                        );
                        return disabled ? (
                            <div key={card.mode} className="relative group/quickdisabled" title={QUICK_DISABLED_HINT}>
                                <button disabled className="text-left bg-white rounded-2xl border border-slate-200 shadow-sm p-5 flex flex-col h-full opacity-50 cursor-not-allowed w-full">
                                    {content}
                                </button>
                                <span className="pointer-events-none absolute bottom-full left-1/2 -translate-x-1/2 mb-2 w-72 rounded-lg bg-slate-800 p-3 text-xs text-white shadow-xl opacity-0 group-hover/quickdisabled:opacity-100 transition-opacity z-30">
                                    {QUICK_DISABLED_HINT}
                                </span>
                            </div>
                        ) : (
                            <button
                                key={card.mode}
                                onClick={() => onSelectMode(card.mode)}
                                className="group text-left bg-white rounded-2xl border border-slate-200 shadow-sm p-5 transition-all hover:shadow-lg hover:border-slate-700 flex flex-col h-full"
                            >
                                {content}
                            </button>
                        );
                    })}
                </div>
            </div>
        </div>
    );
}
