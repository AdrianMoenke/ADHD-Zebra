import { useEffect, useRef, useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { AnalysisCategory, ValenceType } from '../types';
import { SYMPTOM_SUBTYPES, COMPETENCE_SUBTYPES, primarySubtype } from '../utils/annotationSubtypes';

const POPOVER_WIDTH = 320; // w-80
const POPOVER_MIN_SPACE = 360;

/** Fixed position below the anchor text; flips above it near the bottom of the viewport. */
function popoverPlacement(rect: DOMRect): CSSProperties {
    const left = Math.min(
        Math.max(8, rect.left + rect.width / 2 - POPOVER_WIDTH / 2),
        window.innerWidth - POPOVER_WIDTH - 8
    );
    const spaceBelow = window.innerHeight - rect.bottom;
    if (spaceBelow < POPOVER_MIN_SPACE && rect.top > spaceBelow) {
        return { left, top: rect.top - 8, transform: 'translateY(-100%)' };
    }
    return { left, top: rect.bottom + 8 };
}

export interface AnnotationLabels {
    category: AnalysisCategory;
    subcategory: string;
    severity: number;
    type: ValenceType;
}

interface AnnotationPopoverProps {
    title: string;
    quote: string;
    /** Read on open, scroll and resize, so the popover stays next to its text */
    getAnchorRect: () => DOMRect;
    /** Preselection when editing an existing annotation */
    initial?: { category: AnalysisCategory; subcategory?: string; severity: number };
    submitLabel: string;
    hint?: ReactNode;
    onSubmit: (labels: AnnotationLabels) => Promise<unknown>;
    /** "Bestätigen": keep the annotation as it is */
    onConfirm?: () => void;
    onDelete?: () => Promise<unknown>;
    /** Click outside: the browser handles a text selection itself */
    onDismiss: () => void;
    /** Escape / Abbrechen */
    onCancel: () => void;
}

/** Category / subtype / severity form right next to a text passage, for new and existing annotations. */
export default function AnnotationPopover({
    title, quote, getAnchorRect, initial, submitLabel, hint, onSubmit, onConfirm, onDelete, onDismiss, onCancel,
}: AnnotationPopoverProps) {
    const ref = useRef<HTMLDivElement>(null);
    const [rect, setRect] = useState(getAnchorRect);
    const [start] = useState(() => {
        const startCategory = initial?.category ?? AnalysisCategory.SYMPTOM;
        return {
            category: startCategory,
            severity: initial && initial.severity >= 2 ? 2 : 1,
            subcategory: primarySubtype(
                initial?.subcategory,
                startCategory === AnalysisCategory.COMPETENCE ? COMPETENCE_SUBTYPES : SYMPTOM_SUBTYPES
            ),
        };
    });
    const [category, setCategory] = useState<AnalysisCategory>(start.category);
    const [severity, setSeverity] = useState(start.severity);
    const [subcategory, setSubcategory] = useState(start.subcategory);
    const [busy, setBusy] = useState(false);
    const [confirmDelete, setConfirmDelete] = useState(false);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        const handleMouseDown = (e: MouseEvent) => {
            if (!ref.current?.contains(e.target as Node)) onDismiss();
        };
        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onCancel();
        };
        document.addEventListener('mousedown', handleMouseDown);
        document.addEventListener('keydown', handleKeyDown);
        return () => {
            document.removeEventListener('mousedown', handleMouseDown);
            document.removeEventListener('keydown', handleKeyDown);
        };
    }, [onDismiss, onCancel]);

    useEffect(() => {
        const reposition = () => setRect(getAnchorRect());
        window.addEventListener('scroll', reposition, true);
        window.addEventListener('resize', reposition);
        return () => {
            window.removeEventListener('scroll', reposition, true);
            window.removeEventListener('resize', reposition);
        };
    }, [getAnchorRect]);

    const handleCategoryChange = (next: AnalysisCategory) => {
        setCategory(next);
        setSubcategory(next === AnalysisCategory.COMPETENCE ? COMPETENCE_SUBTYPES[0] : SYMPTOM_SUBTYPES[0]);
    };

    const run = async (action: () => Promise<unknown>) => {
        setBusy(true);
        setError(null);
        try {
            await action();
        } catch (e) {
            setError(e instanceof Error ? e.message : 'Die Änderung konnte nicht gespeichert werden.');
        } finally {
            setBusy(false);
        }
    };

    const isSymptom = category === AnalysisCategory.SYMPTOM;
    const isCompetence = category === AnalysisCategory.COMPETENCE;
    // Saving an untouched model annotation would collapse "A (0.80) | B (0.55)" to A — "Bestätigen" keeps it as is
    const changed = !initial
        || category !== start.category
        || (isSymptom && severity !== start.severity)
        || ((isSymptom || isCompetence) && subcategory !== start.subcategory);

    const handleSubmit = () => {
        return run(() => onSubmit({
            category,
            subcategory: isSymptom || isCompetence ? subcategory : '-',
            severity: isSymptom ? severity : isCompetence ? 1 : 0,
            type: isSymptom ? ValenceType.SYMPTOM : isCompetence ? ValenceType.COMPETENCE : ValenceType.IRRELEVANT,
        }));
    };

    const handleDelete = () => {
        if (!onDelete) return;
        if (!confirmDelete) {
            setConfirmDelete(true);
            return;
        }
        return run(onDelete);
    };

    // Portal: the review carousel animates with transforms, which would re-anchor position: fixed
    return createPortal(
        <div
            ref={ref}
            id="annotation-create-popover"
            data-annotation-popover
            className="fixed z-50 bg-white border border-slate-200 rounded-xl shadow-xl p-4 w-80 text-left"
            style={popoverPlacement(rect)}
        >
            <p className="text-xs font-semibold text-slate-500 mb-2 uppercase tracking-wide">{title}</p>
            <p className="text-sm text-slate-700 mb-3 line-clamp-2">„{quote}"</p>
            <div className="flex flex-col gap-2">
                <select value={category} onChange={e => handleCategoryChange(e.target.value as AnalysisCategory)}
                    className="rounded border border-slate-200 bg-white px-2 py-1 text-sm">
                    <option value={AnalysisCategory.SYMPTOM}>Symptom</option>
                    <option value={AnalysisCategory.COMPETENCE}>Kompetenz</option>
                    <option value={AnalysisCategory.IRRELEVANT}>Kein Symptom/Kompetenz</option>
                </select>
                {category === AnalysisCategory.SYMPTOM && (
                    <select value={severity} onChange={e => setSeverity(Number(e.target.value))}
                        className="rounded border border-slate-200 bg-white px-2 py-1 text-sm">
                        <option value={1}>Subklinisch</option>
                        <option value={2}>Klinisch</option>
                    </select>
                )}
                {(category === AnalysisCategory.SYMPTOM || category === AnalysisCategory.COMPETENCE) && (
                    <select value={subcategory} onChange={e => setSubcategory(e.target.value)}
                        className="rounded border border-slate-200 bg-white px-2 py-1 text-sm">
                        {(category === AnalysisCategory.COMPETENCE ? COMPETENCE_SUBTYPES : SYMPTOM_SUBTYPES).map(sub => (
                            <option key={sub} value={sub}>{sub}</option>
                        ))}
                    </select>
                )}
                {hint && <p className="text-[11px] leading-snug text-slate-400">{hint}</p>}
                {error && <p className="text-xs text-red-600">{error}</p>}
                <button
                    onClick={handleSubmit}
                    disabled={busy || !changed}
                    className="rounded bg-slate-800 px-3 py-2 text-white hover:bg-slate-700 disabled:opacity-40 disabled:hover:bg-slate-800 text-sm font-semibold"
                >
                    {busy ? 'Wird gespeichert…' : submitLabel}
                </button>
                {(onConfirm || onDelete) && (
                    <div className="flex gap-2">
                        {onConfirm && (
                            <button
                                onClick={onConfirm}
                                disabled={busy}
                                className="flex-1 rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-600 hover:bg-slate-50"
                            >
                                <i className="fa-solid fa-check mr-1.5 text-xs"></i>Bestätigen
                            </button>
                        )}
                        {onDelete && (
                            <button
                                onClick={handleDelete}
                                disabled={busy}
                                className={`flex-1 rounded border px-2 py-1.5 text-sm ${confirmDelete
                                    ? 'border-slate-500 bg-slate-100 font-semibold text-slate-800'
                                    : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'}`}
                            >
                                <i className="fa-solid fa-trash-can mr-1.5 text-xs"></i>{confirmDelete ? 'Wirklich entfernen?' : 'Entfernen'}
                            </button>
                        )}
                    </div>
                )}
                <button onClick={onCancel}
                    className="px-2 py-1 text-slate-500 text-sm text-center">Abbrechen</button>
            </div>
        </div>,
        document.body
    );
}
