import { useRef, useState } from "react";

import { AnalysisCategory, Annotation, AnnotationCreate, AnnotationUpdate, ValenceType } from "../../types";
import { getCategoryLabel } from "../../utils/categoryLabel";
import { confidenceBadgeClasses, severityBadgeClasses } from "../../utils/annotationColors";
import { confidenceExplanation } from "../../utils/modelConfidence";
import { useTextSelection } from "../../hooks/useTextSelection";

import AnnotationEdit from "./AnnotationEdit";
import CreateAnnotationPopover from "../CreateAnnotationPopover";

export default function ReviewItem({ item, fullText, onConfirm, onEdit, onCreateAnnotation }: {
    item: Annotation & { filename: string },
    /** Full report text — marking part of the sentence needs its position in there */
    fullText?: string,
    onConfirm: () => void,
    onEdit: (u: AnnotationUpdate) => void,
    onCreateAnnotation?: (annotation: AnnotationCreate) => Promise<unknown>,
}) {
    const [isEditing, setIsEditing] = useState(false);

    // A marked part of the sentence becomes an annotation of its own
    const segmentStart = fullText ? fullText.indexOf(item.text_segment, item.start_offset) : -1;
    const canMark = !!onCreateAnnotation && segmentStart >= 0 && segmentStart + item.text_segment.length <= item.end_offset;
    const textRef = useRef<HTMLParagraphElement>(null);
    const { selection, getAnchorRect, clear: closePopover, cancel: cancelPopover } = useTextSelection(textRef, fullText, canMark);

    const handleCreateAnnotation = async (annotation: AnnotationCreate) => {
        if (!onCreateAnnotation) return;
        await onCreateAnnotation(annotation);
        cancelPopover();
    };

    if (isEditing) {
        return (
            <AnnotationEdit
                item={item}
                onSave={(update) => {
                    onEdit(update);
                    setIsEditing(false);
                }}
                onCancel={() => setIsEditing(false)}
            />
        );
    }

    const isIrrelevant = item.category === AnalysisCategory.IRRELEVANT;
    const categoryClasses = item.category === AnalysisCategory.COMPETENCE
        ? 'bg-blue-50 border-blue-400'
        : isIrrelevant
            ? 'bg-slate-100 border-slate-400'
            : 'bg-orange-50 border-orange-400';
    const confidenceClasses = confidenceBadgeClasses(item.confidence);

    return (
        <div className={`${categoryClasses} p-5 rounded-lg border-l-4 shadow-sm flex flex-col gap-4`}>
            {/* Content Section */}
            <div>
                <div className="flex flex-wrap items-center gap-2 mb-3">
                    <span className="text-xs text-slate-500 font-mono bg-slate-100 px-2 py-0.5 rounded">{item.filename}</span>
                    <span title={confidenceExplanation(item)} className={`text-xs font-bold px-2 py-0.5 rounded border flex items-center gap-1.5 ${confidenceClasses}`}>
                        <i className="fa-solid fa-shield-halved text-[10px]"></i>
                        {Math.round(item.confidence * 100)}% Sicherheit
                    </span>
                </div>

                <p ref={textRef} data-annotated-text className="font-medium text-slate-800 text-base leading-relaxed mb-3">
                    "{canMark ? <span data-slice-start={segmentStart}>{item.text_segment}</span> : item.text_segment}"
                </p>

                <div className="flex flex-wrap gap-2 text-xs">
                    <span className="bg-slate-50 text-slate-600 px-2 pl-2.5 py-1 rounded border border-slate-100 font-medium">
                        Kat: <span className="text-slate-800">{getCategoryLabel(item.category)}</span>
                    </span>
                    {item.subcategory !== "-" && (
                        <span className="bg-slate-50 text-slate-600 px-2 pl-2.5 py-1 rounded border border-slate-100 font-medium">
                            Typ: <span className="text-slate-800">{item.subcategory}</span>
                        </span>
                    )}
                    {![AnalysisCategory.COMPETENCE, AnalysisCategory.IRRELEVANT].includes(item.category) && (
                        <span className={`px-2 py-1 rounded border font-medium ${severityBadgeClasses(item.severity)}`}>
                            {item.severity === 2 ? "Klinisch" : "Subklinisch"}
                        </span>
                    )}
                </div>
            </div>

            {/* Action Buttons - Grid Layout for consistency */}
            <div className={`grid ${isIrrelevant ? 'grid-cols-2' : 'grid-cols-3'} gap-2 w-full pt-3 mt-1 border-t border-slate-200`}>
                <button
                    onClick={() => setIsEditing(true)}
                    className="flex items-center justify-center px-3 py-2 text-sm bg-white hover:bg-slate-50 text-slate-600 border border-slate-200 rounded transition-colors"
                >
                    <i className="fa-solid fa-pen mr-2 text-xs"></i> Ändern
                </button>

                {!isIrrelevant && (
                    <button
                        onClick={() => {
                            // "Kein Symptom/Kompetenz" logic: Update category and confirm
                            onEdit({
                                category: AnalysisCategory.IRRELEVANT,
                                type: ValenceType.IRRELEVANT,
                                severity: 0,
                                subcategory: '-'
                            });
                        }}
                        className="flex items-center justify-center px-3 py-2 text-sm bg-white hover:bg-slate-100 text-slate-600 border border-slate-300 rounded transition-colors"
                    >
                        <i className="fa-solid fa-ban mr-2 text-xs"></i> Kein Symptom/Kompetenz
                    </button>
                )}

                <button
                    onClick={onConfirm}
                    className="flex items-center justify-center px-3 py-2 text-sm bg-white hover:bg-slate-50 text-slate-600 border border-slate-200 rounded transition-colors"
                >
                    <i className="fa-solid fa-check mr-2 text-xs"></i> {isIrrelevant ? "Kein Symptom/Kompetenz bestätigen" : "Bestätigen"}
                </button>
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
    )
}