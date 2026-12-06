import { useEffect, useState, useCallback, useRef } from 'react';
import Joyride, { CallBackProps, STATUS, Step } from 'react-joyride';
import { useTutorial } from '../contexts/TutorialContext';
import { CUTOFF_SUMMARY, REVIEW_MODE_HELP } from '../utils/explanations';

interface TutorialProps {
    viewState: string;
}

function waitForSelector(selector: string, timeout = 3000): Promise<boolean> {
    return new Promise((resolve) => {
        if (document.querySelector(selector)) {
            resolve(true);
            return;
        }

        const observer = new MutationObserver(() => {
            if (document.querySelector(selector)) {
                observer.disconnect();
                resolve(true);
            }
        });

        observer.observe(document.body, { childList: true, subtree: true });

        setTimeout(() => {
            observer.disconnect();
            resolve(!!document.querySelector(selector));
        }, timeout);
    });
}

function getViewSteps(viewState: string): Step[] {
    if (viewState === 'UPLOAD') {
        return [
            {
                target: '#upload-dropzone',
                content: 'Laden Sie hier die Zeugnisse eines Patienten (PDF, TXT oder Bild) per Drag & Drop oder Klick hoch – eine Analyse umfasst immer genau einen Patienten. Neu: Ziehen Sie laufende Analysen als gespeicherte .json zurück ins Fenster, um Ihre Sitzung fortzusetzen!',
                disableBeacon: true,
                placement: 'right' as const,
            },
            {
                target: '#upload-stepper',
                content: 'Dieser Bereich zeigt Ihnen den Fortschritt. Nach dem Upload ordnen Sie die Klassenstufen und Modelle zu.',
            },
        ];
    }
    if (viewState === 'REVIEW') {
        return [
            {
                target: '#review-tabs',
                content: 'Wechseln Sie hier zwischen der Übersicht mit dem vollständigen Zeugnistext und den Annotationen, die Sie noch überprüfen sollten. In der Übersicht klicken Sie einen markierten Satz an, um ihn direkt umzuklassifizieren, zu bestätigen oder zu entfernen.',
                disableBeacon: true,
            },
            {
                target: '#review-list-container',
                content: 'Hier bestätigen oder ändern Sie die Vorschläge des Modells. Enthält ein Satz mehrere Symptome oder Kompetenzen, markieren Sie den passenden Teil mit der Maus – er wird eine eigene Annotation.',
                placement: 'right' as const,
            }
        ];
    }
    if (viewState === 'REVIEW_MODE') {
        return [
            {
                target: '#review-mode-metrics',
                content: `Hier sehen Sie Integrated Index, Symptom-Score, Kompetenz-Score und die durchschnittliche Modellsicherheit. ${CUTOFF_SUMMARY} Über das Info-Symbol erhalten Sie die genaue Definition.`,
                disableBeacon: true,
            },
            {
                target: '#review-mode-choice',
                content: `Sie entscheiden selbst. Vollständig: ${REVIEW_MODE_HELP.full} Priorisiert: ${REVIEW_MODE_HELP.prioritized} Schnell: ${REVIEW_MODE_HELP.quick} ${REVIEW_MODE_HELP.recommendation}`,
                placement: 'top' as const,
            },
        ];
    }
    if (viewState === 'RESULT') {
        return [
            {
                target: '.result-sidebar',
                content: 'Mit dieser Seitenleiste können Sie in Echtzeit zwischen Übersicht, detaillierten Statistiken und Einzelergebnissen navigieren.',
                disableBeacon: true,
                placement: 'right' as const,
                disableScrolling: true,
            },
            {
                target: '.overview-summary',
                content: 'Hier sehen Sie eine kurze Zusammenfassung: Anzahl der analysierten Dokumente und den dominanten ermittelten Subtyp.',
                placement: 'bottom' as const,
            },
            {
                target: '.overview-info-panel',
                content: `Hier finden Sie die wichtigsten aggregierten Kennzahlen (Integrated Index, Symptomscore, Kompetenzscore und Modell-Sicherheit). ${CUTOFF_SUMMARY} Das Info-Symbol erklärt jeden Wert.`,
                placement: 'right' as const,
            },
            {
                target: '.overview-split-right',
                content: 'Dieses Diagramm visualisiert die Scores über die analysierten Schuljahre hinweg, um Trends schnell zu erkennen.',
                placement: 'left' as const,
            },
            {
                target: '.sidebar-footer',
                content: 'Über "Frühere Analysen" können Sie vergangene Ergebnisse laden. Mit "Neue Analyse starten" beginnen Sie eine neue Analyse.',
                placement: 'top' as const,
                disableScrolling: true,
                styles: { tooltip: { width: 280, padding: '12px' } },
            },
        ];
    }
    return [];
}

const TAB_STEPS: Record<string, Step[]> = {
    statistics: [
        {
            target: '#statistics-tab',
            content: 'Hier finden Sie detaillierte Statistiken und Entwicklungsverläufe.',
            disableBeacon: true,
        },
    ],
    'statistics-development': [
        {
            target: '#development-chart-section',
            content: 'Hier sehen Sie die durchschnittliche Entwicklung der Symptome und Kompetenzen im Vergleich zu einer neurotypischen (TD) Referenzgruppe.',
            disableBeacon: true,
        },
    ],
    'statistics-categories': [
        {
            target: '#categories-chart-section',
            content: 'Dieser Bereich schlüsselt die Ausprägungen nach den Kernkriterien (z.B. Unaufmerksamkeit, Hyperaktivität) detailliert auf. Wählen Sie oben ein Kriterium; bei Unaufmerksamkeit lassen sich per Klick die Unterkriterien aufklappen.',
            disableBeacon: true,
        },
    ],
    details: [
        {
            target: '#details-tab',
            content: 'In dieser Ansicht wird das analysierte Zeugnis im Detail dargestellt. Orange markiert Symptome (Unterstreichung rot = klinisch, gelb = subklinisch), blau Kompetenzen, grau Passagen ohne Symptom/Kompetenz. Klicken Sie auf eine Markierung für Details oder markieren Sie einen Textteil, um eine eigene Annotation zu setzen.',
            disableBeacon: true,
        },
        {
            target: '#annotation-details-panel',
            content: 'Hier sehen Sie die Details zur ausgewählten Annotation. Über das Stift-Symbol (✏️) können Sie Kategorie, Subtyp und Schweregrad direkt ändern oder die Annotation entfernen – die Scores werden in Echtzeit aktualisiert.',
            placement: 'left' as const,
        },
    ],
    export: [
        {
            target: '#export-tab',
            content: 'Hier können Sie einen vollständigen Analyse-Bericht als PDF generieren und herunterladen.',
            disableBeacon: true,
        },
    ],
};

export default function Tutorial({ viewState }: TutorialProps) {
    const { resultTab, replayCounter } = useTutorial();
    const [run, setRun] = useState(false);
    const [steps, setSteps] = useState<Step[]>([]);
    const currentTabRef = useRef(resultTab);
    currentTabRef.current = resultTab;

    const startIfUnseen = useCallback(
        async (newSteps: Step[], storageKey: string) => {
            if (newSteps.length === 0) return;
            setSteps(newSteps);

            const hasSeen = localStorage.getItem(storageKey);
            if (hasSeen) {
                setRun(false);
                return;
            }

            const firstTarget = typeof newSteps[0].target === 'string' ? newSteps[0].target : null;
            if (firstTarget) {
                await waitForSelector(firstTarget);
            }
            setRun(true);
        },
        [],
    );

    // Main view steps (UPLOAD / REVIEW / RESULT overview)
    useEffect(() => {
        setRun(false);
        const viewSteps = getViewSteps(viewState);
        startIfUnseen(viewSteps, `tutorial_seen_${viewState}`);
    }, [viewState, replayCounter, startIfUnseen]);

    // Sub-tab steps within the RESULT view
    useEffect(() => {
        if (viewState !== 'RESULT') return;
        if (resultTab === 'overview') return;

        const tabSteps = TAB_STEPS[resultTab];
        if (!tabSteps) return;

        const storageKey = `tutorial_seen_${viewState}_${resultTab}`;
        startIfUnseen(tabSteps, storageKey);
    }, [viewState, resultTab, replayCounter, startIfUnseen]);

    const handleJoyrideCallback = (data: CallBackProps) => {
        const { status } = data;
        if ([STATUS.FINISHED, STATUS.SKIPPED].includes(status as 'finished' | 'skipped')) {
            setRun(false);

            const tab = currentTabRef.current;
            if (viewState === 'RESULT' && tab !== 'overview') {
                localStorage.setItem(`tutorial_seen_${viewState}_${tab}`, 'true');
            } else {
                localStorage.setItem(`tutorial_seen_${viewState}`, 'true');
            }
        }
    };

    if (steps.length === 0) return null;

    return (
        <Joyride
            key={`${viewState}-${resultTab}-${replayCounter}`}
            steps={steps}
            run={run}
            continuous
            showProgress
            showSkipButton
            disableOverlayClose
            callback={handleJoyrideCallback}
            styles={{
                options: {
                    primaryColor: '#334155',
                    zIndex: 10000,
                    backgroundColor: '#ffffff',
                    textColor: '#334155',
                },
                tooltip: {
                    borderRadius: '12px',
                    fontFamily: 'inherit',
                    padding: '20px',
                    boxShadow: '0 20px 25px -5px rgb(0 0 0 / 0.1), 0 8px 10px -6px rgb(0 0 0 / 0.1)',
                },
                buttonNext: {
                    backgroundColor: '#334155',
                    borderRadius: '9999px',
                    padding: '8px 16px',
                    fontWeight: 'bold',
                },
                buttonBack: {
                    color: '#64748b',
                    marginRight: '10px',
                },
                buttonSkip: {
                    color: '#94a3b8',
                },
            }}
            locale={{
                back: 'Zurück',
                close: 'Schließen',
                last: 'Beenden',
                next: 'Weiter',
                skip: 'Tour überspringen',
            }}
        />
    );
}
