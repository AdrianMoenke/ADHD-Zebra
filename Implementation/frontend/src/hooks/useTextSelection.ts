import { useCallback, useEffect, useRef, useState } from 'react';
import type { RefObject } from 'react';

export interface TextSelection {
    start: number;
    end: number;
    text: string;
}

function textBoxOf(node: Node | null): Element | null {
    const el = node instanceof Element ? node : node?.parentElement;
    return el?.closest('[data-annotated-text]') ?? null;
}

/**
 * Maps a DOM selection boundary to a character offset in the full text. Every piece of
 * text sits in its own element with data-slice-start; badges, icons and quotes don't.
 * Boundaries outside the text snap to the nearest text inside the box.
 */
function textOffsetAt(box: HTMLElement, node: Node, offset: number): number {
    const sliceEl = node.nodeType === Node.TEXT_NODE ? node.parentElement : null;
    if (sliceEl && box.contains(sliceEl) && sliceEl.dataset.sliceStart !== undefined) {
        return Number(sliceEl.dataset.sliceStart) + offset;
    }
    const slices = Array.from(box.querySelectorAll<HTMLElement>('[data-slice-start]'));
    const point = document.createRange();
    point.setStart(node, offset);
    const next = slices.find(el => point.comparePoint(el, 0) >= 0);
    if (next) return Number(next.dataset.sliceStart);
    const last = slices[slices.length - 1];
    return last ? Number(last.dataset.sliceStart) + (last.textContent?.length ?? 0) : 0;
}

/**
 * Free text selection in an annotated text box (element with data-annotated-text whose
 * text pieces carry data-slice-start offsets into fullText). Listens on the document, so a
 * drag released outside the box still counts; a selection belongs to the box it started in.
 */
export function useTextSelection(boxRef: RefObject<HTMLElement>, fullText: string | undefined, enabled: boolean) {
    const [selection, setSelection] = useState<TextSelection | null>(null);
    const rangeRef = useRef<Range | null>(null);

    const clear = useCallback(() => {
        setSelection(null);
        rangeRef.current = null;
    }, []);

    // Where the popover goes; the range stays valid while the text is scrolled
    const getAnchorRect = useCallback(() => rangeRef.current?.getBoundingClientRect() ?? new DOMRect(), []);

    // Explicit cancel also drops the browser selection, otherwise dragging over it again moves the text instead of re-selecting
    const cancel = useCallback(() => {
        window.getSelection()?.removeAllRanges();
        clear();
    }, [clear]);

    // Another document is shown
    useEffect(() => {
        clear();
    }, [fullText, clear]);

    const handleMouseUp = useCallback((e: MouseEvent) => {
        if (e.target instanceof Element && e.target.closest('[data-annotation-popover]')) return;
        const box = boxRef.current;
        const browserSelection = window.getSelection();
        if (!enabled || !box || !fullText || !browserSelection || browserSelection.isCollapsed || browserSelection.rangeCount === 0) return;
        if ((textBoxOf(browserSelection.anchorNode) ?? textBoxOf(browserSelection.focusNode)) !== box) return;

        const range = browserSelection.getRangeAt(0);
        let start = textOffsetAt(box, range.startContainer, range.startOffset);
        let end = textOffsetAt(box, range.endContainer, range.endOffset);
        while (start < end && /\s/.test(fullText[start])) start++;
        while (end > start && /\s/.test(fullText[end - 1])) end--;
        if (end <= start) return;

        rangeRef.current = range.cloneRange();
        setSelection({ start, end, text: fullText.substring(start, end) });
    }, [boxRef, enabled, fullText]);

    useEffect(() => {
        document.addEventListener('mouseup', handleMouseUp);
        return () => document.removeEventListener('mouseup', handleMouseUp);
    }, [handleMouseUp]);

    return { selection, getAnchorRect, clear, cancel };
}
