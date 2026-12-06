import { AnnotationCreate } from '../types';
import type { TextSelection } from '../hooks/useTextSelection';
import AnnotationPopover from './AnnotationPopover';

interface CreateAnnotationPopoverProps {
    selection: TextSelection;
    getAnchorRect: () => DOMRect;
    onCreate: (annotation: AnnotationCreate) => Promise<unknown>;
    /** Click outside: the browser handles the text selection itself */
    onDismiss: () => void;
    /** Escape / Abbrechen: also drops the text selection */
    onCancel: () => void;
}

/** Form for turning a freely marked text passage into an annotation of its own. */
export default function CreateAnnotationPopover({ selection, getAnchorRect, onCreate, onDismiss, onCancel }: CreateAnnotationPopoverProps) {
    return (
        <AnnotationPopover
            title="Neue Annotation erstellen"
            quote={selection.text}
            getAnchorRect={getAnchorRect}
            submitLabel="Erstelle neue Annotation"
            hint="Die Passage wird eine eigene Annotation. Bestehende Annotationen werden an dieser Stelle aufgeteilt; der Rest behält seine Einordnung."
            onSubmit={labels => onCreate({
                start_offset: selection.start,
                end_offset: selection.end,
                text_segment: selection.text,
                ...labels,
            })}
            onDismiss={onDismiss}
            onCancel={onCancel}
        />
    );
}
