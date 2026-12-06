import { useEffect, useState } from 'react';
import { Annotation, AnnotationUpdate, AnalysisCategory, ValenceType } from '../../types';
import { getCategoryLabel } from '../../utils/categoryLabel';
import { SYMPTOM_SUBTYPES, COMPETENCE_SUBTYPES, primarySubtype } from '../../utils/annotationSubtypes';

interface AnnotationEditFormProps {
    item: Annotation;
    onSave: (update: AnnotationUpdate) => void;
    onCancel: () => void;
}

export default function AnnotationEdit({ item, onSave, onCancel }: AnnotationEditFormProps) {
    const [editCategory, setEditCategory] = useState<AnalysisCategory>(item.category);
    const [editSubcategory, setEditSubcategory] = useState<string>(() => primarySubtype(
        item.subcategory,
        item.category === AnalysisCategory.COMPETENCE ? COMPETENCE_SUBTYPES : SYMPTOM_SUBTYPES
    ));
    const [editSeverity, setEditSeverity] = useState<number>(item.severity);

    const handleSave = () => {
        // Simple heuristic: if switching to Competence -> set type=competence (max score 1)
        // if switching to Symptoms -> set type=symptom (max score 2)

        let newType = item.type;
        let newSeverity = editSeverity;

        if (editCategory === AnalysisCategory.COMPETENCE) {
            newType = ValenceType.COMPETENCE;
            newSeverity = 1; // Always 1 for competence
        } else if (editCategory === AnalysisCategory.IRRELEVANT) {
            newType = ValenceType.IRRELEVANT;
            newSeverity = 0; // Force 0 for irrelevant
        } else {
            newType = ValenceType.SYMPTOM;
        }

        onSave({
            category: editCategory,
            subcategory: editSubcategory,
            severity: newSeverity,
            type: newType
        });
    };

    const activeSubtypes = editCategory === AnalysisCategory.COMPETENCE
        ? COMPETENCE_SUBTYPES
        : SYMPTOM_SUBTYPES;

    useEffect(() => {
        if (![AnalysisCategory.SYMPTOM, AnalysisCategory.COMPETENCE].includes(editCategory)) {
            if (editSubcategory !== "-") {
                setEditSubcategory("-");
            }
            return;
        }

        if (!activeSubtypes.includes(editSubcategory)) {
            setEditSubcategory(activeSubtypes[0]);
        }
    }, [editCategory, editSubcategory, activeSubtypes]);

    return (
        <div className="bg-white p-4 rounded border border-blue-300 shadow-md">
            <p className="font-bold mb-2">Bearbeiten: "{item.text_segment}"</p>

            <div className="flex flex-col gap-3 mb-3">
                {/* Category Dropdown */}
                <div>
                    <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Kategorie</label>
                    <select
                        value={editCategory}
                        onChange={(e) => setEditCategory(e.target.value as AnalysisCategory)}
                        className="w-full border rounded px-2 py-1"
                    >
                        <optgroup label="Hauptkategorien">
                            <option value={AnalysisCategory.IRRELEVANT}>{getCategoryLabel(AnalysisCategory.IRRELEVANT)}</option>
                            <option value={AnalysisCategory.COMPETENCE}>{getCategoryLabel(AnalysisCategory.COMPETENCE)}</option>
                            <option value={AnalysisCategory.SYMPTOM}>{getCategoryLabel(AnalysisCategory.SYMPTOM)}</option>
                        </optgroup>
                    </select>
                </div>

                {/* Subcategory Dropdown - Show for Symptom and Competence */}
                {[AnalysisCategory.SYMPTOM, AnalysisCategory.COMPETENCE].includes(editCategory) && (
                    <div>
                        <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Subtyp</label>
                        <select
                            value={editSubcategory}
                            onChange={(e) => setEditSubcategory(e.target.value)}
                            className="w-full border rounded px-2 py-1"
                        >
                            {activeSubtypes.map(sub => (
                                <option key={sub} value={sub}>{sub}</option>
                            ))}
                        </select>
                    </div>
                )}

                {/* Severity Dropdown */}
                {/* Severity Dropdown */}
                {editCategory !== AnalysisCategory.IRRELEVANT && editCategory !== AnalysisCategory.COMPETENCE && (
                    <div>
                        <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Ausprägung / Stufe</label>
                        <select
                            value={editSeverity}
                            onChange={(e) => setEditSeverity(parseInt(e.target.value))}
                            className="w-full border rounded px-2 py-1"
                        >
                            <option value={2}>Klinisch auffällig (2)</option>
                            <option value={1}>Subklinisch / Leicht (1)</option>
                            <option value={0}>Nicht vorhanden (0)</option>
                        </select>
                    </div>
                )}
            </div>

            <div className="flex gap-2 justify-end">
                <button onClick={onCancel} className="px-3 py-1 bg-gray-100 hover:bg-gray-200 rounded text-sm text-gray-600">Abbrechen</button>
                <button onClick={handleSave} className="px-4 py-1 bg-blue-600 hover:bg-blue-700 text-white rounded text-sm font-medium">Speichern</button>
            </div>
        </div>
    );
}