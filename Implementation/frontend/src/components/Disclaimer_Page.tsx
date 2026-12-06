import {
  ArrowLeft,
  ShieldAlert,
  Users,
  BrainCircuit,
  HeartOff,
  Scale
} from 'lucide-react';

interface DisclaimerPageProps {
  onBack: () => void;
  hideBackButton?: boolean;
}

export default function DisclaimerPage({ onBack, hideBackButton = false }: DisclaimerPageProps) {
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
          <div className="p-3 bg-amber-50 rounded-xl mr-4">
            <ShieldAlert className="w-8 h-8 text-amber-600" />
          </div>
          <h1 className="text-3xl font-bold text-slate-900">Disclaimer & Medizinischer Hinweis</h1>
        </div>

        <div className="prose prose-slate max-w-none">
          <section className="mb-12">
            <div className="flex gap-4 p-6 bg-amber-50 rounded-xl border border-amber-100 mb-6">
              <Scale className="w-6 h-6 text-amber-600 flex-shrink-0" />
              <div>
                <h2 className="text-xl font-bold text-amber-900 mb-2 leading-none">Keine medizinische Diagnose</h2>
                <p className="text-amber-800 m-0">
                  Dieses Tool stellt <strong>keine medizinische oder psychologische Diagnose</strong>.
                  Die Ergebnisse der KI-Analyse sind als strukturierte Vorarbeit zu verstehen und dürfen nicht ohne fachliche Überprüfung als Grundlage für klinische Entscheidungen verwendet werden.
                </p>
              </div>
            </div>
          </section>

          <section className="mb-12">
            <h2 className="text-xl font-semibold text-slate-800 mb-4 flex items-center">
              <Users className="w-6 h-6 text-blue-500 mr-3" />
              Unterstützung für Fachpersonal
            </h2>
            <p className="text-slate-600 leading-relaxed">
              Die primäre Aufgabe dieses Assistenten ist es, psychologisches Fachpersonal bei der Sichtung großer Mengen an Dokumenten (z. B. Schulzeugnisse, Berichte) zu entlasten.
              Durch die automatische Voranalyse und Extraktion relevanter Textstellen wird die administrative Hürde gesenkt, sodass mehr Zeit für die eigentliche klinische Arbeit bleibt.
              Das Tool vereinfacht den Anamnese-Prozess, indem es Informationen bündelt, ersetzt jedoch niemals den diagnostischen Prozess durch einen Experten.
            </p>
          </section>

          <section className="mb-12">
            <h2 className="text-xl font-semibold text-slate-800 mb-4 flex items-center">
              <BrainCircuit className="w-6 h-6 text-blue-500 mr-3" />
              Grenzen der Künstlichen Intelligenz
            </h2>
            <p className="text-slate-600 leading-relaxed mb-4">
              Die eingesetzte KI fungiert ausschließlich als System zum "Matchmaking": Sie gleicht Textinhalte mit definierten klinischen Kriterien ab.
              Dabei ist zu beachten:
            </p>
            <ul className="list-disc ml-6 text-slate-600 space-y-2">
              <li>
                <strong>Keine Empathie:</strong> Die KI besitzt kein Verständnis für menschliche Emotionen, Nuancen in der zwischenmenschlichen Kommunikation oder den Kontext einer individuellen Lebensgeschichte.
              </li>
              <li>
                <strong>Keine klinische Einschätzung:</strong> Das System verfügt über keine eigene Urteilskraft oder Intuition. Es kann lediglich Muster in Texten erkennen, aber nicht die "Schwere" eines Falls im menschlichen Sinne ermessen.
              </li>
              <li>
                <strong>Fehlerrisiko:</strong> Wie jedes automatisierte System kann auch diese KI Fehlinterpretationen unterliegen oder wichtige Kontextinformationen übersehen.
              </li>
            </ul>
          </section>

          <section>
            <div className="flex gap-4 p-6 bg-slate-50 rounded-xl border border-slate-100">
              <HeartOff className="w-6 h-6 text-slate-400 flex-shrink-0" />
              <div>
                <h2 className="text-lg font-semibold text-slate-800 mb-1">Verantwortung der Nutzer</h2>
                <p className="text-sm text-slate-500 m-0">
                  Die Verantwortung für die finale Diagnose und die daraus resultierenden therapeutischen Maßnahmen liegt ausschließlich beim behandelnden Fachpersonal.
                  Nutzer sind dazu angehalten, alle KI-Vorschläge im Review-Schritt kritisch zu prüfen und zu validieren.
                </p>
              </div>
            </div>
          </section>
        </div>
      </div>

      <footer className="text-center text-slate-400 text-xs pb-8">
      </footer>
    </div>
  );
}
