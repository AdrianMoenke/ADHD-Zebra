# ADHS-Anamnese – Frontend

React 18 · TypeScript · Vite · Tailwind CSS

## Voraussetzungen

- Node.js ≥ 18
- Backend läuft auf `http://localhost:8000` (wird über Vite-Proxy weitergeleitet)

## Installation & Start

```bash
npm install
npm run dev      # Dev-Server → http://localhost:5173
npm run build    # Produktions-Build
npm run lint     # ESLint-Prüfung
```

## Architektur

```text
src/
├── App.tsx                 # View-State-Machine: LANDING → UPLOAD → REVIEW → RESULT
├── types.ts                # Gemeinsame Interfaces (AnalysisFile, BatchStatusResponse …)
│
├── contexts/
│   └── TutorialContext.tsx  # React Context: Tutorial-Replay, Tab-Synchronisation
│
├── hooks/
│   ├── useAnalysisPipeline.ts  # Upload → Polling → Ergebnisse → Reset (zentraler Hook)
│   └── useSessionHistory.ts    # Sitzungs-Verlauf in sessionStorage
│
├── components/
│   ├── Upload.tsx              # Drag & Drop Datei-Upload
│   ├── Tutorial.tsx            # Guided Tour (React Joyride + MutationObserver)
│   ├── HistoryPanel.tsx        # Modal-Overlay: gespeicherte Sitzungen laden/löschen
│   ├── Dashboard.tsx           # Landing-Page
│   ├── Header.tsx / Footer.tsx # Navigation, Tutorial-Replay-Button
│   │
│   ├── Review_page/
│   │   ├── AnnotationReview.tsx    # Analyse-Fortschritt & Echtzeit-Timer
│   │   ├── FileReviewSection.tsx   # Dateien-Liste während Analyse
│   │   ├── ReviewItem.tsx          # Einzelne Annotation in der Review-Ansicht
│   │   └── AnnotationEdit.tsx      # Inline-Bearbeitung von Annotationen
│   │
│   └── Result_page/
│       ├── Result.tsx              # Dashboard-Layout (Sidebar + Tab-Content)
│       └── result_components/
│           ├── ResultSidebar.tsx    # Navigation: Übersicht / Details / Statistik / Export
│           ├── TopInsights.tsx      # Radar-Diagramm (gefiltert nach Jahr, Mehrjahres-Overlay)
│           ├── overview/           # OverviewTab – Zusammenfassung
│           ├── details/            # DetailsTab – Annotationen pro Datei
│           ├── statistics/         # StatisticsTab – Balken-/Kapsel-Charts, Entwicklungsverlauf
│           │   └── charts/         # CapsuleChart, DevelopmentChartSection, …
│           └── export/             # ExportTab – PDF-Report-Generierung
│
└── utils/
    ├── ReportGenerator.ts      # PDF-Erstellung (jsPDF + jspdf-autotable)
    ├── categoryLabel.ts        # Kategorie → Label-Mapping (DE)
    ├── fileUtils.ts            # Dateinamen-Parsing (Jahr, Halbjahr)
    └── recalculateScores.ts    # Client-seitige Score-Neuberechnung nach Annotation-Edit
```

## Wichtige Dependencies

| Paket | Zweck |
|-------|-------|
| `react` / `react-dom` | UI-Framework |
| `recharts` | Diagramme (Radar, Bar, Composed Charts) |
| `lucide-react` | Icon-Bibliothek |
| `react-joyride` | Geführte Tutorials |
| `jspdf` / `jspdf-autotable` | PDF-Export |
| `tailwindcss` | Utility-first CSS |
| `axios` | HTTP-Client (API-Aufrufe) |

## Proxy-Konfiguration

In `vite.config.ts` ist ein Proxy eingerichtet, der alle `/api`-Anfragen an das Backend weiterleitet:

```ts
proxy: {
  '/api': {
    target: process.env.API_TARGET || 'http://localhost:8000',
    changeOrigin: true,
  },
}
```

In Docker wird `API_TARGET` auf `http://backend:8000` gesetzt (siehe `docker-compose.yml`).
