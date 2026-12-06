//Diese Datei handelt die Zustände sowie die Kommunikation mit dem Backend

import { useState, useEffect, useRef } from 'react';
import { UploadFileItem, AnalysisFile, UploadResponse, BatchStatusResponse, BatchResultResponse, AnalysisMetrics, Annotation, AnnotationCreate, AnnotationUpdate, ReviewMode, OcrExtractedFile } from '../types';
import { uploadAndExtract, startAnalysisFromOcr } from '../api/analysis';
import { useSessionHistory } from './useSessionHistory';
import type { SavedSession } from './useSessionHistory';

export type ViewState = 'UPLOAD' | 'PROCESSING' | 'OCR_REVIEW' | 'REVIEW_MODE' | 'REVIEW' | 'RESULT' | 'ERROR' | 'INSTRUCTION' | 'DISCLAIMER' | 'AI_USAGE' | 'LANDING';

// Das Backend speichert keine Review-Bestätigungen: lokale Bestätigungen übernehmen, auch für
// beim Markieren abgespaltene Satzreste; die selbst markierte Passage gilt als bestätigt.
function keepReviewState(fresh: Annotation[], local: Annotation[], createdId: string): Annotation[] {
    return fresh.map(ann => {
        if (ann.id === createdId) return { ...ann, is_confirmed: true };
        const origin = local.find(l => l.id === ann.id)
            ?? local.find(l => l.start_offset <= ann.start_offset && l.end_offset >= ann.end_offset
                && l.category === ann.category && l.subcategory === ann.subcategory && l.severity === ann.severity);
        return origin?.is_confirmed ? { ...ann, is_confirmed: true } : ann;
    });
}

export function useAnalysisPipeline() {
    // --- STATE DEFINITIONS ---
    const [viewState, setViewState] = useState<ViewState>('LANDING');
    const [lastAppViewState, setLastAppViewState] = useState<ViewState>('LANDING'); // Previously active application view state.
    const [sessionId, setSessionId] = useState<string | null>(null);
    const [files, setFiles] = useState<AnalysisFile[]>([]);
    const [metrics, setMetrics] = useState<AnalysisMetrics | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [analysisStartTime, setAnalysisStartTime] = useState<number | null>(null);
    // Vom Clinician gewählter Review-Modus (null = noch nicht gewählt)
    const [reviewMode, setReviewMode] = useState<ReviewMode | null>(null);

    // OCR extraction state (for the OCR_REVIEW flow)
    const [ocrFiles, setOcrFiles] = useState<OcrExtractedFile[]>([]);
    const [extractionSessionId, setExtractionSessionId] = useState<string>('');

    // Ref to track if we should keep polling (to avoid state updates after unmount or reset)
    const isPollingRef = useRef(false);
    // Ref to track if the current session has already been saved to history
    const savedToHistoryRef = useRef(false);

    const { sessions, saveSession, deleteSession, renameSession, clearAll: clearHistory } = useSessionHistory();



    // --- ACTIONS ---

    // 1. Start: Upload & Initialize State
    const startAnalysis = async (items: UploadFileItem[]) => {
        setViewState('PROCESSING'); // Fortschrittsanzeige während der Analyse
        setError(null);
        setReviewMode(null);
        isPollingRef.current = true;
        savedToHistoryRef.current = false; // New analysis, not yet saved

        const formData = new FormData();
        items.forEach((item) => {
            const typeChar = item.isHalfYear ? 'h' : 'e';
            const transportName = `${item.file.name}___${item.year}_${typeChar}`;
            formData.append('files', item.file, transportName);
        });

        try {
            const res = await fetch(`/api/upload?model_mode=llm`, {
                method: 'POST',
                body: formData
            });

            if (!res.ok) {
                const err = await res.json().catch(() => ({ detail: 'Upload failed' }));
                throw new Error(err.detail || 'Upload Error');
            }

            const data: UploadResponse = await res.json();
            setSessionId(data.upload_session_id);

            // Initialize files state based on response IDs and local metadata
            // Note: The order of file_ids matches the order of files sent
            const initialFiles: AnalysisFile[] = data.file_ids.map((id, index) => ({
                file_id: id,
                filename: items[index].file.name,
                status: 'pending',
                progress: 0,
                year: items[index].year,
                isHalfYear: items[index].isHalfYear,
                isRepeating: items[index].isRepeating ?? false
            }));
            setFiles(initialFiles);
            setAnalysisStartTime(Date.now());

        } catch (e: unknown) {
            console.error(e);
            setError((e as Error).message || "Fehler beim Upload.");
            setViewState('ERROR');
            isPollingRef.current = false;
        }
    };

    // 1b. New OCR flow: Upload → extract text → show editor → analyze
    const startOcrExtraction = async (items: UploadFileItem[]) => {
        setError(null);
        setReviewMode(null);
        savedToHistoryRef.current = false;
        try {
            const result = await uploadAndExtract(items);
            setOcrFiles(result.files);
            setExtractionSessionId(result.extraction_session_id);
            setViewState('OCR_REVIEW');
        } catch (e: unknown) {
            console.error(e);
            setError((e as Error).message || 'Fehler beim OCR-Upload.');
            setViewState('ERROR');
        }
    };

    // 1c. After OCR review: send edited texts to start analysis
    const startAnnotationAnalysis = async (editedFiles: { file_id: string; text: string }[]) => {
        setViewState('PROCESSING');
        setError(null);
        isPollingRef.current = true;
        try {
            const data = await startAnalysisFromOcr(extractionSessionId, editedFiles);
            setSessionId(data.upload_session_id);
            const initialFiles: AnalysisFile[] = data.file_ids.map((id, index) => ({
                file_id: id,
                filename: ocrFiles[index]?.filename ?? id,
                status: 'pending',
                progress: 0,
                year: ocrFiles[index]?.year,
                isHalfYear: ocrFiles[index]?.is_half_year,
                isRepeating: ocrFiles[index]?.is_repeating ?? false,
            }));
            setFiles(initialFiles);
            setAnalysisStartTime(Date.now());
        } catch (e: unknown) {
            console.error(e);
            setError((e as Error).message || 'Fehler beim Starten der Analyse.');
            setViewState('ERROR');
            isPollingRef.current = false;
        }
    };

    /**
     * 2. Resets the application state to its initial upload state.
     *
     * This method stops the polling process, updates the current view state
     * and last application view state to 'UPLOAD', clears the session data,
     * removes any uploaded files and metrics, and resets any errors.
     *
     * @return {void} No return value.
     */
    const reset = (targetView: 'LANDING' | 'UPLOAD' = 'LANDING') => {
        isPollingRef.current = false;
        setViewState(targetView);
        setLastAppViewState(targetView);
        setSessionId(null);
        setFiles([]);
        setMetrics(null);
        setError(null);
        setAnalysisStartTime(null);
        setReviewMode(null);
        setOcrFiles([]);
        setExtractionSessionId('');
        savedToHistoryRef.current = false;
    };

    const loadSession = (session: SavedSession) => {
        isPollingRef.current = false;
        setFiles(session.files);
        setMetrics(session.metrics);
        setSessionId(null);
        setAnalysisStartTime(null);
        setError(null);
        setViewState('RESULT');
    };

    const loadImportedSession = (data: { files: AnalysisFile[], metrics: AnalysisMetrics }) => {
        isPollingRef.current = false;
        setFiles(data.files);
        setMetrics(data.metrics);
        setSessionId(null);
        setAnalysisStartTime(null);
        setError(null);
        setReviewMode(null);
        savedToHistoryRef.current = false;
        setViewState('REVIEW_MODE');
    };

    // --- POLLING LOGIC ---
    // Single batch request per interval using /api/session_status
    useEffect(() => {
        if (!sessionId) return;
        let active = true;

        const poll = async () => {
            try {
                const res = await fetch(`/api/session_status/${sessionId}`);
                if (!res.ok || !active) return;
                const data: BatchStatusResponse = await res.json();

                setFiles(prev => {
                    let hasNewDone = false;
                    const updated = prev.map(f => {
                        const s = data.files.find(x => x.file_id === f.file_id);
                        if (!s || (s.status === f.status && s.progress === f.progress)) return f;
                        if (s.status === 'done' && f.status !== 'done') hasNewDone = true;
                        return { ...f, status: s.status, progress: s.progress, error_message: s.error_message };
                    });
                    if (hasNewDone) fetchResults(sessionId);

                    // Stop polling when all files are finished
                    const allFinished = updated.length > 0 && updated.every(f => f.status === 'done' || f.status === 'failed');
                    if (allFinished && active) {
                        active = false;
                        clearInterval(intervalId);
                    }

                    return hasNewDone || updated.some((u, i) => u !== prev[i]) ? updated : prev;
                });
            } catch (e) {
                console.error("Poll error", e);
            }
        };

        // Sofort einmal pollen, damit der Nutzer nicht 5s auf das erste Feedback wartet
        poll();
        const intervalId = window.setInterval(poll, 5000);

        return () => { active = false; clearInterval(intervalId); };
    }, [sessionId]);

    // --- AUTO-SAVE TO HISTORY when analysis completes ---
    // Saves the session as soon as all files are done and metrics are available,
    // so the user can safely browse history without losing the current result.
    useEffect(() => {
        if (savedToHistoryRef.current) return;
        if (!sessionId || !metrics) return;
        const allDone = files.length > 0 && files.every(f => f.status === 'done');
        if (!allDone) return;

        savedToHistoryRef.current = true;
        saveSession(files, metrics);
    }, [files, metrics, sessionId, saveSession]);

    // --- AUTO-TRANSITION from PROCESSING to REVIEW_MODE selection ---
    // Sobald die Analyse abgeschlossen ist (alle Dateien done/failed) und die
    // aggregierten Metriken vorliegen, wird der Modus-Auswahl-Screen gezeigt.
    useEffect(() => {
        if (viewState !== 'PROCESSING') return;
        const finished = files.length > 0 && files.every(f => f.status === 'done' || f.status === 'failed');
        const hasDone = files.some(f => f.status === 'done');
        if (finished && hasDone && metrics) {
            setViewState('REVIEW_MODE');
        }
    }, [viewState, files, metrics]);


    // --- 3. FETCH RESULTS ---
    const fetchResults = async (id: string) => {
        try {
            const res = await fetch(`/api/results/${id}`);
            if (!res.ok) throw new Error("Result fetch failed");

            const data: BatchResultResponse = await res.json();



            // Update Metrics State
            setMetrics(data.aggregated_metrics);

            // Merge results into files state
            setFiles(prev => prev.map(f => {
                const foundResult = data.file_results.find(r => r.file_id === f.file_id);
                if (foundResult) {
                    return { ...f, result: foundResult, status: 'done', progress: 100 };
                }
                return f;
            }));

        } catch (e) {
            console.error(e);
        }
    }

    // --- 4. ANNOTATION UPDATES ---
    const updateAnnotation = async (fileId: string, annotationId: string, update: AnnotationUpdate) => {
        // 1. Optimistic UI Update for annotations (keep UI responsive)
        setFiles(prev => {
            const updated = prev.map(f => {
                if (f.file_id !== fileId || !f.result) return f;

                const updatedAnnotations = f.result.content.annotations.map(ann => {
                    if (ann.id !== annotationId) return ann;

                    const isEditingValues = ('category' in update) || ('type' in update) || ('severity' in update);
                    const shouldBeManual = ann.is_manual_correction || isEditingValues;

                    // Preserve original model prediction on first manual correction
                    const originalFields = (ann.is_manual_correction || !isEditingValues)
                        ? {} // Already has originals stored, or we aren't editing values
                        : {
                            original_category: ann.category,
                            original_subcategory: ann.subcategory,
                            original_severity: ann.severity,
                            original_type: ann.type,
                        };

                    return {
                        ...ann,
                        ...update,
                        ...originalFields,
                        category: update.category ? (update.category as import('../types').AnalysisCategory) : ann.category,
                        type: update.type ? (update.type as import('../types').ValenceType) : ann.type,
                        is_manual_correction: update.is_manual_correction !== undefined ? update.is_manual_correction : shouldBeManual
                    };
                });

                return {
                    ...f,
                    result: {
                        ...f.result,
                        content: {
                            ...f.result.content,
                            annotations: updatedAnnotations
                        }
                    }
                };
            });
            return updated;
        });

        // 2. Backend sync & Metric Update
        try {
            const response = await fetch(`/api/files/${fileId}/annotations/${annotationId}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(update)
            });
            
            if (response.ok) {
                const data = await response.json();
                
                // 3. Update File Metrics from backend source-of-truth
                if (data.file_metrics) {
                    setFiles(prev => prev.map(f => {
                        if (f.file_id === fileId && f.result) {
                            return {
                                ...f,
                                result: {
                                    ...f.result,
                                    file_metrics: data.file_metrics
                                }
                            };
                        }
                        return f;
                    }));
                }
                
                // 4. Update Aggregated Metrics from backend source-of-truth
                if (data.aggregated_metrics) {
                    setMetrics(data.aggregated_metrics);
                    // Reset the save flag so the updated session can be re-saved into history
                    savedToHistoryRef.current = false;
                }
            } else {
                console.error("Backend returned error for annotation update:", await response.text());
            }
        } catch (e) {
            console.error("Failed to sync update to backend", e);
        }
    };

    const createAnnotation = async (fileId: string, annotation: AnnotationCreate): Promise<Annotation> => {
        const response = await fetch(`/api/files/${fileId}/annotations`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ...annotation, confidence: 1 })
        });
        if (!response.ok) throw new Error('Die manuelle Annotation konnte nicht gespeichert werden.');
        const data = await response.json();
        // Das Backend schneidet die Passage aus überlappenden Annotationen heraus,
        // daher die komplette Liste übernehmen statt nur anzuhängen.
        setFiles(prev => prev.map(file => file.file_id !== fileId || !file.result ? file : {
            ...file,
            result: {
                ...file.result,
                content: {
                    ...file.result.content,
                    annotations: keepReviewState(
                        data.annotations ?? [...file.result.content.annotations, data.annotation],
                        file.result.content.annotations,
                        data.annotation.id
                    ),
                },
                file_metrics: data.file_metrics,
            }
        }));
        if (data.aggregated_metrics) {
            setMetrics(data.aggregated_metrics);
            // Reset the save flag so the updated session can be re-saved into history
            savedToHistoryRef.current = false;
        }
        return { ...data.annotation, is_confirmed: true };
    };

    const deleteAnnotation = async (fileId: string, annotationId: string) => {
        const response = await fetch(`/api/files/${fileId}/annotations/${annotationId}`, { method: 'DELETE' });
        if (!response.ok) throw new Error('Die Annotation konnte nicht entfernt werden.');
        const data = await response.json();
        setFiles(prev => prev.map(file => file.file_id !== fileId || !file.result ? file : {
            ...file,
            result: {
                ...file.result,
                content: {
                    ...file.result.content,
                    annotations: file.result.content.annotations.filter(ann => ann.id !== annotationId),
                },
                file_metrics: data.file_metrics,
            }
        }));
        if (data.aggregated_metrics) {
            setMetrics(data.aggregated_metrics);
            // Reset the save flag so the updated session can be re-saved into history
            savedToHistoryRef.current = false;
        }
    };

    const finishReview = () => {
        setViewState('RESULT');
    };

    // Vom Modus-Auswahl-Screen aufgerufen für die manuellen Review-Modi.
    // 'quick' wird NICHT hier behandelt (löst nur den Report-Download aus und
    // bleibt auf dem Auswahl-Screen), sondern direkt in App.tsx.
    const selectReviewMode = (mode: ReviewMode) => {
        setReviewMode(mode);
        if (mode === 'prioritized' || mode === 'full') {
            setViewState('REVIEW');
        }
    };

    const goToInstruction = () => {
        if (!['INSTRUCTION', 'DISCLAIMER', 'AI_USAGE'].includes(viewState)) {
            setLastAppViewState(viewState);
        }
        setViewState('INSTRUCTION');
    };
    const goToDisclaimer = () => {
        if (!['INSTRUCTION', 'DISCLAIMER', 'AI_USAGE'].includes(viewState)) {
            setLastAppViewState(viewState);
        }
        setViewState('DISCLAIMER');
    };
    const goToAIUsage = () => {
        if (!['INSTRUCTION', 'DISCLAIMER', 'AI_USAGE'].includes(viewState)) {
            setLastAppViewState(viewState);
        }
        setViewState('AI_USAGE');
    };

    const goToUpload = () => {
        setViewState('UPLOAD');
    };

    const goToReview = () => {
        setViewState('REVIEW');
    };

    const goBack = () => {
        setViewState(lastAppViewState);
    };

    return {
        viewState,
        files,
        metrics,
        error,
        analysisStartTime,
        reviewMode,
        startAnalysis,
        startOcrExtraction,
        startAnnotationAnalysis,
        ocrFiles,
        updateAnnotation,
        createAnnotation,
        deleteAnnotation,
        finishReview,
        selectReviewMode,
        reset,
        goBack,
        goToInstruction,
        goToDisclaimer,
        goToAIUsage,
        goToUpload,
        goToReview,
        sessions,
        loadSession,
        loadImportedSession,
        deleteSession,
        renameSession,
        clearHistory,
    };
}