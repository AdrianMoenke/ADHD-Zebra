import { useCallback, useRef, useState } from "react";
import { LOW_CONFIDENCE_THRESHOLD, AnalysisFile, Annotation, AnnotationCreate, AnnotationUpdate } from "../../types";
import { getCategoryLabel } from "../../utils/categoryLabel";
import { buildAnnotationSlices, pickPrimaryAnnotation } from "../../utils/annotationSlices";
import { annotationHighlightClasses, REVIEW_NEEDED_ICON, REVIEW_NEEDED_RING } from "../../utils/annotationColors";
import { useTextSelection } from "../../hooks/useTextSelection";
import AnnotationPopover from "../AnnotationPopover";
import CreateAnnotationPopover from "../CreateAnnotationPopover";

function editHint(ann: Annotation): string {
    if (ann.is_manual_correction && ann.original_type == null) return 'Eigene Annotation';
    return `Modellsicherheit ${Math.round(ann.confidence * 100)} %${ann.is_manual_correction ? ' · manuell bearbeitet' : ''}`;
}

export default function FileReviewSection({
    file,
    isExpanded,
    onToggle,
    onUpdateAnnotation,
    onCreateAnnotation,
    onConfirmAnnotation,
    onDeleteAnnotation,
    confirmedIds,
    onFileSelect,
    noHeader
}: {
    file: AnalysisFile,
    isExpanded: boolean,
    onToggle: () => void,
    onUpdateAnnotation: (fileId: string, annotationId: string, update: AnnotationUpdate) => Promise<void>;
    onCreateAnnotation?: (fileId: string, annotation: AnnotationCreate) => Promise<Annotation>;
    onConfirmAnnotation?: (annotationId: string) => void;
    onDeleteAnnotation?: (fileId: string, annotationId: string) => Promise<void>;
    confirmedIds: Set<string>;
    onFileSelect: (fileId: string) => void;
    noHeader?: boolean;
}) {
    const isDone = file.status === 'done';

    // Filter annotations for the text view logic
    const fullText = file.result?.content.full_text || "";
    const annotations = file.result?.content.annotations || [];

    // Freely marked passages become annotations of their own
    const textBoxRef = useRef<HTMLDivElement>(null);
    const { selection, getAnchorRect, clear: closePopover, cancel: cancelPopover } =
        useTextSelection(textBoxRef, fullText, !!onCreateAnnotation && isExpanded && isDone);

    const handleCreateAnnotation = async (annotation: AnnotationCreate) => {
        if (!onCreateAnnotation) return;
        await onCreateAnnotation(file.file_id, annotation);
        cancelPopover();
    };

    // Clicking a marked sentence edits it right there
    const [editing, setEditing] = useState<{ annotation: Annotation; anchor: HTMLElement } | null>(null);
    const closeEditing = useCallback(() => setEditing(null), []);
    const getEditAnchorRect = useCallback(() => editing?.anchor.getBoundingClientRect() ?? new DOMRect(), [editing]);

    const renderAnnotatedText = () => {
        if (!fullText) return <p className="text-gray-600 italic">Kein Text verfügbar.</p>;

        const slices = buildAnnotationSlices(fullText.length, annotations);
        const elements = slices.map((slice) => {
            // data-slice-start maps a text selection back to offsets in full_text
            const sliceText = (
                <span key={`text-${slice.start}-${slice.end}`} data-slice-start={slice.start}>
                    {fullText.substring(slice.start, slice.end)}
                </span>
            );
            if (slice.annotations.length === 0) return sliceText;
            const needsReview = slice.annotations.filter(
                annotation =>
                    annotation.confidence < LOW_CONFIDENCE_THRESHOLD
                    && !confirmedIds.has(annotation.id)
            );
            const ann = pickPrimaryAnnotation(
                needsReview.length > 0 ? needsReview : slice.annotations
            );

            // Check if review is needed
            const isReviewNeeded = needsReview.length > 0;
            const isBeingEdited = !!editing && slice.annotations.some(item => item.id === editing.annotation.id);

            // Review-Hinweis violett, damit er weder mit Symptom-Orange noch mit Kompetenz-Blau kollidiert
            const colorClass = annotationHighlightClasses(ann)
                + (isBeingEdited ? " ring-2 ring-slate-700 ring-offset-1" : isReviewNeeded ? ` ${REVIEW_NEEDED_RING}` : "");

            const tooltip = slice.annotations.map(item =>
                `Kategorie: ${getCategoryLabel(item.category)}\n`
                + `Subtyp: ${item.subcategory}\n`
                + `Sicherheit: ${(item.confidence * 100).toFixed(0)}%`
            ).join('\n\n') + (isReviewNeeded ? '\n⚠️ Überprüfung erforderlich' : '');

            return (
                <span
                    key={`ann-${slice.start}-${slice.end}`}
                    data-annotation-ids={slice.annotations.map(item => item.id).join(' ')}
                    className={`cursor-pointer px-1 mx-0.5 rounded border-b-2 transition-all hover:brightness-95 ${colorClass}`}
                    title={tooltip}
                    onClick={(e) => {
                        e.stopPropagation();
                        // Text was dragged over, not clicked: the create popover takes over
                        if (window.getSelection()?.isCollapsed === false) return;
                        setEditing({ annotation: ann, anchor: e.currentTarget });
                    }}
                >
                    {isReviewNeeded && <i className={`fa-solid fa-triangle-exclamation ${REVIEW_NEEDED_ICON} mr-1 text-xs`}></i>}
                    {sliceText}
                </span>
            );
        });

        return (
            <div ref={textBoxRef} data-annotated-text className="whitespace-pre-line leading-loose text-justify font-serif text-slate-700">
                {elements}
            </div>
        );
    };

    return (
        <div className="bg-white h-full relative">
            {!noHeader && (
                <button onClick={() => {
                    onToggle();
                    onFileSelect(file.file_id);
                }} className="w-full flex justify-between items-center p-4 hover:bg-slate-50 transition text-left">
                    <div className="flex items-center gap-3">
                        {isDone ? (
                            // Check for unresolved annotations locally
                            annotations.some(ann => ann.confidence < LOW_CONFIDENCE_THRESHOLD && !confirmedIds.has(ann.id)) ? (
                                <i className={`fa-solid fa-triangle-exclamation ${REVIEW_NEEDED_ICON}`} title="Überprüfung erforderlich"></i>
                            ) : (
                                <i className="fa-solid fa-check-circle text-slate-800"></i>
                            )
                        ) : (
                            <i className="fa-solid fa-spinner fa-spin text-blue-500"></i>
                        )}
                        <span className="font-medium text-slate-700">
                            {file.year ? `Klasse ${file.year}` : ''} {file.isHalfYear ? 'Halbjahr' : ''}
                        </span>
                        <span className="text-xs text-gray-600">
                            {file.filename}
                        </span>
                    </div>
                    <i className={`fa-solid fa-chevron-down transition-transform ${isExpanded ? 'rotate-180' : ''}`}></i>
                </button>
            )}

            {isExpanded && isDone && file.result && (
                <div className={`${noHeader ? 'h-full flex flex-col' : 'p-6 bg-slate-50 border-t border-slate-100'}`} onClick={e => e.stopPropagation()}>
                    <div className={`bg-white ${noHeader ? 'flex-1 overflow-y-auto p-8' : 'p-6 rounded-lg shadow-sm border border-slate-200'}`}>
                        {noHeader && (
                            <div className="border-b pb-4 mb-6">
                                <div className="bg-slate-50 border border-slate-200 rounded-lg p-4 mb-6 flex items-start gap-3">
                                    <div className="bg-white border border-slate-200 p-2 rounded-full text-slate-500 shadow-sm">
                                        <i className="fa-solid fa-mouse-pointer"></i>
                                    </div>
                                    <div>
                                        <h4 className="text-sm font-bold text-slate-700">Bearbeitungsmodus</h4>
                                        <p className="text-sm text-slate-600 mt-0.5">
                                            Klicken Sie auf einen markierten Satz, um ihn direkt hier umzuklassifizieren, zu bestätigen{onDeleteAnnotation && ' oder zu entfernen'}.
                                            {onCreateAnnotation && ' Oder markieren Sie einen beliebigen Textteil – z. B. einen Teil eines Satzes –, um ihn als eigene Annotation einzuordnen.'}
                                        </p>
                                    </div>
                                </div>
                                <h2 className="text-2xl font-bold text-slate-800 flex items-center gap-3">
                                    {file.year ? `Klasse ${file.year}` : ''}
                                    {file.isHalfYear && <span className="bg-slate-100 text-slate-600 text-sm px-2 py-1 rounded">Halbjahr</span>}
                                </h2>
                                <p className="text-slate-500 text-sm mt-1">{file.filename}</p>
                            </div>
                        )}
                        {!noHeader && (
                            <p className="text-xs text-gray-600 uppercase font-bold mb-4 tracking-wider">
                                Volltext-Ansicht (Klicken zum Bearbeiten{onCreateAnnotation ? ', Markieren für eigene Annotation' : ''})
                            </p>
                        )}
                        {renderAnnotatedText()}
                    </div>
                </div>
            )}

            {editing && (
                <AnnotationPopover
                    key={editing.annotation.id}
                    title="Annotation bearbeiten"
                    quote={editing.annotation.text_segment}
                    getAnchorRect={getEditAnchorRect}
                    initial={editing.annotation}
                    submitLabel="Speichern"
                    hint={editHint(editing.annotation)}
                    onSubmit={async labels => {
                        await onUpdateAnnotation(file.file_id, editing.annotation.id, labels);
                        closeEditing();
                    }}
                    onConfirm={onConfirmAnnotation && !confirmedIds.has(editing.annotation.id) ? () => {
                        onConfirmAnnotation(editing.annotation.id);
                        closeEditing();
                    } : undefined}
                    onDelete={onDeleteAnnotation ? async () => {
                        await onDeleteAnnotation(file.file_id, editing.annotation.id);
                        closeEditing();
                    } : undefined}
                    onDismiss={closeEditing}
                    onCancel={closeEditing}
                />
            )}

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
    )
}
