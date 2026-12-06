import { useState, useMemo, useEffect, useRef } from 'react';

import { LOW_CONFIDENCE_THRESHOLD, PRIORITIZED_MIN_REVIEW_COUNT, AnalysisFile, Annotation, AnnotationCreate, AnnotationUpdate, ReviewMode, ValenceType } from '../../types';
import { getCategoryLabel } from '../../utils/categoryLabel';
import FileReviewSection from './FileReviewSection';
import ReviewItem from './ReviewItem';

// Tenor embed: inject the external script once, then render the embed div.
// The script scans for .tenor-gif-embed divs and replaces them with iframes.
function TenorZebraGif() {
    useEffect(() => {
        // If script already loaded, call createIframe directly if available
        if ((window as any).tenor_config === undefined) {
            (window as any).tenor_config = { key: '' };
        }
        const existing = document.getElementById('tenor-embed-script');
        if (!existing) {
            const script = document.createElement('script');
            script.id = 'tenor-embed-script';
            script.src = 'https://tenor.com/embed.js';
            script.async = true;
            document.body.appendChild(script);
        } else {
            // Script already present — re-trigger embed scanning if possible
            if (typeof (window as any).createIframe === 'function') {
                (window as any).createIframe();
            }
        }
    }, []);

    return (
        <div className="flex justify-center py-4 px-8">
            <div
                className="tenor-gif-embed w-full max-w-xs"
                data-postid="2624025419231566099"
                data-share-method="host"
                data-aspect-ratio="1.48214"
                data-width="100%"
            >
                <a href="https://tenor.com/view/zebra-run-gif-2624025419231566099">Zebra Run</a>
            </div>
        </div>
    );
}


interface AnnotationReviewProps {
    files: AnalysisFile[];
    analysisStartTime?: number | null;
    reviewMode?: ReviewMode | null;
    // 'processing' = Analyse läuft noch (nur Fortschritt/Animation, keine Tabs/Buttons)
    // 'review'     = Analyse fertig, manuelles Review aktiv
    phase?: 'processing' | 'review';
    onUpdateAnnotation: (fileId: string, annotationId: string, update: AnnotationUpdate) => Promise<void>;
    onCreateAnnotation?: (fileId: string, annotation: AnnotationCreate) => Promise<Annotation>;
    onDeleteAnnotation?: (fileId: string, annotationId: string) => Promise<void>;
    onConfirmReview: () => void;
    onShowHelp?: () => void;
}

// Internal type for annotations with parent file context
type AnnotationWithContext = Annotation & {
    fileId: string;
    filename: string;
    fileYear?: number;
    fileIsHalfYear?: boolean;
};

export default function AnnotationReview({ files, analysisStartTime, reviewMode = 'prioritized', phase = 'review', onUpdateAnnotation, onCreateAnnotation, onDeleteAnnotation, onConfirmReview, onShowHelp }: AnnotationReviewProps) {
    // Local state for manually "confirmed" low confidence items (if user just clicks "Confirm" without editing)
    const [confirmedIds, setConfirmedIds] = useState<Set<string>>(() => {
        const initial = new Set<string>();
        files.forEach(f => {
            if (f.result?.content?.annotations) {
                f.result.content.annotations.forEach(ann => {
                    if (ann.is_confirmed) initial.add(ann.id);
                });
            }
        });
        return initial;
    });

    // Track which file is expanded in the "All Annotations" view
    const [expandedFileId, setExpandedFileId] = useState<string | null>(null);
    const [hasAutoExpanded, setHasAutoExpanded] = useState(false); // Ref to track if we already auto-expanded

    // Tab state
    const [activeTab, setActiveTab] = useState<'detections' | 'review'>('review');

    // State for carousel navigation in Review tab
    const [currentReviewIndex, setCurrentReviewIndex] = useState(0);
    const [animatingGroup, setAnimatingGroup] = useState(false);
    const [slideDirection, setSlideDirection] = useState<'left' | 'right'>('right');

    // --- Elapsed Timer ---
    const isProcessing = useMemo(() => files.some(f => f.status === 'running' || f.status === 'pending'), [files]);
    const [elapsed, setElapsed] = useState(() =>
        analysisStartTime ? Math.floor((Date.now() - analysisStartTime) / 1000) : 0
    );
    const [finalElapsed, setFinalElapsed] = useState<number | null>(null);
    const prevProcessingRef = useRef(isProcessing);

    useEffect(() => {
        if (!analysisStartTime || !isProcessing) return;
        setElapsed(Math.floor((Date.now() - analysisStartTime) / 1000));
        const timer = window.setInterval(() => {
            setElapsed(Math.floor((Date.now() - analysisStartTime) / 1000));
        }, 1000);
        return () => clearInterval(timer);
    }, [analysisStartTime, isProcessing]);

    useEffect(() => {
        if (prevProcessingRef.current && !isProcessing && analysisStartTime) {
            setFinalElapsed(Math.floor((Date.now() - analysisStartTime) / 1000));
        }
        prevProcessingRef.current = isProcessing;
    }, [isProcessing, analysisStartTime]);

    const formatTime = (seconds: number) => {
        const m = Math.floor(seconds / 60).toString().padStart(2, '0');
        const s = (seconds % 60).toString().padStart(2, '0');
        return `${m}:${s}`;
    };

    // --- Derived Data ---

    // 1. Sort files FIRST: Year ASC, then Halbjahr (true) before Endjahr (false)
    const sortedFiles = useMemo(() => {
        if (!files) return [];
        return [...files].sort((a, b) => {
            // 1. Sort by Year
            const yearA = a.year || 0;
            const yearB = b.year || 0;
            if (yearA !== yearB) {
                return yearA - yearB;
            }
            // 2. Sort by Semester (Halbjahr first)
            // isHalfYear: true (Halbjahr) should come before false (Endjahr/Zeugnis)
            if (a.isHalfYear === b.isHalfYear) return 0;
            return a.isHalfYear ? -1 : 1;
        });
    }, [files]);

    // 2. All annotations flattened with file context, preserving sorted file order
    const allAnnotations = useMemo<AnnotationWithContext[]>(() => {
        return sortedFiles
            .filter(f => f.status === 'done' && f.result)
            .flatMap(f => f.result!.content.annotations.map(ann => ({
                ...ann,
                fileId: f.file_id,
                filename: f.filename,
                // Add extra context for grouping
                fileYear: f.year,
                fileIsHalfYear: f.isHalfYear
            })));
    }, [sortedFiles]);

    // IDs der Annotationen, die im gewählten Review-Modus überprüft werden sollen.
    // - full:        alle Annotationen
    // - prioritized: alle unter dem Confidence-Threshold, mindestens jedoch die
    //                PRIORITIZED_MIN_REVIEW_COUNT unsichersten
    const idsToReview = useMemo<Set<string>>(() => {
        const sorted = [...allAnnotations].sort((a, b) => a.confidence - b.confidence);

        if (reviewMode === 'full') {
            return new Set(sorted.map(a => a.id));
        }

        // prioritized (default)
        const belowThreshold = sorted.filter(a => a.confidence < LOW_CONFIDENCE_THRESHOLD);
        const minCount = Math.min(sorted.length, PRIORITIZED_MIN_REVIEW_COUNT);
        const takeCount = Math.max(belowThreshold.length, minCount);
        return new Set(sorted.slice(0, takeCount).map(a => a.id));
    }, [allAnnotations, reviewMode]);

    // Selbst markierte Passagen kommen bereits bestätigt an (und abgespaltene Reste behalten
    // die Bestätigung ihres Satzes) — hier übernehmen, damit sie nicht erneut zur Prüfung auftauchen
    useEffect(() => {
        const newlyConfirmed = allAnnotations.filter(ann => ann.is_confirmed && !confirmedIds.has(ann.id));
        if (newlyConfirmed.length > 0) {
            setConfirmedIds(prev => new Set([...prev, ...newlyConfirmed.map(ann => ann.id)]));
        }
    }, [allAnnotations, confirmedIds]);

    const fullTextByFile = useMemo(
        () => new Map(files.map(f => [f.file_id, f.result?.content.full_text])),
        [files]
    );

    // Kurze Rückmeldung nach dem Markieren — die Passage ist bestätigt und taucht nicht mehr in den Karten auf
    const [createdNotice, setCreatedNotice] = useState<Annotation | null>(null);
    useEffect(() => {
        if (!createdNotice) return;
        const timer = window.setTimeout(() => setCreatedNotice(null), 6000);
        return () => clearTimeout(timer);
    }, [createdNotice]);

    const handleCreateAnnotation = onCreateAnnotation && (async (fileId: string, annotation: AnnotationCreate) => {
        const created = await onCreateAnnotation(fileId, annotation);
        setCreatedNotice(created);
        return created;
    });

    const lowConfidenceItems = useMemo(() => {
        return allAnnotations.filter(ann =>
            idsToReview.has(ann.id) &&
            !confirmedIds.has(ann.id)
        );
    }, [allAnnotations, idsToReview, confirmedIds]);

    // Group low confidence items by file (Klasse) for the carousel view
    const reviewGroups = useMemo(() => {
        const groups: {
            id: string;
            fileYear?: number;
            isHalfYear?: boolean;
            items: AnnotationWithContext[];
        }[] = [];

        lowConfidenceItems.forEach(item => {
            let group = groups.find(g => g.id === item.fileId);
            if (!group) {
                group = {
                    id: item.fileId,
                    fileYear: item.fileYear,
                    isHalfYear: item.fileIsHalfYear,
                    items: []
                };
                groups.push(group);
            }
            group.items.push(item);
        });
        return groups;
    }, [lowConfidenceItems]);

    // Adjust index if groups change size (e.g. all items in a group confirmed)
    useEffect(() => {
        if (currentReviewIndex >= reviewGroups.length && reviewGroups.length > 0) {
            setCurrentReviewIndex(reviewGroups.length - 1);
        }
    }, [reviewGroups.length, currentReviewIndex]);

    const changeGroup = (newIndex: number) => {
        if (newIndex < 0 || newIndex >= reviewGroups.length) return;
        setSlideDirection(newIndex > currentReviewIndex ? 'right' : 'left');
        setAnimatingGroup(true);
        setTimeout(() => {
            setCurrentReviewIndex(newIndex);
            setAnimatingGroup(false);
        }, 200);
    };

    // 4. Progress Stats
    const finishedCount = files.filter(f => f.status === 'done').length;


    // Auto-expand first file on load
    useEffect(() => {
        if (!hasAutoExpanded && sortedFiles.length > 0) {
            setExpandedFileId(sortedFiles[0].file_id);
            setHasAutoExpanded(true);
        }
    }, [sortedFiles, hasAutoExpanded]);

    // Force Joyride to recalculate spotlight position during/after the progress bar collapse transition
    useEffect(() => {
        let interval: NodeJS.Timeout;
        if (!isProcessing) {
            // The header transition duration is 500ms. Dispatch resize events so Joyride tracks the layout shift.
            interval = setInterval(() => {
                window.dispatchEvent(new Event('resize'));
            }, 50);

            setTimeout(() => {
                clearInterval(interval);
                window.dispatchEvent(new Event('resize')); // One final update
            }, 550);
        }
        return () => clearInterval(interval);
    }, [isProcessing]);


    // --- Handlers ---

    const handleConfirm = (id: string, fileId?: string) => {
        if (!fileId) {
            const item = lowConfidenceItems.find(i => i.id === id);
            if (item) fileId = item.fileId;
        }
        setConfirmedIds(prev => {
            const next = new Set(prev);
            next.add(id);
            return next;
        });
        if (fileId) {
            onUpdateAnnotation(fileId, id, { is_confirmed: true });
        }
    };

    // Batch confirm: all items in a specific group
    const handleConfirmGroup = (groupIndex: number) => {
        const group = reviewGroups[groupIndex];
        if (!group) return;
        setConfirmedIds(prev => {
            const next = new Set(prev);
            group.items.forEach(item => next.add(item.id));
            return next;
        });
        group.items.forEach(item => {
            onUpdateAnnotation(item.fileId, item.id, { is_confirmed: true });
        });
    };

    // Batch confirm: ALL remaining low-confidence items
    const handleConfirmAll = () => {
        setConfirmedIds(prev => {
            const next = new Set(prev);
            lowConfidenceItems.forEach(item => next.add(item.id));
            return next;
        });
        lowConfidenceItems.forEach(item => {
            onUpdateAnnotation(item.fileId, item.id, { is_confirmed: true });
        });
    };

    const handleEdit = async (fileId: string, annotationId: string, update: AnnotationUpdate) => {
        await onUpdateAnnotation(fileId, annotationId, update);
        // Auto-confirm after edit
        handleConfirm(annotationId, fileId);
    };



    const isReadyToFinish = !isProcessing && lowConfidenceItems.length === 0 && files.length > 0;

    return (
        <div className="max-w-[90rem] mx-auto p-6 space-y-8">
            {/* HEADER & PROGRESS */}
            <div className={`transition-all duration-500 ease-in-out ${isProcessing ? 'bg-white rounded-xl shadow-sm p-6 border-b border-gray-100' : 'p-0 opacity-100'}`}>
                {isProcessing && (
                    <div className="flex justify-between items-center mb-4">
                        <div className="text-left">
                            <span className="text-sm font-medium text-slate-500">Wartezeit</span>
                            <p className="text-xl font-bold text-slate-800 tabular-nums">{formatTime(elapsed)}</p>
                        </div>
                        <div className="text-right">
                            <span className="text-sm font-medium text-slate-500">Fortschritt</span>
                            <p className="text-xl font-bold text-slate-800">{finishedCount} / {files.length} Dateien</p>
                        </div>
                    </div>
                )}

                {/* Overall Progress Bar */}
                <div className={`w-full bg-gray-200 rounded-full mb-2 transition-all duration-500 ${isProcessing ? 'h-2.5' : 'h-1 mt-4'}`}>
                    <div
                        className={`rounded-full transition-all duration-500 ${isProcessing ? 'h-2.5 bg-blue-500 animate-pulse' : 'h-1 bg-slate-400'}`}
                        style={{ width: `${Math.round(files.reduce((acc, f) => acc + f.progress, 0) / (files.length || 1))}%` }}
                    ></div>
                </div>
                {isProcessing && <p className="text-xs text-blue-500 text-center"><i className="fa-solid fa-sync fa-spin mr-1"></i> Verarbeitung läuft...</p>}
                {!isProcessing && finalElapsed != null && (
                    <p className="text-xs text-slate-500 text-center mt-1">
                        <i className="fa-solid fa-check mr-1"></i>
                        Analyse abgeschlossen in {formatTime(finalElapsed)}
                    </p>
                )}
            </div>

            {/* TABS Switcher - nur im Review-Modus, nicht während der Analyse */}
            {phase !== 'processing' && (
            <div className="flex justify-center">
                <div id="review-tabs" className="relative bg-white p-1 rounded-full inline-grid grid-cols-2 shadow-sm border border-slate-200">
                    {/* Sliding Background */}
                    <div
                        className={`absolute top-1 bottom-1 left-1 rounded-full bg-slate-800 shadow-md transition-transform duration-300 ease-in-out`}
                        style={{ width: 'calc(50% - 0.25rem)', transform: activeTab === 'review' ? 'translateX(100%)' : 'translateX(0)' }}
                    ></div>

                    <button
                        onClick={() => setActiveTab('detections')}
                        className={`relative z-10 px-6 py-2 rounded-full text-sm font-bold transition-colors duration-300 ${activeTab === 'detections'
                            ? 'text-white'
                            : 'text-slate-500 hover:text-slate-800'
                            }`}
                    >
                        Übersicht
                    </button>
                    <button
                        onClick={() => setActiveTab('review')}
                        className={`relative z-10 px-6 py-2 rounded-full text-sm font-bold transition-colors duration-300 flex items-center justify-center gap-2 ${activeTab === 'review'
                            ? 'text-white'
                            : 'text-slate-500 hover:text-slate-800'
                            }`}
                    >
                        Überprüfung erforderlich
                        {lowConfidenceItems.length > 0 && (
                            <span className={`px-2 py-0.5 rounded-full text-xs font-bold transition-colors ${activeTab === 'review' ? 'bg-white text-slate-800' : 'bg-slate-100 text-slate-500'}`}>
                                {lowConfidenceItems.length}
                            </span>
                        )}
                    </button>
                </div>
            </div>
            )}

            {/* CONTENT AREA */}
            <div className="min-h-[500px]">
                {/* TAB 1: ALL ANNOTATIONS (Review) */}
                {activeTab === 'detections' && (
                    <div id="review-overview-panel" className="bg-white rounded-xl shadow-lg border border-slate-100 overflow-hidden flex flex-col md:flex-row h-[min(800px,calc(100vh-360px))] min-h-[380px] animate-fade-in-quick">
                        {/* Sidebar (File List) */}
                        <div className="w-full md:w-1/4 min-w-[250px] bg-slate-50 border-r border-slate-200 overflow-y-auto">
                            <div className="p-4 border-b border-slate-200 bg-slate-100 sticky top-0 z-10">
                                <h3 className="font-bold text-slate-700">Klassen / Dokumente</h3>
                            </div>
                            <div className="flex flex-col">
                                {sortedFiles.map(file => {
                                    const isDone = file.status === 'done';
                                    const hasIssues = isDone && (file.result?.content.annotations || []).some(ann => idsToReview.has(ann.id) && !confirmedIds.has(ann.id));
                                    const isSelected = expandedFileId === file.file_id;

                                    return (
                                        <button
                                            key={file.file_id}
                                            onClick={() => setExpandedFileId(file.file_id)}
                                            className={`w-full text-left p-4 border-l-4 transition-all hover:bg-white border-b border-slate-100 ${isSelected
                                                ? 'bg-white border-l-slate-800 shadow-sm z-10'
                                                : 'border-l-transparent text-slate-600'
                                                }`}
                                        >
                                            <div className="flex items-start gap-3">
                                                <div className="mt-1">
                                                    {isDone ? (
                                                        hasIssues ? (
                                                            <i className="fa-solid fa-triangle-exclamation text-violet-600"></i>
                                                        ) : (
                                                            <i className="fa-solid fa-check-circle text-slate-800"></i>
                                                        )
                                                    ) : (
                                                        <i className="fa-solid fa-spinner fa-spin text-blue-500"></i>
                                                    )}
                                                </div>
                                                <div>
                                                    <span className={`block font-medium ${isSelected ? 'text-slate-900' : 'text-slate-700'}`}>
                                                        {file.year ? `Klasse ${file.year}` : 'Dokument'} {file.isHalfYear ? 'Halbjahr' : ''}
                                                        {file.isRepeating && (
                                                            <span className="text-xs font-bold text-slate-700 bg-slate-200 rounded px-1 ml-1">Wdh.</span>
                                                        )}
                                                    </span>
                                                    <span className="text-xs text-gray-500 block truncate max-w-[180px]" title={file.filename}>
                                                        {file.filename}
                                                    </span>
                                                </div>
                                            </div>
                                        </button>
                                    );
                                })}
                            </div>
                        </div>

                        {/* Main Content (Detail View) */}
                        <div className="flex-1 overflow-y-auto bg-white relative">
                            {expandedFileId ? (
                                (() => {
                                    const selectedFile = sortedFiles.find(f => f.file_id === expandedFileId);
                                    if (!selectedFile) return null;
                                    return (
                                        <FileReviewSection
                                            key={selectedFile.file_id}
                                            file={selectedFile}
                                            isExpanded={true}
                                            noHeader={true}
                                            onToggle={() => { }}
                                            onUpdateAnnotation={handleEdit}
                                            onCreateAnnotation={handleCreateAnnotation}
                                            onConfirmAnnotation={(annotationId) => handleConfirm(annotationId, selectedFile.file_id)}
                                            onDeleteAnnotation={onDeleteAnnotation}
                                            confirmedIds={confirmedIds}
                                            onFileSelect={() => { }}
                                        />
                                    );
                                })()
                            ) : (
                                <div className="flex flex-col items-center justify-center h-full text-slate-400 p-8 text-center">
                                    <i className="fa-regular fa-folder-open text-4xl mb-4 opacity-50"></i>
                                    <p>Bitte wählen Sie eine Klasse aus der Liste aus.</p>
                                </div>
                            )}
                        </div>
                    </div>
                )}

                {/* TAB 2: ACTION REQUIRED (Low Confidence) */}
                {activeTab === 'review' && (
                    <div id="review-list-container" className="max-w-3xl mx-auto animate-fade-in-quick">
                        {phase !== 'processing' && lowConfidenceItems.length > 0 ? (
                            <div className="min-h-[600px] flex flex-col">
                                <p className="text-sm text-center text-slate-600 mb-4 max-w-2xl mx-auto">
                                    {reviewMode === 'full'
                                        ? 'Im vollständigen Review werden alle Annotationen überprüft. Die Modellsicherheit ist bei jedem Eintrag angegeben.'
                                        : `Folgende Annotationen sollten überprüft werden: alle mit niedriger Erkennungssicherheit (< ${Math.round(LOW_CONFIDENCE_THRESHOLD * 100)}%), mindestens jedoch die ${PRIORITIZED_MIN_REVIEW_COUNT} unsichersten.`}
                                    {onCreateAnnotation && (
                                        <span className="block mt-1 font-semibold text-slate-700">
                                            Enthält ein Satz mehrere Symptome oder Kompetenzen, markieren Sie einfach den passenden Teil – er wird eine eigene Annotation.
                                        </span>
                                    )}
                                </p>

                                {/* Batch confirm all button */}
                                <div className="flex justify-center mb-6">
                                    <button
                                        onClick={handleConfirmAll}
                                        className="flex items-center gap-2 px-5 py-2 bg-white border border-slate-200 rounded-full text-sm font-semibold text-slate-600 hover:bg-slate-50 hover:border-slate-300 hover:text-slate-800 transition-all shadow-sm hover:shadow"
                                    >
                                        <i className="fa-solid fa-check-double text-xs"></i>
                                        Alle bestätigen ({lowConfidenceItems.length})
                                    </button>
                                </div>

                                <div className="flex-1 flex items-start justify-center relative">
                                    {/* Left Navigation Button */}
                                    <button
                                        onClick={() => changeGroup(currentReviewIndex - 1)}
                                        disabled={currentReviewIndex === 0}
                                        className={`absolute -left-28 top-1/2 -translate-y-1/2 z-20 px-4 py-8 rounded-lg transition-all ${currentReviewIndex === 0 ? 'opacity-0 pointer-events-none' : 'text-slate-400 hover:text-slate-800 hover:bg-slate-100/50'}`}
                                        aria-label="Zurück"
                                    >
                                        <div className="flex flex-col items-center gap-2">
                                            <i className="fa-solid fa-chevron-left text-2xl"></i>
                                            <span className="text-sm font-bold">Zurück</span>
                                        </div>
                                    </button>

                                    {/* Content Area with Slide Animation */}
                                    <div className="w-full max-w-3xl mx-auto px-12 overflow-hidden">
                                        <div
                                            key={currentReviewIndex}
                                            className={`transition-all duration-300 ${animatingGroup ? 'opacity-0' : 'opacity-100'} ${!animatingGroup ? (slideDirection === 'right' ? 'animate-slide-in-right' : 'animate-slide-in-left') : ''}`}
                                        >
                                            {reviewGroups[currentReviewIndex] && (
                                                <div className="space-y-4">
                                                    <div className="text-center mb-6">
                                                        <span className="text-sm font-bold text-slate-700 uppercase tracking-widest bg-white px-6 py-2 rounded-full shadow-sm border border-slate-200 inline-block">
                                                            {reviewGroups[currentReviewIndex].fileYear ? `Klasse ${reviewGroups[currentReviewIndex].fileYear}` : 'Allgemein'} {reviewGroups[currentReviewIndex].isHalfYear ? '(Halbjahr)' : ''}
                                                        </span>
                                                    </div>

                                                    {reviewGroups[currentReviewIndex].items.map(item => (
                                                        <div key={item.id} id={`review-item-${item.id}`}>
                                                            <ReviewItem
                                                                item={item}
                                                                fullText={fullTextByFile.get(item.fileId)}
                                                                onConfirm={() => handleConfirm(item.id)}
                                                                onEdit={(update) => handleEdit(item.fileId, item.id, update)}
                                                                onCreateAnnotation={handleCreateAnnotation && ((annotation) => handleCreateAnnotation(item.fileId, annotation))}
                                                            />
                                                        </div>
                                                    ))}

                                                    {/* Confirm group button */}
                                                    <div className="flex justify-center pt-2">
                                                        <button
                                                            onClick={() => handleConfirmGroup(currentReviewIndex)}
                                                            className="flex items-center gap-2 px-4 py-2 bg-slate-100 hover:bg-slate-200 rounded-lg text-sm font-medium text-slate-600 hover:text-slate-800 transition-all"
                                                        >
                                                            <i className="fa-solid fa-check-double text-xs"></i>
                                                            Gruppe bestätigen ({reviewGroups[currentReviewIndex]?.items.length || 0})
                                                        </button>
                                                    </div>
                                                </div>
                                            )}
                                        </div>
                                    </div>

                                    {/* Right Navigation Button */}
                                    <button
                                        onClick={() => changeGroup(currentReviewIndex + 1)}
                                        disabled={currentReviewIndex === reviewGroups.length - 1}
                                        className={`absolute -right-28 top-1/2 -translate-y-1/2 z-20 px-4 py-8 rounded-lg transition-all ${currentReviewIndex === reviewGroups.length - 1 ? 'opacity-0 pointer-events-none' : 'text-slate-400 hover:text-slate-800 hover:bg-slate-100/50'}`}
                                        aria-label="Weiter"
                                    >
                                        <div className="flex flex-col items-center gap-2">
                                            <i className="fa-solid fa-chevron-right text-2xl"></i>
                                            <span className="text-sm font-bold">Weiter</span>
                                        </div>
                                    </button>
                                </div>
                            </div>
                        ) : (
                            <div className={`rounded-xl overflow-hidden shadow-sm text-center border ${isProcessing ? 'bg-slate-50 border-slate-200' : 'bg-white border-slate-200 p-6'}`}>
                                {isProcessing ? (
                                    <TenorZebraGif />
                                ) : (
                                    <div className="mb-3">
                                        <i className="fa-solid fa-check-circle text-4xl text-slate-800"></i>
                                    </div>
                                )}

                                <div className={isProcessing ? "px-6 pb-8" : ""}>
                                    <h3 className={`text-lg font-bold mb-2 text-slate-800`}>
                                        {isProcessing ? 'Suche nach Annotationen...' : 'Alles erledigt!'}
                                    </h3>
                                    <p className={'text-slate-600'}>
                                        {isProcessing
                                            ? 'Suche nach Kompetenzen, Symptomen und irrelevanten Passagen in den hochgeladenen Dokumenten'
                                            : 'Keine unsicheren Annotationen gefunden. Sie können die Ergebnisse in der Übersicht überprüfen.'}
                                    </p>
                                </div>
                            </div>
                        )}
                    </div>
                )}
            </div>

            {/* FOOTER ACTIONS - nur im Review-Modus, nicht während der Analyse */}
            {phase !== 'processing' && (
            <div className="fixed bottom-0 left-0 w-full bg-white border-t p-4 shadow-lg z-50 flex justify-between items-center px-10">
                <div className="text-sm text-gray-500">
                    {!isReadyToFinish && (
                        <span>
                            <i className="fa-solid fa-info-circle mr-1"></i>
                            Bitte warten Sie auf den Abschluss aller Dateien und überprüfen Sie unsichere Einträge.
                            {onShowHelp && (
                                <button onClick={() => onShowHelp()} className="ml-4 text-blue-600 font-semibold hover:underline text-sm">
                                    Nutzungsanleitung
                                </button>
                            )}
                        </span>
                    )}
                </div>
                <button
                    onClick={onConfirmReview}
                    disabled={!isReadyToFinish}
                    className={`px-8 py-3 rounded-full font-bold shadow-lg transition transform active:scale-95 flex items-center 
                ${isReadyToFinish
                            ? 'bg-slate-800 hover:bg-slate-900 text-white'
                            : 'bg-gray-300 text-gray-500 cursor-not-allowed'}`}
                >
                    Ergebnisse anzeigen <i className="fa-solid fa-arrow-right ml-2"></i>
                </button>
            </div>
            )}

            {createdNotice && (
                <div className="fixed bottom-24 left-1/2 -translate-x-1/2 z-50 flex max-w-[90vw] items-center gap-2 rounded-full bg-slate-800 px-5 py-2.5 text-sm text-white shadow-lg">
                    <i className="fa-solid fa-check text-xs"></i>
                    <span className="truncate">
                        Eigene Annotation gespeichert: „{createdNotice.text_segment}" · {getCategoryLabel(createdNotice.category)}
                        {createdNotice.subcategory !== '-' && ` · ${createdNotice.subcategory}`}
                        {createdNotice.type === ValenceType.SYMPTOM && ` · ${createdNotice.severity >= 2 ? 'Klinisch' : 'Subklinisch'}`}
                    </span>
                </div>
            )}

            {/* Spacer for fixed footer */}
            <div className="h-24"></div>
        </div >
    );
}