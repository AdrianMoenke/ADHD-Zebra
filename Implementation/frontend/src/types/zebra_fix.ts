// frontend/src/types/zebra_fix.ts
export type Polarity = "N" | "P";

export interface ZebraItem {
  id: string;
  label: string;
  description: string;
  group: string;
  polarity: Polarity;
  allowed_values: number[];
  examples?: string[];
  rating_guidance?: Record<string, string>;
}

export interface ZebraItemResponse {
  items: ZebraItem[];
}

export interface ExtractionResponse {
  text: string;
  source: string;
  pages?: number;
  warnings: string[];
  filename?: string;
  mime_type?: string;
}

export interface CapabilitiesResponse {
  image_ocr_available: boolean;
  pdf_ocr_available: boolean;
  pdf_text_available: boolean;
  max_file_size_mb: number;
}

export interface ModelCapabilities {
  prediction: boolean;
  summary: boolean;
  ocr: boolean;
}

export interface ModelInfo {
  id: string;
  label: string;
  capabilities: ModelCapabilities;
}

export interface ModelCatalogResponse {
  models?: string[];
  model_infos?: ModelInfo[];
}

// ---------- Prediction (/predict) ----------

export interface ZeugnisInput {
  id: string;
  text: string;
}

/**
 * Rating + evidence for a single item.
 * Mirrors backend ItemResult.
 */
export interface ItemResult {
  rating: number;
  evidence: string[];
  confidence?: number; // 0.0-1.0, only from Qwen predictor
}

export interface ReportPrediction {
  report_id: string;
  items: Record<string, ItemResult>;
}

export interface PredictionRequest {
  reports: ZeugnisInput[];
}

export interface PredictionResponse {
  reports: ReportPrediction[];
}

// ---------- Scoring (/compute-score) ----------

export interface ReportScores {
  report_id: string;
  item_values: Record<string, number>;
}

export interface ScoreSummary {
  symptom_score: number;
  competence_score: number;
  combination_score: number;
  thresholds: {
    symptom: number;
    competence: number;
    combination: number;
    [key: string]: number;
  };
  flags: {
    symptom: boolean;
    competence: boolean;
    combination: boolean;
    [key: string]: boolean;
  };
  diagnosis: string;
  num_reports: number;
  counts: {
    clinical: number;
    subclinical: number;
    neurotypical: number;
  };
}

export interface ScoreResponse {
  summary: ScoreSummary;
}

// ---------- PDF export (/export-pdf) ----------

export interface PersonalData {
  patient_id: string;
  vorname: string;
  nachname: string;
  klasse: string;
  schule: string;
  foerderschwerpunkt: string;
  geschlecht: string;
  klasse_wiederholt: boolean;
}

export interface ReportMeta {
  zeugnisart: string;
  zeugnisart_custom?: string;
  halbjahr: string;
  schuljahr: string;
  schuljahr_custom?: string;
}

export interface PdfReportItem {
  report_id: string;
  name: string;
  text: string;
  meta?: ReportMeta;
  items: Record<string, ItemResult>;
}

export interface PdfReportSummary {
  diagnosis: string;
  symptom_score: number;
  competence_score: number;
  combination_score: number;
  num_reports: number;
  clinical_count: number;
  subclinical_count: number;
  neurotypical_count: number;
  symptom_cutoff: number;
  competence_cutoff: number;
  combination_cutoff: number;
  notes?: string;
  model_used?: string;
  llm_summary?: string;
}

export interface PdfReportRequest {
  reports: PdfReportItem[];
  summary: PdfReportSummary;
  personal_data?: PersonalData;
  language?: string;  // "de" or "en" - controls PDF language
}

// ---------- Session export/import ----------

export interface SavedSession {
  version: string;
  saved_at: string;
  model_used: string;
  personal_data: PersonalData;
  notes: string;
  llm_summary: string;
  reports: Zeugnis[];
  score?: ScoreSummary;
}

// ---------- Frontend only ----------

export interface Zeugnis {
  id: string;
  name: string;
  text: string;
  rawText?: string;
  extractionFileUrl?: string;
  extractionMime?: string;
  extraction?: {
    source: string;
    pages?: number;
    warnings?: string[];
    filename?: string;
    mime_type?: string;
  };
  meta: ReportMeta;
  itemValues: Record<string, number>;
  itemEvidence: Record<string, string[]>;
  itemConfidence?: Record<string, number>; // 0.0-1.0, only from Qwen predictor
}
