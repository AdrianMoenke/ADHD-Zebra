import {
  ArrowLeft,
  Cpu,
  Network,
  MessageSquare,
  Zap,
  ShieldCheck,
  ExternalLink
} from 'lucide-react';

interface AIUsagePageProps {
  onBack: () => void;
  hideBackButton?: boolean;
}

export default function AIUsagePage({ onBack, hideBackButton = false }: AIUsagePageProps) {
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
            <Cpu className="w-8 h-8 text-blue-600" />
          </div>
          <h1 className="text-3xl font-bold text-slate-900">KI-Nutzungshinweis</h1>
        </div>

        <section className="mb-12">
          <h2 className="text-xl font-semibold text-slate-800 mb-4 flex items-center">
            <Network className="w-6 h-6 text-blue-500 mr-3" />
            Wie wir KI einsetzen
          </h2>
          <p className="text-slate-600 leading-relaxed ml-9">
            In diesem Tool wird Künstliche Intelligenz (KI) gezielt eingesetzt, um psychologisches Fachpersonal bei der zeitintensiven Sichtung von Freitextdokumenten zu entlasten. Die KI fungiert als "Lese-Assistent", der Texte vorstrukturiert, aber keine eigenständigen klinischen Urteile fällt.
          </p>
        </section>

        <section className="mb-12">
          <h2 className="text-xl font-semibold text-slate-800 mb-6 flex items-center">
            <Zap className="w-6 h-6 text-blue-500 mr-3" />
            <span>Das BERT-Modell</span>
            <a
              href="https://en.wikipedia.org/wiki/BERT_(language_model)"
              target="_blank"
              rel="noopener noreferrer"
              className="ml-3 p-1 rounded hover:bg-slate-100 flex items-center"
              title="BERT — Wikipedia (öffnet in neuem Tab)"
              aria-label="BERT — Wikipedia, öffnet in neuem Tab"
            >
              <ExternalLink className="w-4 h-4 text-blue-600" />
            </a>
          </h2>
          <div className="ml-9 space-y-4">
            <p className="text-slate-600 leading-relaxed">
              Kern unserer Analyse-Pipeline ist <strong>BERT</strong> (Bidirectional Encoder Representations from Transformers).
              BERT ist ein von Opensource KI-Modell zur Verarbeitung natürlicher Sprache (NLP), das im Gegensatz zu älteren Modellen Texte in beide Richtungen (bidirektional) liest.
            </p>
            <div className="grid md:grid-cols-2 gap-4 mt-4">
              <div className="p-4 bg-slate-50 rounded-xl border border-slate-100">
                <h3 className="font-bold text-slate-900 mb-2 flex items-center">
                  <MessageSquare className="w-4 h-4 mr-2 text-blue-500" />
                  Kontextuelles Verständnis
                </h3>
                <p className="text-sm text-slate-600">
                  Das KI-Modell analysiert die Bedeutung eines Wortes basierend auf seinem gesamten Umfeld (Satzkontext). Dies ist entscheidend, um Nuancen in Lehrerberichten oder Zeugnissen korrekt zu erfassen.
                </p>
              </div>
              <div className="p-4 bg-slate-50 rounded-xl border border-slate-100">
                <h3 className="font-bold text-slate-900 mb-2 flex items-center">
                  <ShieldCheck className="w-4 h-4 mr-2 text-blue-500" />
                  Warum BERT?
                </h3>
                <p className="text-sm text-slate-600">
                  Wir nutzen ein spezialisiertes, deutschsprachiges BERT-Modell. Es wurde gewählt, weil es exzellente Ergebnisse bei der Klassifizierung von kurzen Textabschnitten liefert und dabei deterministischer und kontrollierbarer ist als generative KI-Modelle (wie GPT).
                </p>
              </div>
            </div>
          </div>
        </section>

        <section className="mb-12">
          <h2 className="text-xl font-semibold text-slate-800 mb-4">Der Analyse-Prozess</h2>
          <div className="ml-9 space-y-6">
            <div className="relative pl-8 before:content-[''] before:absolute before:left-0 before:top-2 before:w-2 before:h-2 before:bg-blue-500 before:rounded-full after:content-[''] after:absolute after:left-[3.5px] after:top-6 after:w-[1px] after:h-full after:bg-slate-200">
              <h3 className="font-bold text-slate-900">1. Segmentierung</h3>
              <p className="text-sm text-slate-600">Ihre Dokumente werden in kleinere, verarbeitbare Sinneinheiten (Sätze oder Phrasen) zerlegt.</p>
            </div>
            <div className="relative pl-8 before:content-[''] before:absolute before:left-0 before:top-2 before:w-2 before:h-2 before:bg-blue-500 before:rounded-full after:content-[''] after:absolute after:left-[3.5px] after:top-6 after:w-[1px] after:h-full after:bg-slate-200">
              <h3 className="font-bold text-slate-900">2. Vektorisierung & Klassifizierung</h3>
              <p className="text-sm text-slate-600">BERT wandelt diese Einheiten in mathematische Vektoren um und vergleicht sie mit gelernten Mustern für ADHS-Symptome und Kompetenzen.</p>
            </div>
            <div className="relative pl-8 before:content-[''] before:absolute before:left-0 before:top-2 before:w-2 before:h-2 before:bg-blue-500 before:rounded-full">
              <h3 className="font-bold text-slate-900">3. Transparenz (Matchmaking)</h3>
              <p className="text-sm text-slate-600">Das Modell zeigt Ihnen genau an, welche Textstelle zu welchem Vorschlag geführt hat, sodass Sie die Entscheidung der KI jederzeit nachvollziehen und korrigieren können.</p>
            </div>
          </div>
        </section>

        <div className="p-4 bg-amber-50 rounded-xl border border-amber-100 flex gap-3">
          <Zap className="w-5 h-5 text-amber-600 flex-shrink-0" />
          <p className="text-sm text-amber-800">
            <strong>Wichtig:</strong> Die KI "weiß" nichts über den Patienten. Sie betreibt reines Muster-Matching auf
            Basis der vorliegenden Texte. Ihre klinische Einschätzung bleibt das Maß aller Dinge.
          </p>
        </div>
      </div>
    </div>
  );
}
