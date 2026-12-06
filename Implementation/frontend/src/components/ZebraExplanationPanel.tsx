// frontend/src/components/ZebraExplanationPanel.tsx

import React from "react";
import { useLanguage } from "../i18n";
import {
  InformationCircleIcon,
  ListBulletIcon,
  ChartBarIcon,
  LightBulbIcon,
} from "@heroicons/react/24/outline";

const ZEBRA_EXPLANATION_COPY = {
  de: {
    title: "ADHS-ZEBRA erklärt",
    lead:
      "Der ADHS-Zeugnis-Beurteilungs-Algorithmus (ZEBRA) fasst Hinweise aus Grundschulzeugnissen strukturiert zusammen, berechnet klare Scores und liefert eine schnelle, nachvollziehbare Entscheidungshilfe.",
    cards: [
      {
        title: "Zielsetzung",
        text: "Hilft bei der retrospektiven Diagnostik im Jugendalter, indem Grundschulzeugnisse systematisch auf ADHS-Hinweise geprüft werden.",
      },
      {
        title: "Zwei Perspektiven",
        text: "Symptome (Unaufmerksamkeit, Hyperaktivität/Impulsivität) und Kompetenzen (Aufmerksamkeit, altersangemessene Aktivität/Interaktion).",
      },
      {
        title: "Marker",
        text: "Klinische Marker = klare Symptomatik; subklinische Marker = abgeschwächte/relativierte Hinweise; Kompetenzen = Ressourcen, die gegengewichtet werden.",
      },
    ],
    methodTitle: "Wie funktioniert die Diagnostik?",
    methodBullets: [
      "Grundlage sind mehrere Grundschulzeugnisse; jedes Zeugnis wird einzeln bewertet.",
      "Symptom-Items orientieren sich an ICD-10/DSM-5 (Unaufmerksamkeit, Hyperaktivität/Impulsivität) und werden als klinisch, subklinisch oder nicht erwähnt markiert.",
      "Kompetenz-Items bilden das Gegenstück (Aufmerksamkeit, altersangemessene Aktivität/Interaktion) und zeigen vorhandene Ressourcen.",
      "Evidenzen sollten als direkte Zitate aus den Zeugnissen hinterlegt werden, um Bewertungen transparent zu machen.",
      "Ratingskala: Negative Items 0 = nicht erwähnt, 1 = subklinisch, 2 = klinisch. Positive Items 0 = nicht erwähnt/relativiert, 1 = Ressource klar beschrieben.",
    ],
    scoringTitle: "Auswertung und Scores",
    scoringBullets: [
      "Schritt 1: Alle Ratings über alle Zeugnisse aufsummieren (negativ = Symptome, positiv = Kompetenzen).",
      "Schritt 2: Symptom-Rohwert = klinische Marker (Wert 2) + subklinische Marker (Wert 1).",
      "Schritt 3: Kompetenz-Rohwert = positive/ressourcenorientierte Items mit Wert 1.",
      "Schritt 4: Symptomscore = Symptom-Rohwert ÷ Anzahl der ausgewerteten Zeugnisse.",
      "Schritt 5: Kompetenzscore = Kompetenz-Rohwert ÷ Anzahl der ausgewerteten Zeugnisse.",
      "Schritt 6: Kombinationsscore = Symptomscore − Kompetenzscore.",
      "Cut-offs (Studien-Preview): Symptomscore > 2,94; Kompetenzscore < 1,93; Kombinationsscore > 0,59.",
      "Interpretation: Grenzwert erfüllt → Hinweis auf ADHS (Kombinationsscore priorisiert); anderenfalls subklinische/keine Hinweise. Scores stützen die ärztliche Beurteilung, ersetzen sie aber nicht.",
    ],
    exampleTitle: "Beispielrechnung",
    exampleIntro: "Zwei Zeugnisse, Items sind bereits bewertet:",
    exampleSteps: [
      "Symptome: 3 klinische (Wert 2) + 2 subklinische (Wert 1) = Rohwert 5 → Symptomscore 5 ÷ 2 = 2,50.",
      "Kompetenzen: 2 Ressourcen-Items mit Wert 1 = Rohwert 2 → Kompetenzscore 2 ÷ 2 = 1,00.",
      "Kombination: 2,50 − 1,00 = 1,50. Das liegt über 0,59 (Cut-off), also Hinweis auf ADHS, obwohl der reine Symptomscore den Grenzwert 2,94 knapp verfehlt.",
      "Klinische Einordnung: Scores liefern eine strukturierte Evidenzlage; ergänzend Anamnese, Klinik und Komorbiditäten berücksichtigen.",
    ],
    usageTitle: "Praktische Nutzung im Tool",
    usageBullets: [
      "Personendaten und Zeugnisse erfassen, dann Items automatisch oder manuell bewerten.",
      "Evidenzen per Markierung im Zeugnistext hinzufügen; Mouseover auf Items zeigt die verknüpften Textstellen.",
      "Nach der Score-Berechnung können PDF und JSON exportiert werden; die KI-Zusammenfassung fasst Befunde kompakt zusammen.",
    ],
  },
  en: {
    title: "ZEBRA in a nutshell",
    lead:
      "The ZEBRA (school report assessment) algorithm turns primary school reports into transparent ADHD scores and a concise, reproducible decision aid.",
    cards: [
      {
        title: "Purpose",
        text: "Supports retrospective ADHD diagnostics in adolescents by systematically analysing primary school reports.",
      },
      {
        title: "Two perspectives",
        text: "Symptoms (inattention, hyperactivity/impulsivity) and competencies (attention, age-appropriate activity/interaction).",
      },
      {
        title: "Markers",
        text: "Clinical markers = clear symptom wording; subclinical markers = attenuated/qualified hints; competencies = resources that counterbalance symptoms.",
      },
    ],
    methodTitle: "How the diagnostic logic works",
    methodBullets: [
      "Multiple school reports are rated individually as the evidential base.",
      "Symptom items follow ICD-10/DSM-5 (inattention, hyperactivity/impulsivity) and are marked as clinical, subclinical, or not mentioned.",
      "Competence items mirror the positives (attention, age-appropriate activity/interaction) to capture existing resources.",
      "Evidence should be stored as direct quotes from the reports to keep ratings transparent.",
      "Rating scale: Negative items 0 = not mentioned, 1 = subclinical, 2 = clinical. Positive items 0 = not mentioned/qualified, 1 = clear resource.",
    ],
    scoringTitle: "Scoring and interpretation",
    scoringBullets: [
      "Step 1: Sum all ratings across reports (negatives = symptoms, positives = competencies).",
      "Step 2: Symptom raw = clinical markers (value 2) + subclinical markers (value 1).",
      "Step 3: Competence raw = positive/resource items rated 1.",
      "Step 4: Symptom score = symptom raw ÷ number of analysed reports.",
      "Step 5: Competence score = competence raw ÷ number of analysed reports.",
      "Step 6: Combination score = symptom score − competence score.",
      "Cut-offs (study preview): Symptom score > 2.94; competence score < 1.93; combination score > 0.59.",
      "Interpretation: Meeting a cutoff signals ADHD evidence (combination score prioritized); otherwise subclinical/no indication. Scores support but do not replace clinical judgement.",
    ],
    exampleTitle: "Worked example",
    exampleIntro: "Two reports, items already rated:",
    exampleSteps: [
      "Symptoms: 3 clinical (value 2) + 2 subclinical (value 1) = raw 5 → symptom score 5 ÷ 2 = 2.50.",
      "Competencies: 2 resource items rated 1 = raw 2 → competence score 2 ÷ 2 = 1.00.",
      "Combination: 2.50 − 1.00 = 1.50. Above 0.59 → supports ADHD, even though the pure symptom score is slightly below 2.94.",
      "Clinical read: scores provide structured evidence; integrate with history, clinical presentation, and comorbidities.",
    ],
    usageTitle: "Using it in the app",
    usageBullets: [
      "Enter personal data and reports, then rate items manually or via auto-prediction.",
      "Add evidence by highlighting report text; hover over items to see linked quotes.",
      "After scoring, export PDF/JSON; the AI summary condenses the key findings.",
    ],
  },
} as const;

export const ZebraExplanationPanel: React.FC = () => {
  const { uiLang } = useLanguage();
  const copy = ZEBRA_EXPLANATION_COPY[uiLang];

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-bold text-slate-900">
          {copy.title}
        </h1>
        <p className="text-sm text-slate-600 max-w-3xl">
          {copy.lead}
        </p>
      </header>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {copy.cards.map((card) => (
          <div
            key={card.title}
            className="rounded-xl border border-slate-200 bg-white shadow-sm p-4 space-y-2"
          >
            <div className="flex items-center gap-2">
              <InformationCircleIcon className="h-5 w-5 text-blue-600" />
              <h3 className="text-sm font-semibold text-slate-900">
                {card.title}
              </h3>
            </div>
            <p className="text-sm text-slate-700">
              {card.text}
            </p>
          </div>
        ))}
      </div>

      <section className="rounded-xl bg-slate-50 border border-slate-200 p-5 space-y-3">
        <div className="flex items-center gap-2">
          <ListBulletIcon className="h-5 w-5 text-slate-700" />
          <h2 className="text-lg font-semibold text-slate-900">
            {copy.methodTitle}
          </h2>
        </div>
        <ul className="list-disc list-inside space-y-2 text-sm text-slate-700">
          {copy.methodBullets.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>

      <section className="rounded-xl border border-blue-100 bg-blue-50 p-5 space-y-3">
        <div className="flex items-center gap-2">
          <ChartBarIcon className="h-5 w-5 text-blue-700" />
          <h2 className="text-lg font-semibold text-slate-900">
            {copy.scoringTitle}
          </h2>
        </div>
        <ul className="list-disc list-inside space-y-2 text-sm text-slate-700">
          {copy.scoringBullets.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>

      <section className="rounded-xl border border-orange-100 bg-orange-50 p-5 space-y-3">
        <div className="flex items-center gap-2">
          <InformationCircleIcon className="h-5 w-5 text-orange-600" />
          <h2 className="text-lg font-semibold text-slate-900">
            {copy.exampleTitle}
          </h2>
        </div>
        <p className="text-sm text-slate-700">
          {copy.exampleIntro}
        </p>
        <ul className="list-disc list-inside space-y-2 text-sm text-slate-700">
          {copy.exampleSteps.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>

      <section className="rounded-xl border border-emerald-100 bg-emerald-50 p-5 space-y-3">
        <div className="flex items-center gap-2">
          <LightBulbIcon className="h-5 w-5 text-emerald-700" />
          <h2 className="text-lg font-semibold text-slate-900">
            {copy.usageTitle}
          </h2>
        </div>
        <ul className="list-disc list-inside space-y-2 text-sm text-slate-700">
          {copy.usageBullets.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>
    </div>
  );
};
