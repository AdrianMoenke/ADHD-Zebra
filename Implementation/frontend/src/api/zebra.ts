// frontend/src/api/zebra.ts
import { api, API_BASE_URL } from "./client";
import type {
  PredictionResponse,
  ReportPrediction,
  ReportScores,
  ScoreResponse,
  ScoreSummary,
  ZebraItem,
  ZebraItemResponse,
  ZeugnisInput,
  PdfReportRequest,
  CapabilitiesResponse,
  ExtractionResponse,
  ModelInfo,
  ModelCatalogResponse,
} from "../types/zebra_fix";

export async function getZebraItems(): Promise<ZebraItem[]> {
  const res = await api.get<ZebraItemResponse>("/schema/items");
  return res.data.items;
}

export async function getAvailableModels(): Promise<ModelInfo[]> {
  const res = await api.get<ModelCatalogResponse>("/models");
  if (res.data.model_infos && res.data.model_infos.length > 0) {
    return res.data.model_infos;
  }

  const fallback = res.data.models ?? [];
  const summaryDisabled = new Set(["dummy", "encoder", "t5"]);
  return fallback.map((id) => ({
    id,
    label: id,
    capabilities: {
      prediction: true,
      summary: !summaryDisabled.has(id),
      ocr: false,
    },
  }));
}

export async function getCapabilities(): Promise<CapabilitiesResponse> {
  const res = await api.get<CapabilitiesResponse>("/capabilities");
  return res.data;
}

export async function extractTextFromDocument(
  file: File,
  ocrModel?: string,
): Promise<ExtractionResponse> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await api.post<ExtractionResponse>("/extract-text", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    params: ocrModel ? { ocr_model: ocrModel } : undefined,
  });
  return res.data;
}

export async function predictReports(
  reports: ZeugnisInput[],
  model: string,
): Promise<ReportPrediction[]> {
  const res = await api.post<PredictionResponse>(`/predict?model=${model}`, {
    reports,
  });
  return res.data.reports;
}

export async function computeScore(
  reports: ReportScores[],
): Promise<ScoreSummary> {
  const res = await api.post<ScoreResponse>("/compute-score", { reports });
  return res.data.summary;
}

export async function exportPdf(payload: PdfReportRequest): Promise<Blob> {
  const res = await api.post("/export-pdf", payload, {
    responseType: "blob",
  });
  return res.data;
}

export interface SummaryRequest {
  items: Array<{
    item_id: string;
    label: string;
    rating: number;
    evidence: string[];
  }>;
  personal_data?: {
    patient_id?: string;
    vorname?: string;
    nachname?: string;
  };
  diagnosis?: string;
}

export async function generateSummary(
  payload: SummaryRequest,
  model: string,
): Promise<string> {
  const res = await api.post<{ summary: string }>(
    `/generate-summary?model=${model}`,
    payload,
  );
  return res.data.summary;
}

/**
 * Result from streaming prediction.
 */
export interface StreamingPredictionResult {
  report_id: string;
  items: Record<string, { rating: number; evidence: string[]; confidence?: number }>;
  reasoning?: {
    negative?: string;
    positive?: string;
  };
}

/**
 * Stream prediction tokens for a single report (dev mode feature).
 * Uses Server-Sent Events (SSE) to receive tokens as they are generated.
 * Returns the parsed prediction results when streaming completes.
 */
export async function predictReportStream(
  reportId: string,
  reportText: string,
  onToken: (phase: string, token: string) => void,
  onPhaseChange: (phase: string, status: string, useReasoning?: boolean) => void,
  useReasoning: boolean = false,
): Promise<StreamingPredictionResult | null> {
  const params = new URLSearchParams({ model: "qwen" });
  if (useReasoning) {
    params.append("use_reasoning", "true");
  }
  const response = await fetch(`${API_BASE_URL}/predict-stream?${params}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reports: [{ id: reportId, text: reportText }] }),
  });

  if (!response.ok) {
    throw new Error(`Streaming failed: ${response.statusText}`);
  }

  const reader = response.body?.getReader();
  if (!reader) throw new Error("No response body");

  const decoder = new TextDecoder();
  let buffer = "";
  let result: StreamingPredictionResult | null = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() || ""; // Keep incomplete line in buffer

    for (const line of lines) {
      if (line.startsWith("data: ")) {
        try {
          const data = JSON.parse(line.slice(6));
          if (data.token) {
            onToken(data.phase, data.token);
          } else if (data.status === "complete" && data.items) {
            // Final result with parsed items and optional reasoning
            result = {
              report_id: data.report_id,
              items: data.items,
              reasoning: data.reasoning,
            };
          } else if (data.status) {
            onPhaseChange(data.phase || "", data.status, data.use_reasoning);
          }
        } catch {
          // Ignore malformed JSON
        }
      }
    }
  }

  return result;
}
