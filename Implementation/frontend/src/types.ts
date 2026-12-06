// src/types.ts

// --- 1. Enums (Exakte Kopie der Python-Logik) ---

// this number specifies the confidence threshold for annotations to need manual approval
// annotations with a confidence below this threshold are marked as "is_manual_correction: true"
export const LOW_CONFIDENCE_THRESHOLD = 0.90;

// --- Review-Modi ---
// Der Clinician wählt nach der Analyse manuell, wie umfangreich er die
// Annotationen des Modells überprüfen möchte.
export type ReviewMode = 'quick' | 'prioritized' | 'full';

// Beim priorisierten Review werden mindestens so viele (die unsichersten)
// Annotationen zur Überprüfung vorgelegt – auch wenn weniger unter dem
// Confidence-Threshold liegen.
export const PRIORITIZED_MIN_REVIEW_COUNT = 5;

// Das schnelle Review bleibt gesperrt, bis dem Modell nach abgeschlossenen Tests genug vertraut werden kann.
export const QUICK_REVIEW_ENABLED = false;

export enum AnalysisCategory {
    // Hauptkategorien nach Studie
    SYMPTOM = "Symptom",
    COMPETENCE = "Competence",
    IRRELEVANT = "Irrelevant",

    // Deprecated / Legacy (Frontend Mapping required)
    INATTENTION = "Inattention",
    HYPERACTIVITY = "Hyperactivity",
    IMPULSIVITY = "Impulsivity"
}

export enum SymptomSubtype {
    // Unaufmerksamkeit (Inattention)
    A1A_CARELESS = "A1a",
    A1B_SUSTAINED = "A1b",
    A1C_LISTENING = "A1c",
    A1D_INSTRUCTIONS = "A1d",
    A1E_ORGANIZATION = "A1e",
    A1F_MENTAL_EFFORT = "A1f",
    A1G_LOSING_THINGS = "A1g",
    A1H_DISTRACTED = "A1h",
    A1I_FORGETFUL = "A1i",

    // Hyperaktivität / Impulsivität (H/I) - Bisher Top-Level, jetzt Subtype
    HYPERACTIVITY = "Hyperactivity",
    IMPULSIVITY = "Impulsivity",
}

export enum ValenceType {
    SYMPTOM = "symptom",      // 0-2 (Symtom)
    COMPETENCE = "competence", // 0-1 (Kompetenz)
    IRRELEVANT = "irrelevant"
}

// --- 2. Sub-Models ---

export interface Annotation {
    id: string;
    start_offset: number;
    end_offset: number;
    text_segment: string;
    category: AnalysisCategory;
    subcategory: string; // z.B. "A1a"
    subtype_candidates?: string[];
    type: ValenceType;
    severity: number;    // 0, 1, 2
    confidence: number;
    // Uncertainty Sampling: confidence = self_confidence, abgeschwächt um die Uneinigkeit
    // (1 − consistency). Die Rohwerte fehlen bei Analysen ohne Sampling.
    self_confidence?: number | null;
    consistency?: number | null;
    parse_failures?: number | null;
    n_samples?: number | null;
    is_manual_correction: boolean;
    // Original model predictions (set on first manual correction)
    original_category?: AnalysisCategory;
    original_subcategory?: string;
    is_confirmed?: boolean;
    original_severity?: number;
    original_type?: ValenceType;
}

export interface YearMetric {
    year: number;
    symptom_score: number;
    competence_score: number;
    integrated_index: number;
}

export interface AnalysisContent {
    full_text: string;
    annotations: Annotation[];
}


export interface SingleFileResult {
    file_id: string;
    filename: string;
    content: AnalysisContent;
    file_metrics: YearMetric;
}

export interface AnalysisFile {
    file_id: string;
    filename: string;
    status: 'pending' | 'running' | 'done' | 'failed';
    progress: number;
    result?: SingleFileResult; // Only present if status === 'done'
    year?: number;       // Metadata for display
    isHalfYear?: boolean; // Metadata for display
    isRepeating?: boolean; // Metadata for display
    error_message?: string; // Only present if status === 'failed'
}

export interface AnalysisMetrics {
    integrated_index: number;
    dominant_subtype: string;
    timeline: YearMetric[];
    avg_symptom_score: number;
    avg_competence_score: number;
}

export interface MultipleFileResult {
    file_results: SingleFileResult[];
}

// ... (Restliche Typen wie BatchResultResponse bleiben gleich)
export interface BatchResultResponse {
    upload_session_id: string;
    aggregated_metrics: AnalysisMetrics;
    file_results: SingleFileResult[];
}

// API response for upload endpoint
export interface UploadResponse {
    upload_session_id: string;
    message: string;
    file_ids: string[];
}

export interface SingleFileStatus {
    file_id: string;
    filename: string;
    status: 'pending' | 'running' | 'done' | 'failed';
    progress: number;
    error_message?: string;
}

// API response for status polling
export interface BatchStatusResponse {
    upload_session_id: string;
    overall_status: string;
    overall_progress: number;
    files: SingleFileStatus[];
}


//Filesencoding for upload
export interface UploadFileItem {
    id: string;
    file: File;
    year: number;        // Metadaten: Klasse 1-4 (0 = Bitte wählen)
    isHalfYear: boolean; // Metadaten: Halbjahr ja/nein
    isRepeating?: boolean; // Metadaten: Wiederholung
}

export interface UploadProps {
    onUpload: (items: UploadFileItem[]) => Promise<void>;
    onSelectionChange?: (hasFiles: boolean) => void;
    onBack: () => void;
    onImportSession?: (data: { files: AnalysisFile[], metrics: AnalysisMetrics }) => void;
    onShowInstruction?: () => void;
    onShowDisclaimer?: () => void;
    onShowAIUsage?: () => void;
}


export interface OcrExtractedFile {
  file_id: string;
  filename: string;
  extracted_text: string;
  year?: number;
  is_half_year?: boolean;
  is_repeating?: boolean;
}

export interface AnnotationUpdate {
    category?: string;
    subcategory?: string;
    severity?: number;
    type?: string;
    is_manual_correction?: boolean;
    is_confirmed?: boolean;
}

/** Manuell markierte Textpassage (Details-Tab); das Backend schneidet sie aus überlappenden Annotationen heraus. */
export interface AnnotationCreate {
    start_offset: number;
    end_offset: number;
    text_segment: string;
    category: string;
    subcategory: string;
    type: string;
    severity: number;
}