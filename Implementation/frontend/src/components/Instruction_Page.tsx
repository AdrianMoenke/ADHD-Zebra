import {
  ArrowLeft,
  FileUp,
  Brain,
  Search,
  LayoutDashboard,
  AlertCircle,
  Info,
  Gauge
} from 'lucide-react';
import { useEffect } from 'react';
import { CUTOFF_SUMMARY, REVIEW_MODE_HELP, SCORE_HELP } from '../utils/explanations';
import { QUICK_REVIEW_ENABLED } from '../types';

interface InstructionPageProps {
  onBack: () => void;
  onShowDisclaimer: () => void;
  onShowAIUsage: () => void;
  hideBackButton?: boolean;
  scrollTo?: 'upload' | 'extraction' | 'review' | 'dashboard' | 'definitions' | 'wichtig';
  onScrolled?: () => void;
}

// Farblegende: gleiche Farben wie im Tool (utils/annotationColors.ts)
const COLOR_DEFINITIONS = [
  {
    swatch: 'bg-orange-100 border-orange-400',
    title: 'Symptom (orange)',
    text: 'Textstelle, die auf ein ADHS-Symptom hinweist. Die Unterstreichung zeigt die Ausprägung (rot = klinisch, gelb = subklinisch).',
  },
  {
    swatch: 'bg-blue-100 border-blue-400',
    title: 'Kompetenz (blau)',
    text: 'Ressourcen und Stärken des Kindes. Positive Verhaltensweisen, die als Schutzfaktoren oder Kompensationsmöglichkeiten dienen können.',
  },
  {
    swatch: 'bg-slate-100 border-slate-300',
    title: 'Kein Symptom/Kompetenz (grau, durchgestrichen)',
    text: SCORE_HELP.irrelevant,
  },
  {
    swatch: 'bg-amber-200 border-amber-400',
    title: 'Subklinisch (gelb, Schweregrad 1)',
    text: 'Symptome, die zwar vorhanden sind, aber (noch) nicht die volle klinische Relevanz oder Ausprägung für eine Diagnose erreichen.',
  },
  {
    swatch: 'bg-red-200 border-red-400',
    title: 'Klinisch (rot, Schweregrad 2)',
    text: 'Deutlich ausgeprägte Symptome, die die Diagnosekriterien nach klinischen Standards (z.B. ICD-10) erfüllen. Rot/grün kennzeichnet in den Übersichten außerdem auffällige bzw. unauffällige Scores.',
  },
  {
    swatch: 'bg-white border-violet-500 ring-2 ring-violet-500',
    title: 'Überprüfung erforderlich (violett)',
    text: 'Annotation, die im gewählten Review-Modus noch geprüft werden sollte.',
  },
  {
    swatch: 'bg-slate-700 border-slate-800',
    title: 'Modellsicherheit (grau)',
    text: 'Die Prozentangabe an jeder Textstelle – dunkler bedeutet sicherer. Bewusst neutral eingefärbt, weil sie nichts über die klinische Ausprägung aussagt.',
  },
];

export default function InstructionPage({ onBack, onShowDisclaimer, onShowAIUsage, hideBackButton = false, scrollTo, onScrolled }: InstructionPageProps) {
  // Scroll to a target section when requested
  useEffect(() => {
    if (!scrollTo) return;
    const idMap: Record<string, string> = {
      upload: 'step-upload',
      extraction: 'step-extraction',
      review: 'step-review',
      dashboard: 'step-dashboard',
      definitions: 'step-definitions',
      wichtig: 'step-wichtig'
    };
    const id = idMap[scrollTo];
    if (!id) return;
    const el = document.getElementById(id);
    if (el) {
      // scroll with smooth behavior and briefly highlight
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el.classList.add('ring-2', 'ring-blue-200');
      setTimeout(() => el.classList.remove('ring-2', 'ring-blue-200'), 1800);
      if (onScrolled) onScrolled();
    }
  }, [scrollTo, onScrolled]);

  return (
    <div className="max-w-4xl mx-auto px-4 py-8">
      {!hideBackButton && (
        <button
          onClick={onBack}
          className="flex items-center text-slate-600 hover:text-blue-600 transition-colors mb-8 group"
        >
          <ArrowLeft className="w-5 h-5 mr-2 group-hover:-translate-x-1 transition-transform" />
          Zurück zur App
        </button>
      )}

      <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-8 mb-8">
        <div className="flex items-center mb-10">
          <div className="p-3 bg-blue-50 rounded-xl mr-4">
            <Info className="w-8 h-8 text-blue-600" />
          </div>
          <h1 className="text-3xl font-bold text-slate-900">Nutzungsanleitung</h1>
        </div>

        <section className="mb-12">
          <h2 className="text-xl font-semibold text-slate-800 mb-4 flex items-center">
            <span className="flex items-center justify-center w-8 h-8 rounded-full bg-slate-100 text-slate-600 text-sm mr-3">1</span>
            Einleitung & Zweck
          </h2>
          <p className="text-slate-600 leading-relaxed ml-11">
            Dieses Tool dient als digitaler Assistent für psychologisches Fachpersonal bei der Durchführung einer ADHS-Anamnese.
            Es unterstützt Sie dabei, Textzeugnisse und Verhaltensberichte effizient zu sichten und relevante Symptom- sowie
            Kompetenzhinweise nach klinischen Kriterien vorzustrukturieren.
          </p>
        </section>

        <section className="mb-12">
          <h2 className="text-xl font-semibold text-slate-800 mb-6 flex items-center">
            <span className="flex items-center justify-center w-8 h-8 rounded-full bg-slate-100 text-slate-600 text-sm mr-3">2</span>
            Detaillierter Prozess
          </h2>

          <div className="grid gap-6 ml-11">
            {/* Schritt 1 */}
            <div id="step-upload" className="flex gap-4 p-5 rounded-xl border border-slate-100 hover:border-blue-100 hover:bg-blue-50/30 transition-colors">
              <div className="flex-shrink-0">
                <FileUp className="w-6 h-6 text-blue-500" />
              </div>
              <div>
                <h3 className="font-bold text-slate-900 mb-1">Schritt 1: Upload</h3>
                <p className="text-sm text-slate-600">
                  Eine Analyse umfasst immer genau einen Patienten: Laden Sie nur Zeugnisse derselben Person hoch – als PDF-, Text- oder Bilddatei.
                  Für eine präzise Längsschnittbetrachtung ordnen Sie jedes Dokument der entsprechenden Klassenstufe und dem Zeitraum (Halbjahr/Endjahr) zu.
                  Dies ermöglicht später die Darstellung der Symptomentwicklung über die gesamte Grundschulzeit.
                </p>
              </div>
            </div>

            {/* Schritt 2 */}
            <div id="step-extraction" className="flex gap-4 p-5 rounded-xl border border-slate-100 hover:border-blue-100 hover:bg-blue-50/30 transition-colors">
              <div className="flex-shrink-0">
                <Brain className="w-6 h-6 text-blue-500" />
              </div>
              <div>
                <h3 className="font-bold text-slate-900 mb-1">Schritt 2: KI-gestützte Analyse</h3>
                <p className="text-sm text-slate-600">
                  Das Tool analysiert die Texte semantisch und isoliert Beschreibungen, die auf ADHS-Kernsymptome (Unaufmerksamkeit, Hyperaktivität, Impulsivität) oder individuelle Ressourcen hinweisen.
                  Passagen ohne solchen Bezug werden grau als „Kein Symptom/Kompetenz" markiert und fließen nicht in die Scores ein.
                </p>
              </div>
            </div>

            {/* Schritt 3 */}
            <div id="step-review" className="flex gap-4 p-5 rounded-xl border border-slate-100 hover:border-blue-100 hover:bg-blue-50/30 transition-colors">
              <div className="flex-shrink-0">
                <Search className="w-6 h-6 text-blue-500" />
              </div>
              <div>
                <h3 className="font-bold text-slate-900 mb-1">Schritt 3 — Review & Validierung</h3>
                <p className="text-sm text-slate-600 mb-2">
                  Nach der Analyse wählen Sie, wie umfangreich Sie die Vorschläge des Modells prüfen:
                </p>
                <ul className="text-sm text-slate-600 list-disc ml-4 space-y-1 mb-2">
                  <li><strong>Vollständiges Review:</strong> {REVIEW_MODE_HELP.full}</li>
                  <li><strong>Priorisiertes Review:</strong> {REVIEW_MODE_HELP.prioritized}</li>
                  <li><strong>Schnelles Review:</strong> {REVIEW_MODE_HELP.quick}{!QUICK_REVIEW_ENABLED && ' Derzeit deaktiviert, bis ausreichende Tests abgeschlossen sind.'}</li>
                </ul>
                <p className="text-sm text-slate-600 mb-2">{REVIEW_MODE_HELP.recommendation}</p>
                <p className="text-sm text-slate-600 mb-2">Im Review behalten Sie die volle diagnostische Kontrolle:</p>
                <ul className="text-sm text-slate-600 list-disc ml-4 space-y-1">
                  <li><strong>Bestätigen oder umklassifizieren:</strong> Klicken Sie auf einen markierten Satz – direkt daneben ändern Sie Kategorie, Subtyp und Schweregrad, bestätigen die Einordnung oder entfernen die Annotation.</li>
                  <li><strong>Eigene Annotationen:</strong> Markieren Sie mit der Maus einen beliebigen Textteil, z. B. einen Teil eines Satzes, der ein anderes Symptom oder eine Kompetenz beschreibt. Er wird eine eigene Annotation; der Rest des Satzes behält seine Einordnung.</li>
                  <li><strong>Nachvollziehbarkeit:</strong> Bei korrigierten Annotationen bleibt die ursprüngliche Modell-Einordnung sichtbar und lässt sich zurücksetzen.</li>
                </ul>
              </div>
            </div>

            {/* Schritt 4 */}
            <div id="step-dashboard" className="flex gap-4 p-5 rounded-xl border border-slate-100 hover:border-blue-100 hover:bg-blue-50/30 transition-colors">
              <div className="flex-shrink-0">
                <LayoutDashboard className="w-6 h-6 text-blue-500" />
              </div>
              <div>
                <h3 className="font-bold text-slate-900 mb-1">Schritt 4: Ergebnisse im Dashboard</h3>
                <p className="text-sm text-slate-600">
                  Die validierten Daten werden zu einem klinischen Gesamtbild zusammengeführt.
                  Das Dashboard zeigt Integrated Index, Symptom- und Kompetenzscore, die Modellsicherheit je Dokument sowie Trends über die Schuljahre.
                  Im Details-Tab sehen Sie jedes Zeugnis mit allen Markierungen und können sie weiterhin bearbeiten; die Scores werden sofort neu berechnet.
                </p>
              </div>
            </div>
          </div>
        </section>

        <section className="mb-12">
          <h2 className="text-xl font-semibold text-slate-800 mb-6 flex items-center">
            <span className="flex items-center justify-center w-8 h-8 rounded-full bg-slate-100 text-slate-600 text-sm mr-3">3</span>
            Scores, Grenzwerte & Modellsicherheit
          </h2>
          <div className="ml-11 space-y-4">
            {[
              ['Integrated Index', SCORE_HELP.integrated],
              ['Symptomscore', SCORE_HELP.symptom],
              ['Kompetenzscore', SCORE_HELP.competence],
              ['Modellsicherheit', SCORE_HELP.confidence],
            ].map(([title, text]) => (
              <div key={title} className="flex gap-4 p-5 rounded-xl border border-slate-100">
                <Gauge className="w-5 h-5 text-slate-500 mt-0.5 flex-shrink-0" />
                <div>
                  <h3 className="font-bold text-slate-900 mb-1">{title}</h3>
                  <p className="text-sm text-slate-600 leading-relaxed">{text}</p>
                </div>
              </div>
            ))}
            <p className="text-sm text-slate-600">
              <strong>Grenzwerte auf einen Blick:</strong> {CUTOFF_SUMMARY} Ob ein Wert auffällig ist, zeigt die Übersicht mit „Auffällig" (rot) bzw. „Unauffällig" (grün).
            </p>
          </div>
        </section>

        <section className="mb-12">
          <h2 id="step-definitions" className="text-xl font-semibold text-slate-800 mb-6 flex items-center">
            <span className="flex items-center justify-center w-8 h-8 rounded-full bg-slate-100 text-slate-600 text-sm mr-3">4</span>
            Definitionen, Schweregrade & Farben
          </h2>
          <div className="ml-11 space-y-4">
            <div className="flex gap-4 p-5 rounded-xl border border-slate-200 bg-slate-50 mb-2">
              <Info className="w-5 h-5 text-slate-500 mt-1 flex-shrink-0" />
              <div>
                <h3 className="font-bold text-slate-900 mb-1">Was sind Schweregrade?</h3>
                <p className="text-sm text-slate-700 leading-relaxed">
                  Schweregrade (0, 1, 2) gewichten die Intensität einer Symptom-Aussage.
                  Während eine 0 "keine Auffälligkeit" bedeutet, steht die 2 für eine klinisch bedeutsame Ausprägung.
                  Bei Kompetenzen zählt nur, ob sie beschrieben sind. Beides fließt direkt in den Symptom- bzw. Kompetenzscore ein.
                </p>
              </div>
            </div>

            {COLOR_DEFINITIONS.map(def => (
              <div key={def.title} className="flex gap-4 p-4 rounded-xl border border-slate-100">
                <span className={`w-4 h-4 rounded border-b-2 mt-1 flex-shrink-0 ${def.swatch}`}></span>
                <div>
                  <h3 className="font-bold text-slate-900 mb-1">{def.title}</h3>
                  <p className="text-sm text-slate-600">{def.text}</p>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section>
          <h2 id="step-wichtig" className="text-xl font-semibold text-slate-800 mb-6 flex items-center">
            <span className="flex items-center justify-center w-8 h-8 rounded-full bg-slate-100 text-slate-600 text-sm mr-3">5</span>
            Wichtige Hinweise
          </h2>
          <div className="ml-11 space-y-4">
            <div className="flex gap-3 p-4 bg-blue-50 rounded-lg border border-blue-100">
              <AlertCircle className="w-5 h-5 text-blue-600 flex-shrink-0" />
              <div className="text-sm text-blue-800">
                <p className="font-bold mb-1">KI-Unterstützung:</p>
                <p className="mb-2">Das Tool ist eine Entscheidungshilfe, keine automatisierte Diagnose. Die fachliche Expertise der Nutzer bleibt entscheidend.</p>
                <div className="flex gap-4">
                  <button
                    onClick={(e) => { e.preventDefault(); onShowDisclaimer(); }}
                    className="text-blue-600 font-semibold hover:underline flex items-center"
                  >
                    Disclaimer lesen
                  </button>
                  <button
                    onClick={(e) => { e.preventDefault(); onShowAIUsage(); }}
                    className="text-blue-600 font-semibold hover:underline flex items-center"
                  >
                    KI-Nutzungshinweis lesen
                  </button>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>

      <footer className="text-center text-slate-400 text-xs pb-8">
      </footer>
    </div>
  );
}
