import { useState } from 'react';
import { Annotation, AnnotationUpdate, AnalysisCategory, ValenceType } from '../../../../types';
import { getCategoryLabel } from '../../../../utils/categoryLabel';
import { confidenceExplanation } from '../../../../utils/modelConfidence';
import { confidenceLevel } from '../../../../utils/annotationColors';
import { SYMPTOM_SUBTYPES, COMPETENCE_SUBTYPES, primarySubtype } from '../../../../utils/annotationSubtypes';
import { Tag, Layers, ShieldCheck, AlertTriangle, Pencil, X, Check, Undo2, Trash2 } from 'lucide-react';

interface AnnotationDetailsProps {
    annotation: Annotation | null;
    position?: number;
    total?: number;
    onSave?: (update: AnnotationUpdate) => void;
    onDelete?: () => Promise<void>;
}

// --- Helpers ---

function getSeverityLabel(severity: number): string {
    if (severity === 0) return 'Keine';
    if (severity === 1) return 'Subklinisch';
    return 'Klinisch';
}

function getSeverityColor(severity: number): string {
    if (severity === 0) return 'text-slate-500';
    if (severity === 1) return 'text-amber-600';
    return 'text-red-600';
}

function getTypeLabel(type: string): string {
    if (type === 'competence') return 'Kompetenz';
    if (type === 'symptom') return 'Symptom';
    return 'Kein Symptom/Kompetenz';
}

function getTypeColor(type: string): string {
    if (type === 'competence') return 'annotation-type-competence';
    if (type === 'symptom') return 'annotation-type-symptom';
    return 'annotation-type-irrelevant';
}

// Neutral, damit die Modellsicherheit nicht mit der Ampel der Ausprägung verwechselt wird
function getConfidenceColor(conf: number): string {
    return { high: 'text-slate-800', medium: 'text-slate-600', low: 'text-slate-500' }[confidenceLevel(conf)];
}

/** Parse "Label (XX%)" → { label, confidence } */
/**
 * The model stores subtypes as "Hyperaktivität (0.80) | Impulsivität (0.55)" (older sessions: "(80%)").
 * Returns the readable labels and the score of the first (most likely) one.
 */
function parseSubtypeConfidence(subcategory: string): { label: string; confidence: number | null } {
    const parts = subcategory.split('|').map(part => part.trim().match(/^(.+?)\s*\((\d+(?:[.,]\d+)?)(%?)\)$/));
    if (parts.length === 0 || parts.some(match => !match)) return { label: subcategory, confidence: null };
    const [first] = parts as RegExpMatchArray[];
    const score = parseFloat(first[2].replace(',', '.'));
    return {
        label: (parts as RegExpMatchArray[]).map(match => match[1].trim()).join(' · '),
        confidence: first[3] === '%' || score > 1 ? score / 100 : score,
    };
}

// --- Component ---

export default function AnnotationDetails({ annotation, position, total, onSave, onDelete }: AnnotationDetailsProps) {
    const [isEditing, setIsEditing] = useState(false);
    const [editCategory, setEditCategory] = useState<AnalysisCategory>(AnalysisCategory.IRRELEVANT);
    const [editSubcategory, setEditSubcategory] = useState('');
    const [editSeverity, setEditSeverity] = useState(0);
    const [confirmDelete, setConfirmDelete] = useState(false);
    const [deleteError, setDeleteError] = useState<string | null>(null);

    // Close edit mode when annotation changes
    const [lastAnnId, setLastAnnId] = useState<string | null>(null);
    if (annotation && annotation.id !== lastAnnId) {
        setLastAnnId(annotation.id);
        if (isEditing) setIsEditing(false);
        setConfirmDelete(false);
        setDeleteError(null);
    }

    if (!annotation) {
        return (
            <div className="annotation-details-panel">
                <div className="annotation-details-empty">
                    <i className="fa-regular fa-hand-pointer text-3xl text-slate-300 mb-3"></i>
                    <p className="text-sm text-slate-400">
                        Klicken Sie auf eine markierte Textstelle, um Details anzuzeigen.
                    </p>
                </div>
            </div>
        );
    }

    const startEditing = () => {
        setEditCategory(annotation.category);
        setEditSubcategory(primarySubtype(
            annotation.subcategory,
            annotation.category === AnalysisCategory.COMPETENCE ? COMPETENCE_SUBTYPES : SYMPTOM_SUBTYPES
        ));
        setEditSeverity(annotation.severity);
        setIsEditing(true);
    };

    const handleDelete = async () => {
        if (!onDelete) return;
        if (!confirmDelete) {
            setConfirmDelete(true);
            return;
        }
        try {
            await onDelete();
        } catch (e) {
            setDeleteError(e instanceof Error ? e.message : 'Die Annotation konnte nicht entfernt werden.');
            setConfirmDelete(false);
        }
    };

    const handleSave = () => {
        if (!onSave) return;

        let newType = annotation.type;
        let newSeverity = editSeverity;

        if (editCategory === AnalysisCategory.COMPETENCE) {
            newType = ValenceType.COMPETENCE;
            newSeverity = 1;
        } else if (editCategory === AnalysisCategory.IRRELEVANT) {
            newType = ValenceType.IRRELEVANT;
            newSeverity = 0;
        } else {
            newType = ValenceType.SYMPTOM;
        }

        onSave({
            category: editCategory,
            subcategory: editSubcategory,
            severity: newSeverity,
            type: newType,
        });
        setIsEditing(false);
    };

    const activeSubtypes = editCategory === AnalysisCategory.COMPETENCE
        ? COMPETENCE_SUBTYPES
        : SYMPTOM_SUBTYPES;

    // Auto-fix subcategory if switching category
    const isSubtypeValid = [AnalysisCategory.SYMPTOM, AnalysisCategory.COMPETENCE].includes(editCategory);
    if (isEditing && isSubtypeValid && !activeSubtypes.includes(editSubcategory)) {
        setEditSubcategory(activeSubtypes[0]);
    }

    const confidencePercent = (annotation.confidence * 100).toFixed(0);
    const subtypeParsed = parseSubtypeConfidence(annotation.subcategory || '–');
    const subtypeConfidencePercent = subtypeParsed.confidence !== null ? (subtypeParsed.confidence * 100).toFixed(0) : null;

    // Original prediction info (shown when manually corrected). The backend sends null, not
    // undefined, for annotations created from a text selection — they have no model prediction.
    const hasOriginal = annotation.is_manual_correction && annotation.original_type != null;

    return (
        <div className="annotation-details-panel">
            <div className="flex justify-between items-center mb-4">
                <h3 className="annotation-details-title" style={{ margin: 0 }}>Annotation Details</h3>
                {position !== undefined && total !== undefined && (
                    <span className="text-xs font-mono text-slate-400">{position} / {total}</span>
                )}
            </div>

            {/* Text segment */}
            <div className="annotation-details-quote">
                "{annotation.text_segment}"
            </div>

            {/* --- EDIT MODE --- */}
            {isEditing ? (
                <div className="space-y-3 mt-3">
                    {/* Category */}
                    <div>
                        <label className="block text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1">Kategorie</label>
                        <select
                            value={editCategory}
                            onChange={(e) => setEditCategory(e.target.value as AnalysisCategory)}
                            className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-200 focus:border-blue-400"
                        >
                            <option value={AnalysisCategory.IRRELEVANT}>{getCategoryLabel(AnalysisCategory.IRRELEVANT)}</option>
                            <option value={AnalysisCategory.COMPETENCE}>{getCategoryLabel(AnalysisCategory.COMPETENCE)}</option>
                            <option value={AnalysisCategory.SYMPTOM}>{getCategoryLabel(AnalysisCategory.SYMPTOM)}</option>
                        </select>
                    </div>

                    {/* Subcategory */}
                    {isSubtypeValid && (
                        <div>
                            <label className="block text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1">Subtyp</label>
                            <select
                                value={editSubcategory}
                                onChange={(e) => setEditSubcategory(e.target.value)}
                                className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-200 focus:border-blue-400"
                            >
                                {activeSubtypes.map(sub => (
                                    <option key={sub} value={sub}>{sub}</option>
                                ))}
                            </select>
                        </div>
                    )}

                    {/* Severity (only for Symptom) */}
                    {editCategory === AnalysisCategory.SYMPTOM && (
                        <div>
                            <label className="block text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1">Schweregrad</label>
                            <select
                                value={editSeverity}
                                onChange={(e) => setEditSeverity(parseInt(e.target.value))}
                                className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-200 focus:border-blue-400"
                            >
                                <option value={2}>Klinisch auffällig (2)</option>
                                <option value={1}>Subklinisch / Leicht (1)</option>
                                <option value={0}>Nicht vorhanden (0)</option>
                            </select>
                        </div>
                    )}

                    {/* Action buttons */}
                    <div className="flex gap-2 pt-1">
                        <button
                            onClick={() => setIsEditing(false)}
                            className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 bg-slate-100 hover:bg-slate-200 rounded-lg text-sm text-slate-600 transition-colors"
                        >
                            <X size={14} /> Abbrechen
                        </button>
                        <button
                            onClick={handleSave}
                            className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 bg-slate-800 hover:bg-slate-900 text-white rounded-lg text-sm font-medium transition-colors"
                        >
                            <Check size={14} /> Speichern
                        </button>
                    </div>
                </div>
            ) : (
                /* --- VIEW MODE --- */
                <>
                    {/* Type badge */}
                    <div className={`annotation-type-badge ${getTypeColor(annotation.type)}`}>
                        {getTypeLabel(annotation.type)}
                    </div>

                    {/* Info rows */}
                    <div className="annotation-info-list">
                        <div className="annotation-info-row">
                            <span className="annotation-info-label">
                                <Tag size={14} /> Kategorie
                            </span>
                            <span className="annotation-info-value">
                                {getCategoryLabel(annotation.category)}
                            </span>
                        </div>

                        <div className="annotation-info-row">
                            <span className="annotation-info-label">
                                <Layers size={14} /> Subtyp
                            </span>
                            <span className="annotation-info-value">
                                {subtypeParsed.label || '–'}
                            </span>
                        </div>

                        {/* Only symptoms are graded — a competence is either present or not */}
                        {annotation.type === ValenceType.SYMPTOM && (
                            <div className="annotation-info-row">
                                <span className="annotation-info-label">
                                    <AlertTriangle size={14} /> Schweregrad
                                </span>
                                <span className={`annotation-info-value font-semibold ${getSeverityColor(annotation.severity)}`}>
                                    {getSeverityLabel(annotation.severity)} ({annotation.severity})
                                </span>
                            </div>
                        )}

                        <div className="annotation-info-row">
                            <span className="annotation-info-label">
                                <ShieldCheck size={14} /> Manuell korrigiert
                            </span>
                            <span className="annotation-info-value">
                                {annotation.is_manual_correction ? 'Ja' : 'Nein'}
                            </span>
                        </div>
                    </div>

                    {/* Original model prediction (shown when manually corrected) */}
                    {hasOriginal && (
                        <div className="mt-3 p-2.5 bg-slate-50 border border-slate-200 rounded-lg">
                            <div className="flex items-center gap-1.5 text-[10px] font-bold text-slate-600 uppercase tracking-wider mb-1.5">
                                <Undo2 size={11} /> Modell-Erkennung (Original)
                            </div>
                            <div className="text-xs text-slate-700 space-y-0.5">
                                <div>
                                    <span className="text-slate-500">Typ:</span>{' '}
                                    {getTypeLabel(annotation.original_type!)}
                                </div>
                                <div>
                                    <span className="text-slate-500">Kategorie:</span>{' '}
                                    {getCategoryLabel(annotation.original_category!)}
                                </div>
                                {annotation.original_subcategory && annotation.original_subcategory !== '-' && (
                                    <div>
                                        <span className="text-slate-500">Subtyp:</span>{' '}
                                        {parseSubtypeConfidence(annotation.original_subcategory).label}
                                    </div>
                                )}
                                {annotation.original_type === ValenceType.SYMPTOM && (
                                    <div>
                                        <span className="text-slate-500">Schweregrad:</span>{' '}
                                        {getSeverityLabel(annotation.original_severity!)} ({annotation.original_severity})
                                    </div>
                                )}
                            </div>
                            {onSave && (
                                <button
                                    onClick={() => onSave({
                                        category: annotation.original_category!,
                                        subcategory: annotation.original_subcategory || undefined,
                                        severity: annotation.original_severity!,
                                        type: annotation.original_type!,
                                    })}
                                    className="w-full mt-2 flex items-center justify-center gap-1.5 px-3 py-1.5 bg-white hover:bg-slate-100 border border-slate-300 rounded-lg text-xs font-semibold text-slate-700 transition-colors"
                                >
                                    <Undo2 size={12} /> Zurücksetzen
                                </button>
                            )}
                        </div>
                    )}

                    {/* Subtyp Konfidenz bar */}
                    {subtypeParsed.confidence !== null && (
                        <div className="annotation-confidence-bar-wrap">
                            <div className="annotation-confidence-bar-label">
                                <span>Subtyp Konfidenz</span>
                                <span className={getConfidenceColor(subtypeParsed.confidence)}>{subtypeConfidencePercent}%</span>
                            </div>
                            <div className="annotation-confidence-bar-bg">
                                <div
                                    className={`annotation-confidence-bar-fill level-${confidenceLevel(subtypeParsed.confidence)}`}
                                    style={{ width: `${subtypeParsed.confidence * 100}%` }}
                                />
                            </div>
                        </div>
                    )}

                    {/* Annotations Konfidenz bar */}
                    <div className="annotation-confidence-bar-wrap" title={confidenceExplanation(annotation)}>
                        <div className="annotation-confidence-bar-label">
                            <span>Annotations Konfidenz</span>
                            <span className={getConfidenceColor(annotation.confidence)}>{confidencePercent}%</span>
                        </div>
                        <div className="annotation-confidence-bar-bg">
                            <div
                                className={`annotation-confidence-bar-fill level-${confidenceLevel(annotation.confidence)}`}
                                style={{ width: `${annotation.confidence * 100}%` }}
                            />
                        </div>
                    </div>

                    {/* Position info */}
                    <div className="annotation-position-info">
                        Zeichenposition: {annotation.start_offset} – {annotation.end_offset}
                    </div>

                    {/* Edit button */}
                    {onSave && (
                        <button
                            onClick={startEditing}
                            className="w-full mt-3 flex items-center justify-center gap-2 px-4 py-2.5 bg-slate-800 hover:bg-slate-900 text-white rounded-lg text-sm font-semibold transition-all shadow-sm hover:shadow-md"
                        >
                            <Pencil size={14} /> Annotation bearbeiten
                        </button>
                    )}
                    {onDelete && (
                        <button
                            onClick={handleDelete}
                            className={`w-full mt-2 flex items-center justify-center gap-2 px-4 py-2 rounded-lg text-sm border transition-colors ${confirmDelete
                                ? 'border-slate-500 bg-slate-100 font-semibold text-slate-800'
                                : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'}`}
                        >
                            <Trash2 size={14} /> {confirmDelete ? 'Wirklich entfernen?' : 'Annotation entfernen'}
                        </button>
                    )}
                    {deleteError && <p className="mt-2 text-xs text-red-600">{deleteError}</p>}
                </>
            )}
        </div>
    );
}
