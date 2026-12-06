# ADHS-Anamnese Analyse – Projektstruktur

> Für das bwCloud-Demo-Deployment siehe
> [`BWCLOUD_DEPLOYMENT.md`](BWCLOUD_DEPLOYMENT.md). Die Standarddatei
> `docker-compose.yml` ist für die interne HTTPS-Demo ohne Browser-Login ausgelegt;
> `docker-compose.dev.yml` enthält die bisherige lokale Entwicklungsumgebung.
>
> Für die reproduzierbare Qwen-Offline-Evaluation mit dem Excel-Datensatz siehe
> [`EVALUATION.md`](EVALUATION.md).
> Die satzbasierte Web-Pipeline (`sentence-v1`) bleibt dabei erhalten; parallel
> stehen die Ganztext-Baseline `report-v2` (V2.1), die robusten
> ID-basierten Evidenzpipelines `report-v2.2`, `report-v2.3`, `report-v2.4`
> und `report-v2.5`, die Variant-D-Ablation `report-v2.5.1` sowie deren
> Kompetenz-Präzisierung `report-v2.5.2` und Schweregrad-Kalibrierung
> `report-v2.5.3` bereit. Zusätzlich bleiben `report-v3.0` und die neue
> Entwicklungspipeline `report-v3.1` getrennt reproduzierbar.
> V2.5 bleibt als zweistufiges Experiment reproduzierbar. V2.5.1 bewertet
> den vollständigen ID-segmentierten Bericht in einer Stufe mit am offiziellen
> Markerleitfaden neu kalibrierter Symptomlogik. V2.5.2 behält diese
> Symptomarchitektur und begrenzt positive Kompetenzen wieder strikt auf das
> konkrete A-K-Gegenkriterium. V2.5.3 konkretisiert ausschließlich die
> kumulative Symptomklasse-2-Regel. Die genaue Testreihenfolge steht in
> [`VERSION_2_5_3.md`](VERSION_2_5_3.md). V3.0 trennt ratingfreie
> Evidenzextraktion, zwei überwachte ordinale Entscheidungen und selektive
> Konfliktadjudikation; Installation, Training und Lockbox-Prüfung stehen in
> [`VERSION_3_0.md`](VERSION_3_0.md). V3.1 ergänzt einen direkten
> Dreiklassen-Klassifikator, lernt beide ordinalen Hilfsentscheidungen auf
> allen Trainingszeilen und wählt eine Qwen-Konfliktentscheidung ausschließlich
> per Training-OOF-Ablation. Der gesperrte Ablauf steht in
> [`VERSION_3_1.md`](VERSION_3_1.md). V3.1.2 ergänzt einen standardmäßig
> deaktivierten Live-Adapter für die interaktive Midterm-Demo. Aktivierung,
> Artefaktprüfung und Rückschaltung sind in
> [`VERSION_3_1_2_DEMO_ADAPTER.md`](VERSION_3_1_2_DEMO_ADAPTER.md)
> dokumentiert.

```text
04_Implementation/
├── docker-compose.yml          # (Root-Ebene) Startet Backend & Frontend zusammen
│
├── backend/                    # Python / FastAPI
│   ├── Dockerfile
│   ├── requirements.txt        # Abhängigkeiten (FastAPI, PyTorch, Transformers, spaCy …)
│   │
│   └── app/
│       ├── main.py             # FastAPI-App, CORS-Konfiguration, Startup-Event
│       │
│       ├── api/
│       │   └── routes.py       # REST-Endpunkte: /upload, /session_status, /file_status,
│       │                       #   /results, /files/{id}/annotations/{id}, /system/llm_status
│       │
│       ├── schemas/
│       │   └── report.py       # Pydantic-Modelle (FileFormat, Annotation, AnalysisCategory,
│       │                       #   SymptomSubtype, SingleFileResult, AnalysisMetrics …)
│       │
│       ├── core/
│       │   ├── services.py     # Geschäftslogik: Dateiverarbeitung, In-Memory-Store,
│       │   │                   #   Aggregation, Annotation-Updates, Fortschritts-Callback
│       │   ├── labels.py       # Label-Definitionen & Mapping
│       │   └── max_pool_scoring.py  # Score-Berechnung (Symptom / Kompetenz)
│       │
│       └── ml/                 # KI-Modelle & Inferenz
│           ├── inference.py    # BERT-basierte Klassifizierung (ADHDBertInference)
│           ├── inference_llm.py # LLM-basierte Klassifizierung (KI-Toolbox)
│           ├── report_v3.py  # Evidenz-, Feature-, Ordinal- und Adjudikationsvertrag
│           ├── report_v31.py # Portabler V3.1-Dreiklassen-/Ordinalvertrag
│           ├── report_v31_adapter.py # optionaler V3.1-Live-Adapter
│           ├── spacy_setup.py  # spaCy-Modell-Laden mit Caching (de_core_news_sm)
│           ├── calc_score.py   # Score-Hilfsfunktionen
│           ├── pipeline.py     # ML-Pipeline-Definitionen
│           ├── spanclassifier.py  # Span-Klassifizierung
│           ├── spandetector.py    # Span-Erkennung
│           ├── training.py     # Trainings-Skripte
│           └── bert_finetuning/   # Fine-Tuning-Skripte
│               ├── train_adhd_bert.py
│               ├── test_model.py
│               └── analyze_error.py
│
└── frontend/                   # React 18 / Vite / TypeScript / Tailwind CSS
    ├── Dockerfile
    ├── package.json            # Dependencies (React, Recharts, Lucide, Joyride, jsPDF …)
    ├── vite.config.ts          # Dev-Server mit Proxy → Backend :8000
    ├── tsconfig.json
    ├── index.html
    │
    └── src/
        ├── main.tsx            # React-Einstiegspunkt
        ├── App.tsx             # Haupt-Komponente, View-State-Machine (LANDING → UPLOAD → REVIEW → RESULT)
        ├── types.ts            # Gemeinsame TypeScript-Interfaces
        ├── index.css / App.css # Globale Styles (Tailwind)
        │
        ├── contexts/
        │   └── TutorialContext.tsx  # React Context für Tutorial-Steuerung & Tab-Kommunikation
        │
        ├── hooks/
        │   ├── useAnalysisPipeline.ts  # Zentraler Hook: Upload, Polling, Ergebnisse, Reset
        │   └── useSessionHistory.ts    # Sitzungs-Persistenz via sessionStorage
        │
        ├── components/
        │   ├── Upload.tsx          # Datei-Upload mit Drag & Drop
        │   ├── Tutorial.tsx        # Geführte Tour (React Joyride + MutationObserver)
        │   ├── Header.tsx / Footer.tsx
        │   ├── Dashboard.tsx       # Landing-Page
        │   ├── HistoryPanel.tsx    # Overlay für gespeicherte Analyse-Sitzungen
        │   ├── Polling.tsx
        │   ├── AI_Usage_Page.tsx / Disclaimer_Page.tsx / Instruction_Page.tsx
        │   │
        │   ├── Review_page/
        │   │   ├── AnnotationReview.tsx   # Fortschrittsanzeige & Timer
        │   │   ├── FileReviewSection.tsx
        │   │   ├── ReviewItem.tsx
        │   │   └── AnnotationEdit.tsx     # Inline-Bearbeitung von Annotationen
        │   │
        │   └── Result_page/
        │       ├── Result.tsx             # Ergebnis-Dashboard (Sidebar + Tabs)
        │       └── result_components/
        │           ├── ResultSidebar.tsx
        │           ├── TopInsights.tsx / .css   # Radar-/Spinnendiagramm (inkl. Jahresvergleich)
        │           ├── overview/   → OverviewTab.tsx
        │           ├── details/    → DetailsTab.tsx, AnnotationDetails.tsx
        │           ├── statistics/ → StatisticsTab.tsx, CapsuleChart.tsx, DevelopmentChartSection.tsx, …
        │           └── export/     → ExportTab.tsx (PDF-Export)
        │
        └── utils/
            ├── ReportGenerator.ts     # PDF-Erstellung (jsPDF)
            ├── categoryLabel.ts       # Kategorie-Label-Mapping
            ├── fileUtils.ts           # Dateinamen-Parsing
            └── recalculateScores.ts   # Client-seitige Score-Neuberechnung
```

## Schnellstart (Lokal)

```bash
# Backend
cd 04_Implementation/backend
pip install -r requirements.txt
python -m spacy download de_core_news_sm
uvicorn app.main:app --reload --port 8000

# Frontend (neues Terminal)
cd 04_Implementation/frontend
npm install
npm run dev          # → http://localhost:5173
```

## Docker – lokale Entwicklung

```bash
docker compose -f docker-compose.dev.yml up --build   # Backend :8000, Frontend :5173
```

## Docker – bwCloud-Demo

Die Demo-Konfiguration benötigt `backend/.env` und `deploy.env`. Die vollständige
Klick-für-Klick-Anleitung steht in `BWCLOUD_DEPLOYMENT.md`.

```bash
cp backend/.env.example backend/.env
cp deploy.env.example deploy.env
docker compose config
docker compose build backend
docker compose build frontend
docker compose up -d
```

Die Web-App verwendet standardmäßig weiterhin die alte satzweise Pipeline.
Für den experimentellen V3.1-Midterm-Pfad müssen in `backend/.env`
`REPORT_PIPELINE=v31_demo`, `REPORT_V31_ALLOW_CANDIDATE=true` und der Pfad zum
bereits trainierten Kandidatenartefakt gesetzt werden. Details:
[`VERSION_3_1_2_DEMO_ADAPTER.md`](VERSION_3_1_2_DEMO_ADAPTER.md).

## API-Endpunkte (Backend)

| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| POST | `/api/upload` | Dateien hochladen (Query: `model_mode=bert\|llm`) |
| GET | `/api/session_status/{session_id}` | Batch-Status aller Dateien einer Sitzung |
| GET | `/api/file_status/{file_id}` | Einzelstatus einer Datei |
| GET | `/api/results/{session_id}` | Aggregierte Ergebnisse + Einzel-Ergebnisse |
| PUT | `/api/files/{file_id}/annotations/{annotation_id}` | Annotation bearbeiten → Score-Neuberechnung |
| GET | `/api/system/llm_status` | Erreichbarkeit der KI-Toolbox prüfen |

## Demo

Eine vollständige Video-Demonstration der Anwendung befindet sich unter:

📂 `05_Screencast/demo.mp4`
