/**
 * HelpPanel Component
 *
 * Provides comprehensive documentation and help for all features of the ZEBRA application.
 * Displays in a tabbed interface or as a dedicated help page.
 */

import React from "react";
import { useLanguage } from "../i18n";
import {
  RocketLaunchIcon,
  UserIcon,
  DocumentTextIcon,
  CheckCircleIcon,
  SparklesIcon,
  ChartBarIcon,
  ArrowDownTrayIcon,
  LightBulbIcon,
} from "@heroicons/react/24/outline";

const HELP_COPY = {
  de: {
    subtitle:
      "Umfassender Leitfaden zu allen Features und Funktionen der ZEBRA ADHS-Analyse",
    devHintLabel: "Dev-Modus:",
    devHintText: "Strg+Shift+D / Cmd+Shift+D blendet technische Optionen ein.",
    sections: {
      gettingStarted: {
        title: "Erste Schritte",
        intro:
          "Die ZEBRA ADHS-Analyse hilft Ihnen, Schulzeugnisse systematisch auf Hinweise für ADHS zu analysieren.",
        steps: [
          {
            label: "Personendaten eingeben",
            text: "Vorname, Nachname, Klasse, Schule und optional weitere Informationen",
          },
          {
            label: "Zeugnisse hinzufügen",
            text: "Fügen Sie einen oder mehrere Zeugnistexte ein",
          },
          {
            label: "Automatische Analyse",
            text: "Das System analysiert automatisch die ZEBRA-Items",
          },
          {
            label: "Manuelles Nachbearbeiten",
            text: "Überprüfen und passen Sie die Ratings an",
          },
          {
            label: "Score berechnen",
            text: "Berechnen Sie die ZEBRA-Scores für eine klinische Einschätzung",
          },
          {
            label: "Report exportieren",
            text: "Exportieren Sie einen professionellen PDF-Report",
          },
        ],
      },
      personalData: {
        title: "Personenbezogene Daten",
        intro:
          "Geben Sie die grundlegenden Informationen zur Person ein, für die die Analyse durchgeführt wird:",
        details: [
          { label: "Vorname, Nachname", text: "Identifikation der Person" },
          {
            label: "Patienten-ID",
            text: "Optional; pseudonymisierte Fall-ID für Dokumentation",
          },
          { label: "Klasse", text: "Aktuelle Schulklasse" },
          { label: "Schule", text: "Name oder Typ der Schule" },
          {
            label: "Förderschwerpunkt",
            text: "Optional; relevant für Schüler mit anerkanntem Förderrahmen",
          },
          {
            label: "Geschlecht",
            text: "Optional; kann für geschlechtsspezifische Analyse relevant sein",
          },
          {
            label: "Klasse wiederholt",
            text: "Hilfreiche Zusatzinformation für Kontextualisierung",
          },
        ],
        note:
          "Hinweis: Diese Daten werden in den PDF-Export übernommen, um den Report korrekt zu dokumentieren.",
      },
      reportsEvidence: {
        title: "Zeugnisse und Evidenzen",
        intro: "Zeugnisse sind die primäre Datenquelle für die ZEBRA-Analyse:",
        details: [
          {
            label: "Text einfügen",
            text: "Kopieren Sie den vollständigen Zeugnistext in das Textfeld",
          },
          {
            label: "Dokument-Upload",
            text: "Laden Sie PDF oder Bild hoch, OCR füllt den Text automatisch",
          },
          {
            label: "Metadaten",
            text: "Optionale Informationen wie Zeugnisart, Halbjahr und Schuljahr helfen beim Kontextualisieren",
          },
          {
            label: "Evidenzen",
            text: "Wörtliche Zitate aus dem Zeugnis, die ein bestimmtes ZEBRA-Item unterstützen",
          },
          {
            label: "Evidenz direkt markieren",
            text: "Text markieren und per Rechtsklick „Als Evidenz hinzufügen“ wählen; das Zitat wird dem Item zugeordnet",
          },
          {
            label: "Highlighting",
            text: "Maus über ein Item bewegen, um die hinterlegten Evidenz-Zitate im Text gelb zu sehen",
          },
        ],
        note: "Minimal erforderlich: 20 Zeichen pro Zeugnistext",
      },
      itemsRatings: {
        title: "ZEBRA Items und Bewertungen",
        intro:
          "ZEBRA-Items sind Verhaltensmerkmale, die im Zeugnis nach Hinweisen auf ADHS durchsucht werden:",
        details: [
          {
            label: "Item-ID (z.B. A1a_N)",
            text: "Eindeutige Kennung aus dem Excel-Template. Wird mit reduzierter Sichtbarkeit angezeigt.",
          },
          {
            label: "Label",
            text: "Beschreibender Name des Items (z.B. \"Unaufmerksamkeit\")",
          },
          {
            label: "Bewertungsskala (Symptome)",
            subBullets: [
              "0 = Nicht vorhanden",
              "1 = Leicht ausgeprägt",
              "2 = Stark ausgeprägt",
            ],
          },
          {
            label: "Bewertungsskala (Kompetenzen)",
            subBullets: ["0 = Nicht erkennbar", "1 = Vorhanden"],
          },
          {
            label: "Polarity",
            text: "Items sind entweder NEGATIVE (Symptome) oder POSITIVE (Kompetenzen)",
          },
        ],
      },
      autoAnalysis: {
        title: "Automatische Analyse (KI-Feature)",
        intro:
          "Sie haben zwei Wege: „Weiter mit Vorhersage“ oder „Weiter ohne Vorhersage“. Die Vorhersage füllt Items und Evidenzen automatisch vor.",
        details: [
          {
            label: "Modell auswählen",
            text: "Im Dev-Modus ein KI-Modell wählen (z.B. KIT-Modelle oder OpenAI)",
          },
          {
            label: "Analysieren starten",
            text: "\"Items automatisch ausfüllen\" auslösen oder in Schritt 1 „Weiter mit Vorhersage“ nutzen",
          },
          {
            label: "Fortschritt",
            text: "Der Fortschrittsbalken zeigt die Analyse-Progression",
          },
          {
            label: "Nachbearbeitung",
            text: "Überprüfen und korrigieren Sie die Ergebnisse manuell",
          },
          {
            label: "Wichtig",
            text: "Automatische Befüllung überschreibt frühere manuelle Ratings/Evidenzen",
          },
        ],
        note:
          "KI-gestützte Funktion: funktioniert auch ohne KI (Dummy), aber KI spart Zeit.",
      },
      scoreCalc: {
        title: "ZEBRA-Score Berechnung",
        intro:
          "Die ZEBRA-Scores basieren auf Symptom- und Kompetenzratings über alle Zeugnisse hinweg:",
        details: [
          {
            label: "Symptomscore",
            text: "(klinisch + subklinisch) / Zeugnisse",
          },
          {
            label: "Kompetenzscore",
            text: "(Positive Items mit Rating 1) / Zeugnisse",
          },
          { label: "Kombinationsscore", text: "Symptomscore − Kompetenzscore" },
          {
            label: "Diagnose",
            text: "Basierend auf Cut-off-Werten (ADHS / Subklinisch / Kein ADHS)",
          },
        ],
        note: "Mindestens 1 Zeugnis und 1 bewertetes Item erforderlich",
      },
      aiSummary: {
        title: "KI-Zusammenfassung",
        intro:
          "Das System kann automatisch eine klinische Zusammenfassung basierend auf den bewerteten Items generieren:",
        details: [
          {
            label: "Generieren",
            text: "Klicken Sie \"Generieren\" nach der Score-Berechnung",
          },
          {
            label: "Inhalt",
            text: "Evidence-basierte Zusammenfassung der wichtigsten Befunde",
          },
          {
            label: "Editierbar",
            text: "Der Text kann vor dem Export manuell angepasst werden",
          },
          {
            label: "Veraltete Daten",
            text: "Wenn Sie Zeugnisse nach der Generierung ändern, wird eine Warnung angezeigt",
          },
        ],
      },
      exportImport: {
        title: "Report speichern und laden",
        intro: "Sie können Ihren aktuellen Report speichern und später fortfahren:",
        details: [
          {
            label: "Report zwischenspeichern (JSON)",
            text: "Speichert alle Daten (Zeugnisse, Ratings, Evidenzen) als JSON-Datei",
          },
          {
            label: "Report laden (JSON)",
            text: "Lädt einen zuvor gespeicherten Report zum Weiterarbeiten",
          },
          {
            label: "PDF exportieren",
            text: "Erzeugt einen professionellen klinischen Report zum Drucken/Archivieren",
          },
        ],
        note: "JSON-Dateien können problemlos zwischen Geräten transferiert werden",
      },
      tips: {
        title: "Tipps und Best Practices",
        bullets: [
          "Mehrere Zeugnisse: Verwenden Sie mehrere Zeugnisse (z.B. verschiedene Schuljahre) für zuverlässigere Scores",
          "Konsistente Evidenzen: Verwenden Sie direkte Zitate aus den Zeugnissen für die Evidenz",
          "Sorgfältige Ratings: Überprüfen Sie automatische Ratings manuell auf Genauigkeit",
          "Kontextualisierung: Berücksichtigen Sie schulische und psychosoziale Faktoren",
          "Regelmäßige Speicherung: Speichern Sie Ihren Report regelmäßig",
          "PDF-Archivierung: Exportieren Sie den finalen Report als PDF für Ihre Unterlagen",
        ],
      },
    },
    footer:
      "ZEBRA ist ein diagnostisches Tool zur Unterstützung klinischer Entscheidungsfindung, ersetzt aber nicht die Facharzt-Bewertung.",
  },
  en: {
    subtitle:
      "Comprehensive guide to all features and functions of the ZEBRA ADHD analysis",
    devHintLabel: "Dev mode:",
    devHintText: "Ctrl+Shift+D / Cmd+Shift+D shows technical options.",
    sections: {
      gettingStarted: {
        title: "Getting started",
        intro:
          "The ZEBRA ADHD analysis helps you systematically review school reports for ADHD-related indicators.",
        steps: [
          {
            label: "Enter personal data",
            text: "First name, last name, class, school, and optional details",
          },
          {
            label: "Add reports",
            text: "Paste one or more report texts",
          },
          {
            label: "Automatic analysis",
            text: "The system automatically analyzes ZEBRA items",
          },
          {
            label: "Manual review",
            text: "Check and adjust ratings",
          },
          {
            label: "Compute score",
            text: "Calculate ZEBRA scores for clinical interpretation",
          },
          {
            label: "Export report",
            text: "Export a professional PDF report",
          },
        ],
      },
      personalData: {
        title: "Personal data",
        intro:
          "Provide the core information about the person for whom the analysis is performed:",
        details: [
          { label: "First name, last name", text: "Identification of the person" },
          {
            label: "Patient ID",
            text: "Optional pseudonymized case ID for documentation",
          },
          { label: "Class", text: "Current school class" },
          { label: "School", text: "Name or type of school" },
          {
            label: "Support focus",
            text: "Optional; relevant for students with documented support needs",
          },
          {
            label: "Gender",
            text: "Optional; can matter for gender-specific interpretation",
          },
          {
            label: "Class repeated",
            text: "Helpful context information",
          },
        ],
        note:
          "Note: These data are included in the PDF export to document the report properly.",
      },
      reportsEvidence: {
        title: "Reports and evidence",
        intro: "Reports are the primary data source for ZEBRA analysis:",
        details: [
          {
            label: "Paste text",
            text: "Paste the full report text into the text field",
          },
          {
            label: "Document upload",
            text: "Upload PDF or image; OCR fills the text automatically",
          },
          {
            label: "Metadata",
            text: "Optional info like report type, semester, and school year helps contextualize",
          },
          {
            label: "Evidence",
            text: "Verbatim quotes that support a specific ZEBRA item",
          },
          {
            label: "Highlighting",
            text: "Hover an item to highlight evidence snippets in the text",
          },
        ],
        note: "Minimum required: 20 characters per report",
      },
      itemsRatings: {
        title: "ZEBRA items and ratings",
        intro:
          "ZEBRA items are behavioral indicators searched for ADHD-related patterns in the report:",
        details: [
          {
            label: "Item ID (e.g., A1a_N)",
            text: "Unique identifier from the Excel template, shown with reduced prominence",
          },
          {
            label: "Label",
            text: "Descriptive item name (e.g., \"Inattention\")",
          },
          {
            label: "Rating scale (symptoms)",
            subBullets: ["0 = Not present", "1 = Mild", "2 = Strong"],
          },
          {
            label: "Rating scale (competencies)",
            subBullets: ["0 = Not detected", "1 = Present"],
          },
          {
            label: "Polarity",
            text: "Items are either NEGATIVE (symptoms) or POSITIVE (competencies)",
          },
        ],
      },
      autoAnalysis: {
        title: "Automatic analysis (AI feature)",
        intro:
          "The system can automatically analyze reports and fill items with ratings and evidence:",
        details: [
          {
            label: "Select model",
            text: "Choose an AI model in Dev settings (e.g., \"encoder\", \"t5\", or KIT models)",
          },
          {
            label: "Start analysis",
            text: "Click \"Auto predict items\"",
          },
          {
            label: "Progress",
            text: "The progress bar shows the analysis status",
          },
          {
            label: "Review",
            text: "Manually verify and correct results",
          },
        ],
        note:
          "AI-powered feature (optional; the app still works with the dummy model).",
      },
      scoreCalc: {
        title: "ZEBRA score calculation",
        intro:
          "ZEBRA scores are based on symptom and competency ratings across all reports:",
        details: [
          {
            label: "Symptom score",
            text: "(clinical + subclinical) / reports",
          },
          {
            label: "Competence score",
            text: "(Positive items with rating 1) / reports",
          },
          { label: "Combination score", text: "Symptom score − competence score" },
          {
            label: "Diagnosis",
            text: "Based on cut-off values (ADHD / Subclinical / No ADHD)",
          },
        ],
        note: "At least 1 report and 1 rated item are required",
      },
      aiSummary: {
        title: "AI summary",
        intro:
          "The system can generate a clinical summary based on the rated items:",
        details: [
          {
            label: "Generate",
            text: "Click \"Generate\" after calculating the score",
          },
          {
            label: "Content",
            text: "Evidence-based summary of key findings",
          },
          {
            label: "Editable",
            text: "You can edit the text before export",
          },
          {
            label: "Outdated data",
            text: "If reports change after generation, a warning appears",
          },
        ],
      },
      exportImport: {
        title: "Save and load reports",
        intro: "You can save your current report and continue later:",
        details: [
          {
            label: "Save report (JSON)",
            text: "Stores all data (reports, ratings, evidence) as a JSON file",
          },
          {
            label: "Load report (JSON)",
            text: "Loads a previously saved report to continue working",
          },
          {
            label: "Export PDF",
            text: "Creates a professional clinical report for printing/archiving",
          },
        ],
        note: "JSON files can be transferred between devices",
      },
      tips: {
        title: "Tips and best practices",
        bullets: [
          "Multiple reports: use reports from different school years for more reliable scores",
          "Consistent evidence: use direct quotes from reports",
          "Careful ratings: manually review automatic ratings",
          "Context matters: consider school and psychosocial factors",
          "Save regularly: keep intermediate JSON saves",
          "PDF archiving: export the final report for records",
        ],
      },
    },
    footer:
      "ZEBRA is a decision-support tool and does not replace specialist assessment.",
  },
} as const;

export const HelpPanel: React.FC = () => {
  const { t, uiLang } = useLanguage();
  const copy = HELP_COPY[uiLang];

  return (
    <div className="space-y-6 pb-6">
      {/* Header */}
      <div className="border-b-2 border-slate-200 pb-4">
        <h1 className="text-2xl font-bold text-slate-900">
          {t.helpTab}
        </h1>
        <p className="text-sm text-slate-600 mt-2">
          {copy.subtitle}
        </p>
        <div className="mt-3 inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1 text-xs text-slate-600">
          <span className="font-semibold">{copy.devHintLabel}</span>
          <span>{copy.devHintText}</span>
        </div>
      </div>

      {/* Main Content Sections */}
      <div className="space-y-8">
        {/* 1. Getting Started */}
        <section className="border-l-4 border-blue-500 pl-4">
          <h2 className="text-lg font-semibold text-slate-900 mb-3 flex items-center gap-2">
            <RocketLaunchIcon className="w-5 h-5 text-blue-600" />
            {copy.sections.gettingStarted.title}
          </h2>
          <div className="space-y-3 text-sm text-slate-700">
            <p>
              {copy.sections.gettingStarted.intro}
            </p>
            <ol className="list-decimal list-inside space-y-2">
              {copy.sections.gettingStarted.steps.map((step) => (
                <li key={step.label}>
                  <strong>{step.label}:</strong> {step.text}
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* 2. Personal Data */}
        <section className="border-l-4 border-green-500 pl-4">
          <h2 className="text-lg font-semibold text-slate-900 mb-3 flex items-center gap-2">
            <UserIcon className="w-5 h-5 text-green-600" />
            {copy.sections.personalData.title}
          </h2>
          <div className="space-y-3 text-sm text-slate-700">
            <p>
              {copy.sections.personalData.intro}
            </p>
            <ul className="list-disc list-inside space-y-1">
              {copy.sections.personalData.details.map((item) => (
                <li key={item.label}>
                  <strong>{item.label}:</strong> {item.text}
                </li>
              ))}
            </ul>
            <p className="text-xs text-slate-500 italic mt-3">
              {copy.sections.personalData.note}
            </p>
          </div>
        </section>

        {/* 3. Reports & Evidence */}
        <section className="border-l-4 border-purple-500 pl-4">
          <h2 className="text-lg font-semibold text-slate-900 mb-3 flex items-center gap-2">
            <DocumentTextIcon className="w-5 h-5 text-purple-600" />
            {copy.sections.reportsEvidence.title}
          </h2>
          <div className="space-y-3 text-sm text-slate-700">
            <p>
              {copy.sections.reportsEvidence.intro}
            </p>
            <div className="bg-slate-50 rounded p-3 mt-2 space-y-2">
              {copy.sections.reportsEvidence.details.map((item) => (
                <p key={item.label}>
                  <strong>{item.label}:</strong> {item.text}
                </p>
              ))}
            </div>
            <p className="text-xs text-slate-500 italic mt-3">
              {copy.sections.reportsEvidence.note}
            </p>
          </div>
        </section>

        {/* 4. ZEBRA Items & Ratings */}
        <section className="border-l-4 border-orange-500 pl-4">
          <h2 className="text-lg font-semibold text-slate-900 mb-3 flex items-center gap-2">
            <CheckCircleIcon className="w-5 h-5 text-orange-600" />
            {copy.sections.itemsRatings.title}
          </h2>
          <div className="space-y-3 text-sm text-slate-700">
            <p>
              {copy.sections.itemsRatings.intro}
            </p>
            <div className="bg-slate-50 rounded p-3 mt-2 space-y-2">
              {copy.sections.itemsRatings.details.map((item) => (
                <div key={item.label}>
                  <p>
                    <strong>{item.label}:</strong>{" "}
                    {"text" in item ? item.text : ""}
                  </p>
                  {"subBullets" in item && item.subBullets && (
                    <ul className="list-disc list-inside ml-4 mt-1">
                      {item.subBullets.map((bullet: string) => (
                        <li key={bullet}>{bullet}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 5. Automatic Prediction */}
        <section className="border-l-4 border-red-500 pl-4">
          <h2 className="text-lg font-semibold text-slate-900 mb-3 flex items-center gap-2">
            <SparklesIcon className="w-5 h-5 text-red-600" />
            {copy.sections.autoAnalysis.title}
          </h2>
          <div className="space-y-3 text-sm text-slate-700">
            <p>
              {copy.sections.autoAnalysis.intro}
            </p>
            <div className="bg-blue-50 rounded p-3 mt-2 space-y-2">
              {copy.sections.autoAnalysis.details.map((item) => (
                <p key={item.label}>
                  <strong>{item.label}:</strong> {item.text}
                </p>
              ))}
            </div>
            <p className="text-xs text-slate-500 italic mt-3 flex items-center gap-1">
              <SparklesIcon className="w-3 h-3" />
              = {copy.sections.autoAnalysis.note}
            </p>
          </div>
        </section>

        {/* 6. Score Calculation */}
        <section className="border-l-4 border-indigo-500 pl-4">
          <h2 className="text-lg font-semibold text-slate-900 mb-3 flex items-center gap-2">
            <ChartBarIcon className="w-5 h-5 text-indigo-600" />
            {copy.sections.scoreCalc.title}
          </h2>
          <div className="space-y-3 text-sm text-slate-700">
            <p>
              {copy.sections.scoreCalc.intro}
            </p>
            <div className="bg-slate-50 rounded p-3 mt-2 space-y-2">
              {copy.sections.scoreCalc.details.map((item) => (
                <p key={item.label}>
                  <strong>{item.label}:</strong> {item.text}
                </p>
              ))}
            </div>
            <p className="text-xs text-slate-500 italic mt-3">
              {copy.sections.scoreCalc.note}
            </p>
          </div>
        </section>

        {/* 7. AI Summary */}
        <section className="border-l-4 border-teal-500 pl-4">
          <h2 className="text-lg font-semibold text-slate-900 mb-3 flex items-center gap-2">
            <SparklesIcon className="w-5 h-5 text-teal-600" />
            {copy.sections.aiSummary.title}
          </h2>
          <div className="space-y-3 text-sm text-slate-700">
            <p>
              {copy.sections.aiSummary.intro}
            </p>
            <div className="bg-blue-50 rounded p-3 mt-2 space-y-2">
              {copy.sections.aiSummary.details.map((item) => (
                <p key={item.label}>
                  <strong>{item.label}:</strong> {item.text}
                </p>
              ))}
            </div>
          </div>
        </section>

        {/* 8. Export & Import */}
        <section className="border-l-4 border-pink-500 pl-4">
          <h2 className="text-lg font-semibold text-slate-900 mb-3 flex items-center gap-2">
            <ArrowDownTrayIcon className="w-5 h-5 text-pink-600" />
            {copy.sections.exportImport.title}
          </h2>
          <div className="space-y-3 text-sm text-slate-700">
            <p>
              {copy.sections.exportImport.intro}
            </p>
            <div className="bg-slate-50 rounded p-3 mt-2 space-y-2">
              {copy.sections.exportImport.details.map((item) => (
                <p key={item.label}>
                  <strong>{item.label}:</strong> {item.text}
                </p>
              ))}
            </div>
            <p className="text-xs text-slate-500 italic mt-3">
              {copy.sections.exportImport.note}
            </p>
          </div>
        </section>

        {/* 9. Tips & Best Practices */}
        <section className="border-l-4 border-cyan-500 pl-4">
          <h2 className="text-lg font-semibold text-slate-900 mb-3 flex items-center gap-2">
            <LightBulbIcon className="w-5 h-5 text-cyan-600" />
            {copy.sections.tips.title}
          </h2>
          <div className="space-y-3 text-sm text-slate-700">
            <ul className="list-disc list-inside space-y-2">
              {copy.sections.tips.bullets.map((bullet) => (
                <li key={bullet}>{bullet}</li>
              ))}
            </ul>
          </div>
        </section>
      </div>

      {/* Footer */}
      <div className="border-t-2 border-slate-200 pt-4 text-xs text-slate-500">
        <p>
          {copy.footer}
        </p>
      </div>
    </div>
  );
};
