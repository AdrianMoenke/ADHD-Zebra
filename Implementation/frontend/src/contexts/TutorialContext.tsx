/* eslint-disable react-refresh/only-export-components */
import { createContext, useContext, useState, useCallback, ReactNode } from 'react';

interface TutorialContextValue {
    /** Current sub-tab within the RESULT view (e.g. 'overview', 'statistics', 'details') */
    resultTab: string;
    /** Notify the tutorial system that the active tab has changed */
    setResultTab: (tab: string) => void;
    /** Monotonically increasing counter — bump to request a replay */
    replayCounter: number;
    /** Clear localStorage marks and re-trigger the tutorial for the active view */
    replayTutorial: () => void;
}

const TutorialContext = createContext<TutorialContextValue | null>(null);

export function TutorialProvider({ children }: { children: ReactNode }) {
    const [resultTab, setResultTab] = useState('overview');
    const [replayCounter, setReplayCounter] = useState(0);

    const replayTutorial = useCallback(() => {
        const keys: string[] = [];
        for (let i = 0; i < localStorage.length; i++) {
            const key = localStorage.key(i);
            if (key?.startsWith('tutorial_seen_')) keys.push(key);
        }
        keys.forEach((k) => localStorage.removeItem(k));
        setReplayCounter((c) => c + 1);
    }, []);

    return (
        <TutorialContext.Provider value={{ resultTab, setResultTab, replayCounter, replayTutorial }}>
            {children}
        </TutorialContext.Provider>
    );
}

export function useTutorial() {
    const ctx = useContext(TutorialContext);
    if (!ctx) throw new Error('useTutorial must be used inside <TutorialProvider>');
    return ctx;
}
