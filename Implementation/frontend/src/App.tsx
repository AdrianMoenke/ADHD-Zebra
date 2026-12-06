import { useState, useEffect, useRef } from 'react'
import { useAnalysisPipeline } from './hooks/useAnalysisPipeline'
import Header from './components/Header'
import Footer from './components/Footer'
import Upload from './components/Upload'
import InstructionPage from './components/Instruction_Page'
import DisclaimerPage from './components/Disclaimer_Page'
import AIUsagePage from './components/AI_Usage_Page'
import AnnotationReview from './components/Review_page/AnnotationReview'
import ReviewModeSelection from './components/Review_page/ReviewModeSelection'
import Result from './components/Result_page/Result'
import Tutorial from './components/Tutorial'
import HistoryPanel from './components/HistoryPanel'
import OcrTextEditor from './components/OcrTextEditor'
import { TutorialProvider } from './contexts/TutorialContext'
import { ReportGenerator } from './utils/ReportGenerator'
import { ReviewMode } from './types'
import './App.css'

function App() {
  const [headerVisible, setHeaderVisible] = useState(true);
  const [playingIntro, setPlayingIntro] = useState(true);
  const [isExitingLanding, setIsExitingLanding] = useState(false);
  const [helpOverlay, setHelpOverlay] = useState<null | 'INSTRUCTION' | 'DISCLAIMER' | 'AI_USAGE'>(null);
  const [isClosing, setIsClosing] = useState(false);
  const [helpScroll, setHelpScroll] = useState<null | 'upload' | 'extraction' | 'review' | 'dashboard' | 'definitions' | 'wichtig'>(null);
  const [instructionScroll, setInstructionScroll] = useState<null | 'upload' | 'extraction' | 'review' | 'dashboard' | 'definitions' | 'wichtig'>(null);
  const [showHistory, setShowHistory] = useState(false);
  const helpRef = useRef<HTMLDivElement | null>(null);
  const { viewState, files, metrics, analysisStartTime, reviewMode, startOcrExtraction, startAnnotationAnalysis, ocrFiles, updateAnnotation, createAnnotation, deleteAnnotation, finishReview, selectReviewMode, reset, goBack, goToDisclaimer, goToAIUsage, goToUpload, sessions, loadSession, deleteSession, renameSession, loadImportedSession } = useAnalysisPipeline();

  // Beim Schnellen Review wird der Report direkt heruntergeladen; der Nutzer
  // bleibt auf dem Auswahl-Screen und kann anschließend trotzdem noch ein
  // priorisiertes/vollständiges Review durchführen.
  const handleSelectReviewMode = (mode: ReviewMode) => {
    if (mode === 'quick') {
      ReportGenerator.generatePDF({ files, metrics });
      return;
    }
    selectReviewMode(mode);
  };

  useEffect(() => {
    const timer = setTimeout(() => {
      setPlayingIntro(false);
    }, 2500); // Wait for animations to complete
    return () => clearTimeout(timer);
  }, []);

  const handleStartTransition = () => {
    setIsExitingLanding(true);
    setTimeout(() => {
      goToUpload();
      // Reset state so if we come back it is clean (though component migh re-mount)
      setTimeout(() => setIsExitingLanding(false), 100);
    }, 400); // Wait for animation start
  };

  const openHelp = (kind: 'INSTRUCTION' | 'DISCLAIMER' | 'AI_USAGE', scrollTo: null | 'upload' | 'extraction' | 'review' | 'dashboard' | 'definitions' | 'wichtig' = null) => {
    setIsClosing(false);
    setHelpScroll(scrollTo);
    setHelpOverlay(kind);
  }

  const closeHelp = () => {
    // trigger fade-out animation then unmount
    setIsClosing(true);
    window.setTimeout(() => {
      setHelpOverlay(null);
      setIsClosing(false);
      setHelpScroll(null);
    }, 180);
  }

  const showHeader = !['LANDING', 'DISCLAIMER', 'AI_USAGE', 'UPLOAD', 'RESULT'].includes(viewState) && headerVisible;
  const mapViewToScroll = (vs: string | null) => {
    switch (vs) {
      case 'UPLOAD': return 'upload';
      case 'PROCESSING': return 'extraction';
      case 'REVIEW_MODE': return 'review';
      case 'REVIEW': return 'review';
      case 'RESULT': return 'dashboard';
      default: return null;
    }
  }
  return (
    <TutorialProvider>
      <div className={`app min-h-screen bg-slate-50 flex flex-col ${['UPLOAD'].includes(viewState) ? 'justify-center' : ''} relative overflow-hidden`}>
        {/* Background Ripples */}
        <div className="ripple-background">
          <div className="ripple"></div>
          <div className="ripple"></div>
          <div className="ripple"></div>
          <div className="ripple"></div>
        </div>

        <div className={`relative z-10 flex flex-col min-h-screen ${['UPLOAD'].includes(viewState) ? 'justify-center' : ''}`}>
          <Tutorial viewState={viewState} />
          {showHeader && <Header onReset={reset} className={playingIntro && viewState === 'UPLOAD' ? 'intro-header-anim' : ''} />}


          <main className={`main-content ${playingIntro && viewState === 'UPLOAD' ? 'intro-content-anim' : ''} ${(viewState === 'LANDING' || viewState === 'UPLOAD') ? 'flex-grow flex flex-col justify-center' : ''}`}>

            {viewState === 'LANDING' && (
              <div className={`w-full flex flex-col justify-center transition-all ${isExitingLanding ? 'animate-fade-out-zoom' : ''}`}>
                <Header className="scale-110 origin-center" landingMode={true}>
                  <button
                    onClick={() => openHelp('INSTRUCTION', mapViewToScroll(viewState))}
                    className="bg-white hover:bg-slate-50 text-slate-700 border border-slate-200 font-bold py-3 px-6 rounded-full shadow-md hover:shadow-lg transition-all flex items-center gap-2"
                  >
                    Nutzungsanleitung
                    <i className="fa-regular fa-circle-question text-slate-400"></i>
                  </button>

                  <button
                    onClick={handleStartTransition}
                    className="relative overflow-hidden bg-white text-slate-700 border border-slate-200 font-bold py-3 px-6 rounded-full shadow-lg transition-all group hover:border-slate-700 hover:shadow-xl"
                  >
                    <span className="absolute inset-0 w-0 bg-slate-700 transition-all duration-300 ease-out group-hover:w-full"></span>
                    <span className="relative z-10 flex items-center gap-2 group-hover:text-white transition-colors duration-300">
                      Analyse starten
                      <i className="fa-solid fa-chevron-right text-xs transition-transform group-hover:translate-x-1"></i>
                    </span>
                  </button>
                </Header>
              </div>
            )}

            {viewState === 'INSTRUCTION' && (
              <InstructionPage onBack={goBack} onShowDisclaimer={goToDisclaimer} onShowAIUsage={goToAIUsage} scrollTo={instructionScroll ?? undefined} onScrolled={() => setInstructionScroll(null)} />
            )}

            {viewState === 'DISCLAIMER' && (
              <DisclaimerPage onBack={goBack} />
            )}

            {viewState === 'AI_USAGE' && (
              <AIUsagePage onBack={goBack} />
            )}

            {viewState === 'UPLOAD' && (
              <Upload
                onUpload={startOcrExtraction}
                onSelectionChange={(hasFiles) => setHeaderVisible(!hasFiles)}
                onBack={() => reset()}
                onImportSession={loadImportedSession}
                onShowInstruction={() => openHelp('INSTRUCTION')}
                onShowDisclaimer={() => openHelp('DISCLAIMER')}
                onShowAIUsage={() => openHelp('AI_USAGE')}
              />
            )}

            {viewState === 'OCR_REVIEW' && (
              <OcrTextEditor
                files={ocrFiles}
                onSave={startAnnotationAnalysis}
                onCancel={() => reset()}
              />
            )}

            {/* Fortschrittsanzeige während der Analyse läuft */}
            {viewState === 'PROCESSING' && (
              <AnnotationReview
                files={files}
                analysisStartTime={analysisStartTime}
                phase="processing"
                onUpdateAnnotation={updateAnnotation}
                onConfirmReview={() => { /* Übergang erfolgt automatisch nach Abschluss */ }}
                onShowHelp={() => openHelp('INSTRUCTION', mapViewToScroll(viewState))}
              />
            )}

            {/* Auswahl des Review-Modus nach abgeschlossener Analyse */}
            {viewState === 'REVIEW_MODE' && (
              <ReviewModeSelection
                files={files}
                metrics={metrics}
                analysisStartTime={analysisStartTime}
                onSelectMode={handleSelectReviewMode}
              />
            )}

            {viewState === 'REVIEW' && (
              <AnnotationReview
                files={files}
                analysisStartTime={analysisStartTime}
                reviewMode={reviewMode}
                phase="review"
                onUpdateAnnotation={updateAnnotation}
                onCreateAnnotation={createAnnotation}
                onDeleteAnnotation={deleteAnnotation}
                onConfirmReview={finishReview}
                onShowHelp={() => openHelp('INSTRUCTION', mapViewToScroll(viewState))}
              />
            )}

            {/* ZUSTAND 3: RESULT DASHBOARD */}
            {viewState === 'RESULT' && (
              <Result files={files} metrics={metrics} onReset={() => reset('UPLOAD')} onUpdateAnnotation={updateAnnotation} onCreateAnnotation={createAnnotation} onDeleteAnnotation={deleteAnnotation} onShowHistory={() => setShowHistory(true)} />
            )}

            {/* ZUSTAND 3: FEHLER */}
            {viewState === 'ERROR' && (
              <div className="error-state" style={{ textAlign: 'center', color: 'red', padding: '2rem' }}>
                <h3>Ein Fehler ist aufgetreten</h3>
                <p>Die Analyse konnte nicht abgeschlossen werden.</p>
                <button onClick={() => reset()}>
                  Neuer Versuch
                </button>
              </div>
            )}

          </main>

          {(!['RESULT', 'UPLOAD'].includes(viewState)) && (
            <Footer
              onShowDisclaimer={() => openHelp('DISCLAIMER')}
              onShowAIUsage={() => openHelp('AI_USAGE')}
              onShowInstruction={() => openHelp('INSTRUCTION', mapViewToScroll(viewState))}
              showInstruction={viewState !== 'LANDING'}
              helpOpen={helpOverlay !== null}
              className="mt-auto"
            />
          )}

          {helpOverlay && (
            <div
              className={`fixed inset-0 z-[70] flex items-center justify-center bg-slate-900/40 backdrop-blur-sm p-4 ${isClosing ? 'animate-backdrop-fade-out' : 'animate-backdrop-fade'}`}
              role="dialog"
              aria-modal="true"
              onKeyDown={(e) => { if (e.key === 'Escape') closeHelp(); }}
              onClick={() => closeHelp()}
            >
              <div ref={helpRef} tabIndex={-1} onClick={(e) => e.stopPropagation()} className={`w-full max-w-5xl h-[90vh] overflow-y-auto no-scrollbar bg-slate-50 rounded-2xl shadow-2xl relative ${isClosing ? 'animate-panel-fade-out' : 'animate-panel-fade'}`}>
                {helpOverlay === 'INSTRUCTION' && (
                  <InstructionPage onBack={() => closeHelp()} onShowDisclaimer={() => openHelp('DISCLAIMER')} onShowAIUsage={() => openHelp('AI_USAGE')} hideBackButton={false} scrollTo={helpScroll ?? undefined} onScrolled={() => setHelpScroll(null)} />
                )}
                {helpOverlay === 'DISCLAIMER' && (
                  <DisclaimerPage onBack={() => closeHelp()} />
                )}
                {helpOverlay === 'AI_USAGE' && (
                  <AIUsagePage onBack={() => closeHelp()} />
                )}
              </div>
            </div>
          )}

        </div>
      </div>

      {showHistory && (
        <HistoryPanel
          sessions={sessions}
          onLoad={(session) => { loadSession(session); setShowHistory(false); }}
          onDelete={deleteSession}
          onRename={renameSession}
          onClose={() => setShowHistory(false)}
        />
      )}
    </TutorialProvider>
  )
}

export default App
