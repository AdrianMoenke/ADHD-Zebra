import { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import { AnalysisFile, Annotation, AnnotationCreate, SingleFileResult, AnnotationUpdate } from '../../../../types';
import { getCategoryLabel } from '../../../../utils/categoryLabel';
import { buildAnnotationSlices, pickPrimaryAnnotation } from '../../../../utils/annotationSlices';
import { annotationHighlightClasses, CATEGORY_COLORS, confidenceBadgeClasses } from '../../../../utils/annotationColors';
import { FILE_SCORE_HELP, SCORE_HELP } from '../../../../utils/explanations';
import InfoTooltip from '../../../InfoTooltip';
import { useTextSelection } from '../../../../hooks/useTextSelection';
import CreateAnnotationPopover from '../../../CreateAnnotationPopover';
import AnnotationDetails from './AnnotationDetails';
import { Filter } from 'lucide-react';

// --- Filter types ---
type TypeFilter = 'symptom' | 'competence' | 'irrelevant';
type SeverityFilter = 'klinisch' | 'subklinisch';

interface DetailsTabProps {
    file: AnalysisFile | undefined;
    onUpdateAnnotation?: (fileId: string, annotationId: string, update: AnnotationUpdate) => Promise<void>;
    onCreateAnnotation?: (fileId: string, annotation: AnnotationCreate) => Promise<Annotation>;
    onDeleteAnnotation?: (fileId: string, annotationId: string) => Promise<void>;
}

// --- Annotated text rendering (with click-to-select) ---

function renderAnnotatedText(
    fileResult: SingleFileResult | undefined,
    selectedId: string | null,
    onSelect: (ann: Annotation) => void,
    isVisible: (ann: Annotation) => boolean
) {
    if (!fileResult) return null;
    const text = fileResult.content.full_text;
    const slices = buildAnnotationSlices(
        text.length,
        fileResult.content.annotations
    );
    const elements: JSX.Element[] = slices.map((slice) => {
        const sliceText = (
            <span key={`text-${slice.start}-${slice.end}`} data-slice-start={slice.start}>
                {text.substring(slice.start, slice.end)}
            </span>
        );
        if (slice.annotations.length === 0) return sliceText;

        const visible = slice.annotations.filter(isVisible);
        const candidates = visible.length > 0 ? visible : slice.annotations;
        const ann = pickPrimaryAnnotation(candidates, selectedId);

        const colorClass = annotationHighlightClasses(ann);

        const isSelected = slice.annotations.some(item => item.id === selectedId);
        const selectedRing = isSelected ? 'ring-2 ring-slate-700 ring-offset-1' : '';
        const dimmed = visible.length === 0;
        const title = slice.annotations
            .map(item => `${getCategoryLabel(item.category)} · ${item.subcategory} · Sicherheit ${(item.confidence * 100).toFixed(0)}%`)
            .join('\n');

        return (
            <span
                key={`ann-${slice.start}-${slice.end}`}
                data-annotation-ids={slice.annotations.map(item => item.id).join(' ')}
                className={`annotation-span px-1 mx-0.5 rounded border-b-2 cursor-pointer transition-all ${dimmed ? 'opacity-20 pointer-events-none' : ''} ${colorClass} ${selectedRing}`}
                title={title}
                onClick={() => {
                    // Text was dragged over, not clicked: the create popover takes over
                    if (window.getSelection()?.isCollapsed === false) return;
                    onSelect(ann);
                }}
            >
                <span className={`mr-1 inline-flex select-none items-center gap-1 rounded border px-1 py-0.5 align-middle text-[10px] font-bold leading-none ${confidenceBadgeClasses(ann.confidence)}`} title={`Modellsicherheit: ${(ann.confidence * 100).toFixed(0)}%`}>
                    <i className="fa-solid fa-shield-halved text-[9px]"></i>{(ann.confidence * 100).toFixed(0)}%
                </span>
                {sliceText}
            </span>
        );
    });

    return (
        <div className="whitespace-pre-line leading-loose text-justify font-serif text-slate-700">
            {elements}
        </div>
    );
}

// --- Scroll selected annotation into view ---
function scrollToAnnotation(annId: string) {
    const el = Array.from(
        document.querySelectorAll<HTMLElement>('[data-annotation-ids]')
    ).find(candidate =>
        (candidate.dataset.annotationIds || '').split(' ').includes(annId)
    );
    if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
}

// --- Component ---

export default function DetailsTab({ file, onUpdateAnnotation, onCreateAnnotation, onDeleteAnnotation }: DetailsTabProps) {
    const [selectedAnnotation, setSelectedAnnotation] = useState<Annotation | null>(null);
    const containerRef = useRef<HTMLDivElement>(null);
    const textBoxRef = useRef<HTMLDivElement>(null);
    const { selection, getAnchorRect, clear: closePopover, cancel: cancelPopover } =
        useTextSelection(textBoxRef, file?.result?.content.full_text, !!onCreateAnnotation);

    // --- Filter state ---
    const [activeTypes, setActiveTypes] = useState<Set<TypeFilter>>(new Set(['symptom', 'competence', 'irrelevant']));
    const [activeSeverities, setActiveSeverities] = useState<Set<SeverityFilter>>(new Set(['klinisch', 'subklinisch']));

    const toggleType = (t: TypeFilter) => {
        setActiveTypes(prev => {
            const next = new Set(prev);
            if (next.has(t)) next.delete(t); else next.add(t);
            return next;
        });
    };
    const toggleSeverity = (s: SeverityFilter) => {
        setActiveSeverities(prev => {
            const next = new Set(prev);
            if (next.has(s)) next.delete(s); else next.add(s);
            return next;
        });
    };

    const isAnnotationVisible = useCallback((ann: Annotation): boolean => {
        // Type filter
        if (ann.type === 'competence' && !activeTypes.has('competence')) return false;
        if (ann.type === 'symptom' && !activeTypes.has('symptom')) return false;
        if (ann.type === 'irrelevant' && !activeTypes.has('irrelevant')) return false;
        // Severity filter (only applies to symptom type)
        if (ann.type === 'symptom') {
            if (ann.severity === 2 && !activeSeverities.has('klinisch')) return false;
            if (ann.severity <= 1 && !activeSeverities.has('subklinisch')) return false;
        }
        return true;
    }, [activeTypes, activeSeverities]);

    // Count annotations per filter for badge display
    const filterCounts = useMemo(() => {
        if (!file?.result) return { symptom: 0, competence: 0, irrelevant: 0, klinisch: 0, subklinisch: 0 };
        const anns = file.result.content.annotations;
        return {
            symptom: anns.filter(a => a.type === 'symptom').length,
            competence: anns.filter(a => a.type === 'competence').length,
            irrelevant: anns.filter(a => a.type === 'irrelevant').length,
            klinisch: anns.filter(a => a.type === 'symptom' && a.severity === 2).length,
            subklinisch: anns.filter(a => a.type === 'symptom' && a.severity <= 1).length,
        };
    }, [file?.result]);

    // Sorted annotations (by position in text) — used for navigation
    const sortedAnnotations = file?.result
        ? [...file.result.content.annotations].sort((a, b) => a.start_offset - b.start_offset)
        : [];

    // Relevant annotations only (skip Irrelevant) — used for arrow key nav
    const relevantAnnotations = sortedAnnotations.filter((a) => a.category !== 'Irrelevant');

    // Auto-select first relevant annotation when file changes
    useEffect(() => {
        if (file?.status === 'done' && file.result) {
            const firstRelevant = [...file.result.content.annotations]
                .sort((a, b) => a.start_offset - b.start_offset)
                .find((a) => a.category !== 'Irrelevant');

            if (firstRelevant) {
                setSelectedAnnotation(firstRelevant);
                // Small delay to let DOM render before scrolling
                setTimeout(() => scrollToAnnotation(firstRelevant.id), 100);
            } else {
                setSelectedAnnotation(null);
            }
        } else {
            setSelectedAnnotation(null);
        }
    }, [file?.file_id]); // eslint-disable-line react-hooks/exhaustive-deps

    // Keep selectedAnnotation in sync with latest annotation data (e.g. after inline edit)
    useEffect(() => {
        if (!selectedAnnotation || !file?.result) return;
        const fresh = file.result.content.annotations.find(a => a.id === selectedAnnotation.id);
        if (fresh && fresh !== selectedAnnotation) {
            setSelectedAnnotation(fresh);
        }
    }, [file?.result?.content.annotations]); // eslint-disable-line react-hooks/exhaustive-deps

    // Handle click — any annotation (including Irrelevant)
    const handleAnnotationClick = useCallback((ann: Annotation) => {
        setSelectedAnnotation(ann);
        scrollToAnnotation(ann.id);
    }, []);

    // Arrow key navigation — skip Irrelevant
    useEffect(() => {
        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
            if (relevantAnnotations.length === 0) return;

            // Don't capture if user is typing in an input
            const tag = (e.target as HTMLElement)?.tagName;
            if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;

            e.preventDefault();

            const currentId = selectedAnnotation?.id;
            let currentIdx = currentId
                ? relevantAnnotations.findIndex((a) => a.id === currentId)
                : -1;

            // If current selection is Irrelevant (clicked), find nearest relevant
            if (currentIdx === -1 && selectedAnnotation) {
                // Jump to first relevant annotation
                currentIdx = -1;
            }

            let nextIdx: number;
            if (e.key === 'ArrowRight') {
                nextIdx = currentIdx + 1;
                if (nextIdx >= relevantAnnotations.length) nextIdx = 0; // wrap
            } else {
                nextIdx = currentIdx - 1;
                if (nextIdx < 0) nextIdx = relevantAnnotations.length - 1; // wrap
            }

            const next = relevantAnnotations[nextIdx];
            if (next) {
                setSelectedAnnotation(next);
                scrollToAnnotation(next.id);
            }
        };

        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [selectedAnnotation, relevantAnnotations]);

    // --- Early returns for non-done states ---

    if (!file) {
        return (
            <div>
                <div className="result-content-header">
                    <h1>Details</h1>
                    <p>Wählen Sie ein Zeugnis in der Seitenleiste aus.</p>
                </div>
                <div className="flex flex-col items-center justify-center py-24 text-slate-400">
                    <i className="fa-regular fa-file-lines text-5xl mb-4 opacity-40"></i>
                    <p className="text-sm">Kein Zeugnis ausgewählt</p>
                </div>
            </div>
        );
    }

    if (file.status === 'running' || file.status === 'pending') {
        return (
            <div>
                <div className="result-content-header">
                    <h1>Details</h1>
                    <p>{file.filename}</p>
                </div>
                <div className="flex flex-col items-center justify-center py-24 text-slate-400">
                    <i className="fa-solid fa-circle-notch fa-spin text-5xl text-blue-400 mb-6"></i>
                    <h2 className="text-lg font-semibold text-slate-600 mb-2">Datei wird analysiert</h2>
                    <div className="w-48 bg-gray-200 rounded-full h-2 mb-2">
                        <div
                            className="bg-blue-500 h-2 rounded-full transition-all duration-300"
                            style={{ width: `${file.progress}%` }}
                        />
                    </div>
                    <p className="text-xs font-mono text-slate-400">{file.progress}%</p>
                </div>
            </div>
        );
    }

    if (file.status === 'failed') {
        return (
            <div>
                <div className="result-content-header">
                    <h1>Details</h1>
                    <p>{file.filename}</p>
                </div>
                <div className="flex flex-col items-center justify-center py-24 text-center">
                    <i className="fa-solid fa-triangle-exclamation text-5xl text-red-400 mb-6"></i>
                    <h2 className="text-lg font-semibold text-slate-600 mb-2">Analyse fehlgeschlagen</h2>
                    <p className="text-sm text-slate-500">Die Datei konnte nicht verarbeitet werden.</p>
                </div>
            </div>
        );
    }

    const result = file.result;
    if (!result) return null;

    // --- Free text selection → new annotation ---

    const handleCreateAnnotation = async (annotation: AnnotationCreate) => {
        if (!onCreateAnnotation) return;
        const created = await onCreateAnnotation(file.file_id, annotation);
        cancelPopover();
        setSelectedAnnotation(created);
    };

    // Navigation position display
    const currentRelevantIdx = selectedAnnotation
        ? relevantAnnotations.findIndex((a) => a.id === selectedAnnotation.id)
        : -1;

    return (
        <div ref={containerRef} tabIndex={-1} className="outline-none">
            {/* Header */}
            <div className="result-content-header">
                <h1>
                    Klasse {result.file_metrics.year || file.year}{' '}
                    {file.isHalfYear ? '(Halbjahr)' : ''}
                </h1>
                <p>{file.filename}</p>
            </div>

            {/* Score badges */}
            <div className="detail-header">
                <span className="detail-badge neutral">
                    Jahr: <strong className="ml-1">{result.file_metrics.year || 'N/A'}</strong>
                </span>
                <span className="detail-badge symptom">
                    Symptomscore: <strong className="ml-1">{result.file_metrics.symptom_score}</strong>
                    <InfoTooltip text={FILE_SCORE_HELP.symptom} />
                </span>
                <span className="detail-badge competence">
                    Kompetenzscore: <strong className="ml-1">{result.file_metrics.competence_score}</strong>
                    <InfoTooltip text={FILE_SCORE_HELP.competence} />
                </span>
            </div>

            {/* Legend + keyboard hint: Füllung = Kategorie, Unterstreichung = Ausprägung */}
            <div className="detail-legend flex-wrap">
                <div className="legend-item">
                    <span className="legend-dot" style={{ background: '#fed7aa', borderColor: CATEGORY_COLORS.symptom }} />
                    Symptom
                </div>
                <div className="legend-item">
                    <span className="legend-dot blue" />
                    Kompetenz
                </div>
                <div className="legend-item">
                    <span className="legend-dot" style={{ background: '#f1f5f9', borderColor: '#cbd5e1' }} />
                    Kein Symptom/Kompetenz
                    <InfoTooltip text={SCORE_HELP.irrelevant} />
                </div>
                <div className="legend-item">
                    <span className="inline-block w-4 border-b-2" style={{ borderColor: CATEGORY_COLORS.klinisch }} />
                    Klinisch
                </div>
                <div className="legend-item">
                    <span className="inline-block w-4 border-b-2" style={{ borderColor: CATEGORY_COLORS.subklinisch }} />
                    Subklinisch
                </div>
                <div className="legend-item" style={{ marginLeft: 'auto', opacity: 0.5, fontSize: 11 }}>
                    ← → Pfeiltasten zum Navigieren
                </div>
            </div>

            {/* 2/3 + 1/3 split: Annotated text | Annotation Details */}
            <div id="details-tab" className="details-split">
                {/* Left: Annotated text (2/3) */}
                <div className="details-split-left">
                    <h3 className="font-semibold text-slate-700 text-sm mb-3 flex items-center gap-2">
                        <i className="fa-solid fa-font" />
                        Annotierter Text
                        {onCreateAnnotation && (
                            <span className="ml-auto text-xs font-normal text-slate-400">
                                Text markieren, um eine eigene Annotation zu setzen
                            </span>
                        )}
                    </h3>

                    {/* Filter chips */}
                    <div className="flex flex-wrap items-center gap-2 mb-3">
                        <span className="text-xs text-slate-400 flex items-center gap-1"><Filter size={12} /> Filter:</span>

                        {/* Type filters */}
                        <button
                            onClick={() => toggleType('symptom')}
                            className={`px-2.5 py-1 rounded-full text-xs font-semibold border transition-all ${
                                activeTypes.has('symptom')
                                    ? 'bg-orange-100 border-orange-300 text-orange-800'
                                    : 'bg-slate-50 border-slate-200 text-slate-400 opacity-60'
                            }`}
                        >
                            Symptom ({filterCounts.symptom})
                        </button>
                        <button
                            onClick={() => toggleType('competence')}
                            className={`px-2.5 py-1 rounded-full text-xs font-semibold border transition-all ${
                                activeTypes.has('competence')
                                    ? 'bg-blue-100 border-blue-300 text-blue-800'
                                    : 'bg-slate-50 border-slate-200 text-slate-400 opacity-60'
                            }`}
                        >
                            Kompetenz ({filterCounts.competence})
                        </button>
                        <button
                            onClick={() => toggleType('irrelevant')}
                            className={`px-2.5 py-1 rounded-full text-xs font-semibold border transition-all ${
                                activeTypes.has('irrelevant')
                                    ? 'bg-slate-100 border-slate-300 text-slate-600'
                                    : 'bg-slate-50 border-slate-200 text-slate-400 opacity-60'
                            }`}
                        >
                            Kein Symptom/Kompetenz ({filterCounts.irrelevant})
                        </button>

                        <span className="w-px h-4 bg-slate-200 mx-1"></span>

                        {/* Severity filters */}
                        <button
                            onClick={() => toggleSeverity('klinisch')}
                            className={`px-2.5 py-1 rounded-full text-xs font-semibold border transition-all ${
                                activeSeverities.has('klinisch')
                                    ? 'bg-red-100 border-red-300 text-red-800'
                                    : 'bg-slate-50 border-slate-200 text-slate-400 opacity-60'
                            }`}
                        >
                            Klinisch ({filterCounts.klinisch})
                        </button>
                        <button
                            onClick={() => toggleSeverity('subklinisch')}
                            className={`px-2.5 py-1 rounded-full text-xs font-semibold border transition-all ${
                                activeSeverities.has('subklinisch')
                                    ? 'bg-amber-100 border-amber-300 text-amber-800'
                                    : 'bg-slate-50 border-slate-200 text-slate-400 opacity-60'
                            }`}
                        >
                            Subklinisch ({filterCounts.subklinisch})
                        </button>
                    </div>

                    <div className="annotated-text-box" ref={textBoxRef} data-annotated-text>
                        {renderAnnotatedText(result, selectedAnnotation?.id ?? null, handleAnnotationClick, isAnnotationVisible)}
                    </div>
                    {selection && (
                        <CreateAnnotationPopover
                            selection={selection}
                            getAnchorRect={getAnchorRect}
                            onCreate={handleCreateAnnotation}
                            onDismiss={closePopover}
                            onCancel={cancelPopover}
                        />
                    )}
                </div>

                {/* Right: Annotation details (1/3) */}
                <div id="annotation-details-panel" className="details-split-right">
                    <AnnotationDetails
                        annotation={selectedAnnotation}
                        position={currentRelevantIdx >= 0 ? currentRelevantIdx + 1 : undefined}
                        total={relevantAnnotations.length}
                        onSave={onUpdateAnnotation && selectedAnnotation && file ? (update) => onUpdateAnnotation(file.file_id, selectedAnnotation.id, update) : undefined}
                        onDelete={onDeleteAnnotation && selectedAnnotation ? async () => {
                            await onDeleteAnnotation(file.file_id, selectedAnnotation.id);
                            setSelectedAnnotation(null);
                        } : undefined}
                    />
                </div>
            </div>
        </div>
    );
}
