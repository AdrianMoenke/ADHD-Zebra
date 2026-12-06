import { useCallback, useState } from 'react';
import { AnalysisFile, AnalysisMetrics } from '../types';

const STORAGE_KEY = 'adhd_session_history';
const MAX_SESSIONS = 5;

export interface SavedSession {
    id: string;
    savedAt: number;
    label: string;
    files: AnalysisFile[];
    metrics: AnalysisMetrics;
}

function loadFromStorage(): SavedSession[] {
    try {
        const raw = sessionStorage.getItem(STORAGE_KEY);
        return raw ? (JSON.parse(raw) as SavedSession[]) : [];
    } catch {
        return [];
    }
}

function saveToStorage(sessions: SavedSession[]) {
    try {
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(sessions));
    } catch {
        // sessionStorage quota exceeded – silently ignore
    }
}

export function useSessionHistory() {
    const [sessions, setSessions] = useState<SavedSession[]>(loadFromStorage);

    const saveSession = useCallback((files: AnalysisFile[], metrics: AnalysisMetrics) => {
        const doneFiles = files.filter(f => f.status === 'done');
        if (doneFiles.length === 0 || !metrics) return;

        const years = [...new Set(doneFiles.map(f => f.year).filter(Boolean))].sort();
        const label = years.length > 0
            ? `Klasse ${years.join(', ')} – ${new Date().toLocaleDateString('de-DE')}`
            : `Analyse – ${new Date().toLocaleString('de-DE')}`;

        const newSession: SavedSession = {
            id: `session_${Date.now()}`,
            savedAt: Date.now(),
            label,
            files: doneFiles,
            metrics,
        };

        setSessions(prev => {
            const updated = [newSession, ...prev].slice(0, MAX_SESSIONS);
            saveToStorage(updated);
            return updated;
        });
    }, []);

    const deleteSession = useCallback((id: string) => {
        setSessions(prev => {
            const updated = prev.filter(s => s.id !== id);
            saveToStorage(updated);
            return updated;
        });
    }, []);

    const renameSession = useCallback((id: string, newLabel: string) => {
        setSessions(prev => {
            const updated = prev.map(s => s.id === id ? { ...s, label: newLabel } : s);
            saveToStorage(updated);
            return updated;
        });
    }, []);

    const clearAll = useCallback(() => {
        sessionStorage.removeItem(STORAGE_KEY);
        setSessions([]);
    }, []);

    return { sessions, saveSession, deleteSession, renameSession, clearAll };
}
