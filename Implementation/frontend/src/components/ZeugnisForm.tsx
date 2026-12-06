// frontend/src/components/ZeugnisForm.tsx

import React, { useEffect, useState, useRef } from "react";
import type {
  ZebraItem,
  Zeugnis,
  ZeugnisInput,
  ReportScores,
  ScoreSummary,
  ItemResult,
  PdfReportRequest,
  PersonalData,
  SavedSession,
  ReportMeta,
  CapabilitiesResponse,
  ModelInfo,
} from "../types/zebra_fix";

import {
  getZebraItems,
  getAvailableModels,
  getCapabilities,
  predictReports,
  predictReportStream,
  computeScore,
  exportPdf,
  generateSummary,
  extractTextFromDocument,
} from "../api/zebra";

import { ZeugnisField } from "./ZeugnisField";
import { Stepper } from "./Stepper";
import { LanguageSelector } from "./LanguageSelector";
import { HelpPanel } from "./HelpPanel";
import { ZebraExplanationPanel } from "./ZebraExplanationPanel";
import { StreamingTokenDisplay } from "./StreamingTokenDisplay";
import { useLanguage } from "../i18n";
import { useDevMode } from "../utils/useDevMode";
import { useNotifications } from "../utils/useNotifications";
import {
  hasTextChangedSignificantly,
  createFormStateSnapshot,
  detectStateChanges,
  type FormStateSnapshot,
  type StateChanges,
} from "../utils/textComparison";

// Minimum character length for a report to be considered valid
const MIN_REPORT_LENGTH = 20;
const DEFAULT_MAX_UPLOAD_MB = 20;
const OPENAI_MODEL_PREFIX = "openai:";

type UploadState = {
  loading: boolean;
  error?: string;
  warnings?: string[];
};

const getPredictionModels = (models: ModelInfo[]): ModelInfo[] =>
  models.filter((m) => m.capabilities.prediction);

const getSummaryModels = (models: ModelInfo[]): ModelInfo[] =>
  models.filter((m) => m.capabilities.summary);

const getOcrModels = (models: ModelInfo[]): ModelInfo[] =>
  models.filter((m) => m.capabilities.ocr);

const pickPredictionModel = (models: ModelInfo[]): string => {
  const predictionModels = getPredictionModels(models);
  const nonDummy = predictionModels.find((m) => m.id !== "dummy");
  return nonDummy?.id ?? predictionModels[0]?.id ?? "dummy";
};

const pickSummaryModel = (models: ModelInfo[], preferred?: string): string => {
  const summaryModels = getSummaryModels(models);
  if (!summaryModels.length) return "";
  if (preferred && summaryModels.some((m) => m.id === preferred)) {
    return preferred;
  }
  return summaryModels[0].id;
};

const pickOcrModel = (models: ModelInfo[]): string => {
  const ocrModels = getOcrModels(models);
  return ocrModels[0]?.id ?? "";
};

/**
 * Main ZEBRA form component.
 *
 * Responsibilities:
 * - Load ZEBRA item metadata from the backend.
 * - Manage a dynamic list of school reports.
 * - Call the predictor (dummy or LLM) to prefill item ratings + evidence.
 * - Let the user edit ratings and evidence.
 * - Compute ZEBRA scores across all reports.
 * - Export a clinical style PDF containing reports, items, summary and notes.
 */
export const ZeugnisForm: React.FC = () => {
  // Translation hook - also get current language for PDF export
  const { t, uiLang } = useLanguage();
  const { isDevMode } = useDevMode();
  const { notify, requestPermission } = useNotifications();

  // ------------------------
  // Core state
  // ------------------------
  const [items, setItems] = useState<ZebraItem[]>([]);
  const [reports, setReports] = useState<Zeugnis[]>([]);
  const [score, setScore] = useState<ScoreSummary | null>(null);
  const [capabilities, setCapabilities] =
    useState<CapabilitiesResponse | null>(null);
  const [uploadStates, setUploadStates] = useState<Record<string, UploadState>>(
    {},
  );

  // Free text note that will also go into the PDF (Anmerkungen).
  const [notes, setNotes] = useState<string>("");

  // LLM-generated summary (editable)
  const [llmSummary, setLlmSummary] = useState<string>("");
  const [loadingSummary, setLoadingSummary] = useState(false);

  // Track the text content when summary was generated to detect outdated summaries
  const [summaryGeneratedFromText, setSummaryGeneratedFromText] = useState<string>("");
  const [summaryIsOutdated, setSummaryIsOutdated] = useState(false);

  // Track complete form state snapshot when summary is generated
  // Used to detect changes in report count, ratings, evidence, etc.
  const [summaryStateSnapshot, setSummaryStateSnapshot] = useState<FormStateSnapshot | null>(null);
  const [summaryStateChanges, setSummaryStateChanges] = useState<StateChanges | null>(null);

  // Personal data (Personenbezogene Daten)
  const [personalData, setPersonalData] = useState<PersonalData>({
    patient_id: "",
    vorname: "",
    nachname: "",
    klasse: "",
    schule: "",
    foerderschwerpunkt: "",
    geschlecht: "",
    klasse_wiederholt: false,
  });

  // ------------------------
  // UI state
  // ------------------------
  const [loadingItems, setLoadingItems] = useState(false);
  const [loadingPredict, setLoadingPredict] = useState(false);
  const [loadingScore, setLoadingScore] = useState(false);

  // Progress tracking for prediction
  // - `completed`: number of reports fully analyzed
  // - `processing`: 1-based index of report currently being analyzed
  // - `total`: total number of reports to analyze
  const [predictionProgress, setPredictionProgress] = useState<{
    completed: number;
    processing: number;
    total: number;
  } | null>(null);

  // Streaming token display (dev mode only)
  const [streamingTokens, setStreamingTokens] = useState("");
  const [streamingPhase, setStreamingPhase] = useState<
    "negative" | "positive" | "confidence" | ""
  >("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [useReasoning, setUseReasoning] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [model, setModel] = useState("dummy");
  const [summaryModel, setSummaryModel] = useState("");
  const [availableModels, setAvailableModels] = useState<ModelInfo[]>([]);
  const [ocrModel, setOcrModel] = useState("");
  const [lastUsedModel, setLastUsedModel] = useState<string>("");

  // Tab state: "form" for main analysis, "help" for documentation, "zebra" for diagnostic explainer
  const [activeTab, setActiveTab] = useState<"form" | "help" | "zebra">("form");

  const [currentStep, setCurrentStep] = useState(1);
  const [stepTransitioning, setStepTransitioning] = useState(false);

  // File input ref for JSON import
  const fileInputRef = useRef<HTMLInputElement>(null);

  const predictionModels = getPredictionModels(availableModels);
  const summaryModels = getSummaryModels(availableModels);
  const ocrModels = getOcrModels(availableModels);
  const usesPublicModel = [ocrModel, model, summaryModel].some(
    (value) => value && value.startsWith(OPENAI_MODEL_PREFIX),
  );

  // -------------------------------------------------------
  // Initial load: fetch ZEBRA items, models, and create first report
  // -------------------------------------------------------
  useEffect(() => {
    const load = async () => {
      try {
        setLoadingItems(true);
        
        // Fetch items and models in parallel
        const [data, models] = await Promise.all([
          getZebraItems(),
          getAvailableModels(),
        ]);
        
        setItems(data);
        setAvailableModels(models);

        const predictionOptions = getPredictionModels(models);
        const summaryOptions = getSummaryModels(models);
        const ocrOptions = getOcrModels(models);

        const preferredPrediction = pickPredictionModel(models);
        const preferredSummary = pickSummaryModel(models, preferredPrediction);
        const preferredOcr = pickOcrModel(models);

        setModel((prev) => {
          if (!predictionOptions.some((m) => m.id === prev) || prev === "dummy") {
            return preferredPrediction;
          }
          return prev;
        });
        setSummaryModel((prev) => {
          if (!summaryOptions.some((m) => m.id === prev) || prev === "dummy") {
            return preferredSummary;
          }
          return prev;
        });
        setOcrModel((prev) => {
          if (!prev || !ocrOptions.some((m) => m.id === prev)) {
            return preferredOcr;
          }
          return prev;
        });

        // First empty report with all item ids initialised to 0 and no evidence.
        const defaultValues = Object.fromEntries(data.map((i) => [i.id, 0]));
        const defaultEvidence = Object.fromEntries(
          data.map((i) => [i.id, [] as string[]]),
        );
        const defaultMeta: ReportMeta = {
          zeugnisart: "",
          halbjahr: "",
          schuljahr: "",
        };

        setReports([
          {
            id: `Z${Date.now()}`,
            name: "",
            text: "",
            rawText: "",
            extraction: undefined,
            meta: defaultMeta,
            itemValues: defaultValues,
            itemEvidence: defaultEvidence,
          },
        ]);
      } catch (err) {
        console.error(err);
        setError(t.errorLoadSchema);
      } finally {
        setLoadingItems(false);
      }
    };

    load();
  }, []);

  useEffect(() => {
    const loadCapabilities = async () => {
      try {
        const caps = await getCapabilities();
        setCapabilities(caps);
      } catch (err) {
        console.error(err);
        setCapabilities(null);
      }
    };

    loadCapabilities();
  }, []);

  useEffect(() => {
    if (isDevMode) {
      return;
    }
    const nextSummary = pickSummaryModel(availableModels, model);
    if (nextSummary !== summaryModel) {
      setSummaryModel(nextSummary);
    }
  }, [isDevMode, model, availableModels, summaryModel]);

  // -------------------------------------------------------
  // Monitor form state changes to detect if summary is outdated
  // -------------------------------------------------------
  useEffect(() => {
    // Only check if we have a summary and a snapshot from when it was generated
    if (!llmSummary || !summaryStateSnapshot) {
      return;
    }

    // Create current snapshot and compare
    const currentSnapshot = createFormStateSnapshot(reports);
    const changes = detectStateChanges(summaryStateSnapshot, currentSnapshot);

    // Update the changes tracker
    setSummaryStateChanges(changes);

    // Mark summary as outdated if ANY change was detected
    if (changes.anyChangeDetected) {
      setSummaryIsOutdated(true);
    }
  }, [reports, llmSummary, summaryStateSnapshot]);

  // -------------------------------------------------------
  // Helper: ensure every item has a numeric value (backend safety)
  // -------------------------------------------------------
  const ensureItemDefaults = (
    itemList: ZebraItem[],
    values: Record<string, number>,
  ): Record<string, number> => {
    const clone: Record<string, number> = { ...values };
    for (const item of itemList) {
      if (!(item.id in clone)) {
        clone[item.id] = 0;
      }
    }
    return clone;
  };

  // -------------------------------------------------------
  // Report CRUD helpers
  // -------------------------------------------------------

  /**
   * Add a new, empty report with all ZEBRA items initialised.
   */
  const addReport = () => {
    if (!items.length) return;

    const defaultValues = Object.fromEntries(items.map((i) => [i.id, 0]));
    const defaultEvidence = Object.fromEntries(
      items.map((i) => [i.id, [] as string[]]),
    );
    const defaultMeta: ReportMeta = {
      zeugnisart: "",
      halbjahr: "",
      schuljahr: "",
    };

    setReports((prev) => [
      ...prev,
      {
        id: `Z${Date.now()}_${prev.length + 1}`,
        name: "",
        text: "",
        rawText: "",
        extraction: undefined,
        meta: defaultMeta,
        itemValues: defaultValues,
        itemEvidence: defaultEvidence,
      },
    ]);
  };

  /**
   * Remove a report entirely.
   */
  const removeReport = (id: string) => {
    // Revoke Object URL to prevent memory leak
    const report = reports.find((r) => r.id === id);
    if (report?.extractionFileUrl) {
      URL.revokeObjectURL(report.extractionFileUrl);
    }
    setReports((prev) => prev.filter((r) => r.id !== id));
    setUploadStates((prev) => {
      const next = { ...prev };
      delete next[id];
      return next;
    });
  };

  /**
   * Update the name of a report.
   */
  const updateName = (reportId: string, name: string) => {
    setReports((prev) =>
      prev.map((r) => (r.id === reportId ? { ...r, name } : r)),
    );
  };

  /**
   * Update the meta info of a report.
   */
  const updateMeta = (reportId: string, meta: ReportMeta) => {
    setReports((prev) =>
      prev.map((r) => (r.id === reportId ? { ...r, meta } : r)),
    );
  };

  /**
   * Reset everything for a specific report: document, text, ratings, and evidence.
   */
  const resetReportRatings = (reportId: string) => {
    // Revoke Object URL to prevent memory leak
    const report = reports.find((r) => r.id === reportId);
    if (report?.extractionFileUrl) {
      URL.revokeObjectURL(report.extractionFileUrl);
    }

    setReports((prev) =>
      prev.map((r) => {
        if (r.id === reportId) {
          // Reset all item ratings to 0 and clear evidence
          const defaultValues = Object.fromEntries(
            items.map((i) => [i.id, 0])
          );
          const defaultEvidence = Object.fromEntries(
            items.map((i) => [i.id, [] as string[]])
          );
          return {
            ...r,
            // Clear document and text
            text: "",
            rawText: "",
            extractionFileUrl: undefined,
            extractionMime: undefined,
            extraction: undefined,
            // Clear ratings and evidence
            itemValues: defaultValues,
            itemEvidence: defaultEvidence,
          };
        }
        return r;
      }),
    );

    // Clear any upload state errors
    setUploadStates((prev) => {
      const next = { ...prev };
      delete next[reportId];
      return next;
    });
  };

  /**
   * Update the free text of a report.
   * Also checks if any generated summary is now outdated due to text changes.
   */
  const updateText = (reportId: string, text: string) => {
    setReports((prev) =>
      prev.map((r) => (r.id === reportId ? { ...r, text } : r)),
    );

    // Check if summary needs to be marked as outdated
    if (llmSummary && summaryGeneratedFromText) {
      const isOutdated = hasTextChangedSignificantly(summaryGeneratedFromText, text, 0.9);
      setSummaryIsOutdated(isOutdated);
    }
  };

  const updateUploadState = (reportId: string, next: Partial<UploadState>) => {
    setUploadStates((prev) => ({
      ...prev,
      [reportId]: {
        ...prev[reportId],
        ...next,
        loading: next.loading ?? prev[reportId]?.loading ?? false,
      },
    }));
  };

  const handleExtractText = async (reportId: string, file: File) => {
    const maxMb = capabilities?.max_file_size_mb ?? DEFAULT_MAX_UPLOAD_MB;
    const maxBytes = maxMb * 1024 * 1024;

    if (file.size > maxBytes) {
      updateUploadState(reportId, {
        error: `${t.uploadTooLarge} ${maxMb} MB.`,
        loading: false,
      });
      return;
    }

    updateUploadState(reportId, { loading: true, error: undefined, warnings: [] });
    try {
      const result = await extractTextFromDocument(
        file,
        ocrModel || undefined,
      );
      // Revoke old Object URL before creating new one to prevent memory leak
      const oldReport = reports.find((r) => r.id === reportId);
      if (oldReport?.extractionFileUrl) {
        URL.revokeObjectURL(oldReport.extractionFileUrl);
      }
      const fileUrl = URL.createObjectURL(file);
      setReports((prev) =>
        prev.map((r) =>
          r.id === reportId
            ? {
                ...r,
                text: result.text,
                rawText: result.text,
                extractionFileUrl: fileUrl,
                extractionMime: file.type || result.mime_type,
                extraction: {
                  source: result.source,
                  pages: result.pages,
                  warnings: result.warnings,
                  filename: result.filename,
                  mime_type: result.mime_type,
                },
              }
            : r,
        ),
      );
      updateUploadState(reportId, {
        loading: false,
        warnings: result.warnings,
      });
    } catch (err) {
      console.error(err);
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      updateUploadState(reportId, {
        loading: false,
        error: detail || t.uploadFailed,
      });
    }
  };

  /**
   * Update the numeric rating for a single item in a report.
   */
  const updateItemValue = (
    reportId: string,
    itemId: string,
    value: number,
  ) => {
    setReports((prev) =>
      prev.map((r) =>
        r.id === reportId
          ? {
              ...r,
              itemValues: {
                ...r.itemValues,
                [itemId]: value,
              },
            }
          : r,
      ),
    );
  };

  /**
   * Update the evidence snippets for a single item in a report.
   * Called from the ZebraControls evidence editor.
   */
  const updateEvidence = (
    reportId: string,
    itemId: string,
    snippets: string[],
  ) => {
    setReports((prev) =>
      prev.map((r) =>
        r.id === reportId
          ? {
              ...r,
              itemEvidence: {
                ...r.itemEvidence,
                [itemId]: snippets,
              },
            }
          : r,
      ),
    );
  };

  // -------------------------------------------------------
  // Prediction: call backend /predict with chosen model
  // -------------------------------------------------------
  const handlePredict = async (): Promise<boolean> => {
    // Request notification permission early (non-blocking)
    // This allows browser to show permission prompt while prediction runs
    requestPermission();

    try {
      setError(null);
      setLoadingPredict(true);
      setScore(null);
      setPredictionProgress(null);

      // Filter out empty/too-short reports
      const validReports = reports.filter(
        (r) => r.text.trim().length >= MIN_REPORT_LENGTH
      );

      if (validReports.length === 0) {
        setError(t.errorNoValidReports);
        return false;
      }

      // Set initial progress
      setPredictionProgress({ completed: 0, processing: 1, total: validReports.length });

      // Process reports one by one to show progress
      const allPredictions: Map<string, Record<string, ItemResult>> = new Map();

      for (let i = 0; i < validReports.length; i++) {
        const report = validReports[i];

        // Show which report is being processed (processing is 1-based)
        setPredictionProgress({ completed: i, processing: i + 1, total: validReports.length });

        // Use streaming in dev mode with qwen model
        if (isDevMode && model === "qwen") {
          setIsStreaming(true);
          setStreamingTokens("");
          setStreamingPhase("");

          const streamResult = await predictReportStream(
            report.id,
            report.text,
            (_phase, token) => {
              setStreamingTokens((prev) => prev + token);
            },
            (phase, status) => {
              if (status === "start") {
                setStreamingPhase(phase as "negative" | "positive" | "confidence");
                // Don't clear tokens for confidence phase (no streaming)
                if (phase !== "confidence") {
                  setStreamingTokens("");
                }
              }
            },
            useReasoning
          );

          setIsStreaming(false);
          setStreamingPhase("");

          // Use streaming results if available
          if (streamResult?.items) {
            allPredictions.set(streamResult.report_id, streamResult.items as Record<string, ItemResult>);
          }
        } else {
          // Regular non-streaming prediction
          const payload: ZeugnisInput[] = [{ id: report.id, text: report.text }];
          const predictions = await predictReports(payload, model);

          // Store the prediction
          if (predictions.length > 0) {
            allPredictions.set(predictions[0].report_id, predictions[0].items);
          }
        }

        // Update completed count after this report is done
        setPredictionProgress({ completed: i + 1, processing: i + 1, total: validReports.length });
      }
      
      // Track which model was used
      setLastUsedModel(model);

      // Merge predictions into current reports, keep structure stable.
      setReports((prev) =>
        prev.map((r) => {
          const predicted = allPredictions.get(r.id) as
            | Record<string, ItemResult>
            | undefined;

          if (!predicted) return r;

          const newValues: Record<string, number> = {};
          const newEvidence: Record<string, string[]> = {};
          const newConfidence: Record<string, number> = {};

          for (const item of items) {
            const res = predicted[item.id];
            if (res) {
              newValues[item.id] = res.rating;
              newEvidence[item.id] = res.evidence ?? [];
              if (res.confidence !== undefined && res.confidence !== null) {
                newConfidence[item.id] = res.confidence;
              }
            } else {
              newValues[item.id] = 0;
              newEvidence[item.id] = [];
            }
          }

          return {
            ...r,
            itemValues: newValues,
            itemEvidence: newEvidence,
            itemConfidence: Object.keys(newConfidence).length > 0 ? newConfidence : undefined,
          };
        }),
      );

      // Notify user if they switched tabs during prediction
      notify(t.notificationPredictionComplete ?? "Analysis complete", {
        body: t.notificationPredictionBody ?? "ZEBRA analysis has finished. Click to view results.",
        tag: "prediction-complete", // Prevents duplicate notifications
      });

      return true;
    } catch (err) {
      console.error(err);
      setError(t.errorPrediction);

      // Notify user of failure if they switched tabs
      notify(t.notificationPredictionFailed ?? "Analysis failed", {
        body: t.notificationPredictionFailedBody ?? "An error occurred during analysis. Please try again.",
        tag: "prediction-failed",
      });

      return false;
    } finally {
      setLoadingPredict(false);
      setPredictionProgress(null);
      setIsStreaming(false);
      setStreamingPhase("");
    }
  };

  // -------------------------------------------------------
  // Scoring: call backend /compute-score
  // -------------------------------------------------------
  const handleComputeScore = async (): Promise<boolean> => {
    try {
      setError(null);
      setLoadingScore(true);

      // Filter out empty/too-short reports
      const validReports = reports.filter(
        (r) => r.text.trim().length >= MIN_REPORT_LENGTH
      );

      if (validReports.length === 0) {
        setError(t.errorNoValidReports);
        return false;
      }

      const payload: ReportScores[] = validReports.map((r) => ({
        report_id: r.id,
        item_values: ensureItemDefaults(items, r.itemValues),
      }));

      const summary = await computeScore(payload);
      setScore(summary);
      return true;
    } catch (err) {
      console.error(err);
      setError(t.errorScore);
      return false;
    } finally {
      setLoadingScore(false);
    }
  };

  // -------------------------------------------------------
  // PDF export: send full edited data + notes to /export-pdf
  // -------------------------------------------------------
  const handleExportPdf = async () => {
    try {
      setError(null);

      if (!score) {
        setError(t.errorScoreFirst);
        return;
      }

      const s = score;

      const payload: PdfReportRequest = {
        reports: reports.map((r, idx) => ({
          report_id: r.id,
          name: r.name || `${t.report} ${idx + 1}`,
          text: r.text,
          meta: r.meta,
          items: Object.fromEntries(
            Object.entries(r.itemValues).map(([itemId, rating]) => [
              itemId,
              {
                rating,
                evidence: r.itemEvidence[itemId] ?? [],
              },
            ]),
          ),
        })),
        summary: {
          diagnosis: s.diagnosis,
          symptom_score: s.symptom_score,
          competence_score: s.competence_score,
          combination_score: s.combination_score,
          num_reports: s.num_reports,
          clinical_count: s.counts.clinical,
          subclinical_count: s.counts.subclinical,
          neurotypical_count: s.counts.neurotypical,
          symptom_cutoff: s.thresholds.symptom,
          competence_cutoff: s.thresholds.competence,
          combination_cutoff: s.thresholds.combination,
          notes,
          model_used: lastUsedModel,
          llm_summary: llmSummary,
        },
        personal_data: personalData,
        language: uiLang,  // Pass current UI language for PDF
      };

      const blob = await exportPdf(payload);

      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "zebra_report.pdf";
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      console.error(err);
      setError(t.errorPdfExport);
    }
  };

  // -------------------------------------------------------
  // LLM Summary generation
  // -------------------------------------------------------
  const handleGenerateSummary = async () => {
    try {
      setError(null);
      setLoadingSummary(true);

      if (!summaryModel) {
        setError(t.errorSummaryModel);
        return;
      }

      // Collect all items with rating > 0 and their evidence
      const ratedItems: Array<{
        item_id: string;
        label: string;
        rating: number;
        evidence: string[];
      }> = [];

      for (const r of reports) {
        for (const item of items) {
          const rating = r.itemValues[item.id] ?? 0;
          if (rating > 0) {
            const ev = r.itemEvidence[item.id] ?? [];
            ratedItems.push({
              item_id: item.id,
              label: item.label,
              rating,
              evidence: ev,
            });
          }
        }
      }

      if (ratedItems.length === 0) {
        setError(t.errorNoRatedItems);
        return;
      }

      const summary = await generateSummary(
        {
          items: ratedItems,
          personal_data: personalData,
          diagnosis: score?.diagnosis || "",
        },
        summaryModel,
      );

      setLlmSummary(summary);

      // Store the concatenated text from all reports at the time of summary generation
      // This allows us to detect if the text has changed significantly later
      const allText = reports.map((r) => r.text).join("\n\n");
      setSummaryGeneratedFromText(allText);

      // Also store a complete snapshot of the form state (reports, ratings, evidence)
      // for comprehensive change detection
      const stateSnapshot = createFormStateSnapshot(reports);
      setSummaryStateSnapshot(stateSnapshot);
      setSummaryStateChanges(null); // Reset changes tracker
      setSummaryIsOutdated(false);
    } catch (err) {
      console.error(err);
      setError(t.errorSummary);
    } finally {
      setLoadingSummary(false);
    }
  };

  // -------------------------------------------------------
  // JSON export: save current session to file
  // -------------------------------------------------------
  const handleExportJson = () => {
    const session: SavedSession = {
      version: "1.0",
      saved_at: new Date().toISOString(),
      model_used: lastUsedModel,
      personal_data: personalData,
      notes,
      llm_summary: llmSummary,
      reports,
      score: score || undefined,
    };

    const jsonStr = JSON.stringify(session, null, 2);
    const blob = new Blob([jsonStr], { type: "application/json" });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    
    // Generate filename with name if available
    const name = personalData.nachname || personalData.vorname || "session";
    const date = new Date().toISOString().split("T")[0];
    a.download = `zebra_${name}_${date}.json`;
    
    a.click();
    window.URL.revokeObjectURL(url);
  };

  // -------------------------------------------------------
  // JSON import: load session from file
  // -------------------------------------------------------
  const handleImportJson = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const content = e.target?.result as string;
        const session: SavedSession = JSON.parse(content);

        // Validate basic structure
        if (!session.version || !session.reports) {
          throw new Error("Invalid session file format");
        }

        // Restore all state
        const importedPersonal = session.personal_data || {};
        setPersonalData({
          patient_id: importedPersonal.patient_id || "",
          vorname: importedPersonal.vorname || "",
          nachname: importedPersonal.nachname || "",
          klasse: importedPersonal.klasse || "",
          schule: importedPersonal.schule || "",
          foerderschwerpunkt: importedPersonal.foerderschwerpunkt || "",
          geschlecht: importedPersonal.geschlecht || "",
          klasse_wiederholt: importedPersonal.klasse_wiederholt ?? false,
        });
        setNotes(session.notes || "");
        setLlmSummary(session.llm_summary || "");
        
        // Ensure all reports have name and meta fields (backwards compatibility)
        const reportsWithDefaults = session.reports.map((r) => ({
          ...r,
          name: r.name || "",
          rawText: r.rawText || "",
          extractionFileUrl: r.extractionFileUrl || "",
          extractionMime: r.extractionMime || r.extraction?.mime_type,
          extraction: r.extraction || undefined,
          meta: r.meta || {
            zeugnisart: "",
            halbjahr: "",
            schuljahr: "",
          },
        }));
        setReports(reportsWithDefaults);
        setUploadStates({});
        
        setScore(session.score || null);
        setLastUsedModel(session.model_used || "");

        // If the model from session is available, select it
        if (
          session.model_used &&
          predictionModels.some((m) => m.id === session.model_used)
        ) {
          setModel(session.model_used);
        }

        setError(null);
      } catch (err) {
        console.error(err);
        setError(t.errorImport);
      }
    };
    reader.readAsText(file);

    // Reset the input so the same file can be selected again
    event.target.value = "";
  };

  // -------------------------------------------------------
  // Derived values for UI score breakdown
  // -------------------------------------------------------
  const steps = [
    { title: t.step1Title, description: t.step1Desc },
    { title: t.step2Title, description: t.step2Desc },
    { title: t.step3Title, description: t.step3Desc },
  ];

  const canContinueStep1 = reports.some(
    (r) => r.text.trim().length >= MIN_REPORT_LENGTH,
  );
  const canContinueStep2 = canContinueStep1 && !loadingScore;

  let symptomRaw = 0;

  if (score) {
    symptomRaw = 2 * score.counts.clinical + score.counts.subclinical;
  }

  const goNextStep = () => {
    setCurrentStep((prev) => Math.min(prev + 1, steps.length));
  };

  const goPrevStep = () => {
    setCurrentStep((prev) => Math.max(prev - 1, 1));
  };

  const continueFromStep1WithPrediction = async () => {
    if (stepTransitioning || !canContinueStep1) return;
    setStepTransitioning(true);
    try {
      const predicted = await handlePredict();
      if (predicted) {
        goNextStep();
      }
    } finally {
      setStepTransitioning(false);
    }
  };

  const continueFromStep1WithoutPrediction = () => {
    if (stepTransitioning || !canContinueStep1 || loadingPredict) return;
    setStepTransitioning(true);
    goNextStep();
    setStepTransitioning(false);
  };

  const continueFromStep2 = async () => {
    if (stepTransitioning) return;
    setStepTransitioning(true);
    try {
      const scored = await handleComputeScore();
      if (scored) {
        goNextStep();
      }
    } finally {
      setStepTransitioning(false);
    }
  };

  // -------------------------------------------------------
  // Render
  // -------------------------------------------------------
  return (
    <div className="max-w-[1600px] mx-auto px-6 space-y-6">
      {(stepTransitioning || loadingPredict) && (
        <div className="fixed inset-0 bg-slate-900/30 backdrop-blur-sm z-50 flex items-center justify-center px-4">
          <div className={`bg-white shadow-2xl rounded-2xl px-6 py-5 w-full flex flex-col gap-4 ${isDevMode && isStreaming ? "max-w-lg" : "max-w-md"}`}>
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 rounded-full border-4 border-blue-200 border-t-blue-600 animate-spin" />
              <div className="flex-1">
                <p className="text-base font-semibold text-slate-900">
                  {t.processingReport}
                </p>
                <p className="text-sm text-slate-600">
                  {predictionProgress
                    ? `${predictionProgress.processing} ${t.of} ${predictionProgress.total}`
                    : t.aiAnalyzing}
                </p>
              </div>
            </div>

            {/* Token streaming display (dev mode only) */}
            {isDevMode && isStreaming && (
              <StreamingTokenDisplay
                tokens={streamingTokens}
                phase={streamingPhase}
                isActive={isStreaming}
                useReasoning={useReasoning}
              />
            )}
          </div>
        </div>
      )}

      {/* Header */}
      <header className="space-y-2 pt-2">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div>
            <h1 className="text-3xl font-bold text-slate-900">
              {t.appTitle}
            </h1>
            <p className="text-sm text-slate-600 max-w-2xl mt-1">
              {t.appDescription}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setActiveTab("zebra")}
              className="px-3 py-1.5 rounded-lg text-xs font-medium border border-blue-200 bg-blue-50 text-blue-700 hover:bg-blue-100 transition-colors"
            >
              {t.whatIsZebra}
            </button>
            {isDevMode && (
              <span className="text-xs font-semibold px-2 py-1 rounded-full bg-slate-900 text-white">
                DEV
              </span>
            )}
            <LanguageSelector />
          </div>
        </div>
      </header>

      {/* Tab Navigation */}
      <div className="flex gap-4 border-b border-slate-200">
        <button
          onClick={() => setActiveTab("form")}
          className={`px-4 py-3 font-medium text-sm transition-colors ${
            activeTab === "form"
              ? "border-b-2 border-blue-600 text-blue-600"
              : "text-slate-600 hover:text-slate-900"
          }`}
        >
          {t.formTab}
        </button>
        <button
          onClick={() => setActiveTab("help")}
          className={`px-4 py-3 font-medium text-sm transition-colors ${
            activeTab === "help"
              ? "border-b-2 border-blue-600 text-blue-600"
              : "text-slate-600 hover:text-slate-900"
          }`}
        >
          {t.helpTab}
        </button>
        <button
          onClick={() => setActiveTab("zebra")}
          className={`px-4 py-3 font-medium text-sm transition-colors ${
            activeTab === "zebra"
              ? "border-b-2 border-blue-600 text-blue-600"
              : "text-slate-600 hover:text-slate-900"
          }`}
        >
          {t.zebraExplanationTab}
        </button>
      </div>

      {/* Help Tab Content */}
      {activeTab === "help" && (
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <HelpPanel />
        </div>
      )}

      {/* ZEBRA Explanation Content */}
      {activeTab === "zebra" && (
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <ZebraExplanationPanel />
        </div>
      )}

      {/* Form Tab Content (conditional rendering) */}
      {activeTab === "form" && (
        <>
          {/* Loading indicator for initial schema fetch */}
          {loadingItems && (
            <p className="text-sm text-slate-600">{t.loadingSchema}</p>
          )}

          {/* Error Panel */}
          {error && (
            <div className="border border-red-300 bg-red-50 text-red-800 px-3 py-2 rounded-lg text-sm">
              {error}
            </div>
          )}

          <div className="bg-white rounded-2xl p-4 shadow-sm">
            <Stepper steps={steps} currentStep={currentStep} />
          </div>

          {usesPublicModel && (
            <div className="border border-amber-300 bg-amber-50 text-amber-900 rounded-2xl px-4 py-3">
              <p className="text-sm font-semibold">
                {t.publicModelWarningTitle}
              </p>
              <p className="text-xs mt-1">
                {t.publicModelWarningText}
              </p>
            </div>
          )}

          {currentStep === 1 && (
            <section className="space-y-6">
              <div>
                <p className="text-xs text-slate-500">
                  {t.stepLabel} 1 {t.of} {steps.length}
                </p>
                <h2 className="text-lg font-semibold text-slate-900">
                  {t.step1Title}
                </h2>
              </div>

              {isDevMode && (
                <section className="border rounded-2xl p-4 bg-slate-50 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-900">
                      {t.devSettingsTitle}
                    </h3>
                    <span className="text-xs text-slate-500">
                      {t.devSettingsDesc}
                    </span>
                  </div>

                  <div className="grid gap-3 md:grid-cols-3">
                    <div className="flex flex-col gap-1">
                      <label className="text-xs font-medium text-slate-600">
                        {t.predictionModel}
                      </label>
                      <select
                        value={model}
                        onChange={(e) => setModel(e.target.value)}
                        className="border rounded-lg px-2 py-1 text-sm"
                      >
                        {predictionModels.map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="flex flex-col gap-1">
                      <label className="text-xs font-medium text-slate-600">
                        {t.summaryModel}
                      </label>
                      <select
                        value={summaryModel}
                        onChange={(e) => setSummaryModel(e.target.value)}
                        className="border rounded-lg px-2 py-1 text-sm"
                        disabled={summaryModels.length === 0}
                      >
                        {summaryModels.length === 0 ? (
                          <option value="">{t.summaryModelUnavailable}</option>
                        ) : (
                          summaryModels.map((m) => (
                            <option key={m.id} value={m.id}>
                              {m.label}
                            </option>
                          ))
                        )}
                      </select>
                    </div>

                    <div className="flex flex-col gap-1">
                      <label className="text-xs font-medium text-slate-600">
                        {t.ocrModel}
                      </label>
                      <select
                        value={ocrModel}
                        onChange={(e) => setOcrModel(e.target.value)}
                        className="border rounded-lg px-2 py-1 text-sm"
                        disabled={ocrModels.length === 0}
                      >
                        {ocrModels.length === 0 ? (
                          <option value="">{t.ocrModelUnavailable}</option>
                        ) : (
                          ocrModels.map((m) => (
                            <option key={m.id} value={m.id}>
                              {m.label}
                            </option>
                          ))
                        )}
                      </select>
                      <span className="text-xs text-slate-500">
                        {t.ocrModelHint}
                      </span>
                    </div>
                  </div>

                  {/* Reasoning toggle (only for Qwen model) */}
                  {model === "qwen" && (
                    <div className="flex items-center gap-2 pt-2">
                      <label className="relative inline-flex items-center cursor-pointer">
                        <input
                          type="checkbox"
                          checked={useReasoning}
                          onChange={(e) => setUseReasoning(e.target.checked)}
                          className="sr-only peer"
                        />
                        <div className="w-9 h-5 bg-slate-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-blue-300 rounded-full peer peer-checked:after:translate-x-full rtl:peer-checked:after:-translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:start-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-blue-600"></div>
                      </label>
                      <span className="text-xs font-medium text-slate-700">
                        {t.reasoningMode}
                      </span>
                      <span className="text-xs text-amber-600 font-medium">
                        ({t.reasoningModeWarning})
                      </span>
                    </div>
                  )}

                  <div className="flex flex-wrap gap-3">
                    <button
                      type="button"
                      className="px-3 py-2 rounded-lg border text-sm bg-amber-600 text-white hover:bg-amber-700"
                      onClick={handleExportJson}
                    >
                      {t.exportJson}
                    </button>

                    <button
                      type="button"
                      className="px-3 py-2 rounded-lg border text-sm bg-slate-600 text-white hover:bg-slate-700"
                      onClick={() => fileInputRef.current?.click()}
                    >
                      {t.importJson}
                    </button>

                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".json"
                      onChange={handleImportJson}
                      className="hidden"
                    />
                  </div>

                  {lastUsedModel && (
                    <p className="text-xs text-slate-500">
                      {t.lastModel}: <span className="font-medium">{lastUsedModel}</span>
                    </p>
                  )}
                </section>
              )}

              {/* Personal Data Section */}
              <section className="border rounded-2xl p-4 bg-white shadow-sm space-y-4">
                <h2 className="text-base font-semibold text-slate-900">
                  {t.personalData}
                </h2>

                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  <div className="flex flex-col">
                    <label className="text-sm font-medium mb-1">{t.firstName}</label>
                    <input
                      type="text"
                      className="border rounded-lg px-3 py-2 text-sm"
                      placeholder={t.firstName}
                      value={personalData.vorname}
                      onChange={(e) =>
                        setPersonalData((p) => ({ ...p, vorname: e.target.value }))
                      }
                    />
                  </div>

                  <div className="flex flex-col">
                    <label className="text-sm font-medium mb-1">{t.lastName}</label>
                    <input
                      type="text"
                      className="border rounded-lg px-3 py-2 text-sm"
                      placeholder={t.lastName}
                      value={personalData.nachname}
                      onChange={(e) =>
                        setPersonalData((p) => ({ ...p, nachname: e.target.value }))
                      }
                    />
                  </div>

                  <div className="flex flex-col">
                    <label className="text-sm font-medium mb-1">{t.patientId}</label>
                    <input
                      type="text"
                      className="border rounded-lg px-3 py-2 text-sm"
                      placeholder={t.patientIdPlaceholder}
                      value={personalData.patient_id}
                      onChange={(e) =>
                        setPersonalData((p) => ({ ...p, patient_id: e.target.value }))
                      }
                    />
                    <span className="text-xs text-slate-500 mt-1">
                      {t.patientIdHint}
                    </span>
                  </div>

                  <div className="flex flex-col">
                    <label className="text-sm font-medium mb-1">{t.classLabel}</label>
                    <input
                      type="text"
                      className="border rounded-lg px-3 py-2 text-sm"
                      placeholder="z.B. 3a"
                      value={personalData.klasse}
                      onChange={(e) =>
                        setPersonalData((p) => ({ ...p, klasse: e.target.value }))
                      }
                    />
                  </div>

                  <div className="flex flex-col">
                    <label className="text-sm font-medium mb-1">{t.school}</label>
                    <input
                      type="text"
                      className="border rounded-lg px-3 py-2 text-sm"
                      placeholder={t.school}
                      value={personalData.schule}
                      onChange={(e) =>
                        setPersonalData((p) => ({ ...p, schule: e.target.value }))
                      }
                    />
                  </div>

                  <div className="flex flex-col">
                    <label className="text-sm font-medium mb-1">{t.supportFocus}</label>
                    <input
                      type="text"
                      className="border rounded-lg px-3 py-2 text-sm"
                      placeholder="z.B. Lernen, ESE, ..."
                      value={personalData.foerderschwerpunkt}
                      onChange={(e) =>
                        setPersonalData((p) => ({ ...p, foerderschwerpunkt: e.target.value }))
                      }
                    />
                  </div>

                  <div className="flex flex-col">
                    <label className="text-sm font-medium mb-1">{t.gender}</label>
                    <select
                      className="border rounded-lg px-3 py-2 text-sm"
                      value={personalData.geschlecht}
                      onChange={(e) =>
                        setPersonalData((p) => ({ ...p, geschlecht: e.target.value }))
                      }
                    >
                      <option value="">{t.genderSelect}</option>
                      <option value="männlich">{t.genderMale}</option>
                      <option value="weiblich">{t.genderFemale}</option>
                      <option value="divers">{t.genderDiverse}</option>
                    </select>
                  </div>

                  <div className="flex items-center gap-2 sm:col-span-2 lg:col-span-3 pt-2">
                    <input
                      type="checkbox"
                      id="klasse_wiederholt"
                      className="w-4 h-4"
                      checked={personalData.klasse_wiederholt}
                      onChange={(e) =>
                        setPersonalData((p) => ({ ...p, klasse_wiederholt: e.target.checked }))
                      }
                    />
                    <label htmlFor="klasse_wiederholt" className="text-sm font-medium">
                      {t.classRepeated}
                    </label>
                  </div>
                </div>
              </section>

              {/* Reports */}
              <div className="space-y-4">
                {reports.map((r, idx) => (
                  <ZeugnisField
                    key={r.id}
                    index={idx}
                    zeugnis={r}
                    items={items}
                    onTextChange={updateText}
                    onNameChange={updateName}
                    onMetaChange={updateMeta}
                    onItemChange={updateItemValue}
                    onEvidenceChange={updateEvidence}
                    onRemove={removeReport}
                    onResetRatings={resetReportRatings}
                    onExtractText={handleExtractText}
                    uploadState={uploadStates[r.id]}
                    capabilities={capabilities}
                    showControls={false}
                    showMeta
                    showTextTabs={false}
                    splitUpload
                    showOriginalPreview
                  />
                ))}
              </div>

              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  className="px-3 py-2 rounded-lg border text-sm bg-white hover:bg-slate-50"
                  onClick={addReport}
                  disabled={!items.length}
                >
                  {t.addReport}
                </button>
              </div>

              <div className="flex flex-col gap-2 border-t border-slate-200 pt-4">
                <div className="flex items-center justify-between gap-3 flex-wrap">
                  <p className="text-xs text-slate-500">
                    {t.predictionHint}
                  </p>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      className="px-3 py-2 rounded-lg border text-sm bg-white hover:bg-slate-50 disabled:opacity-50"
                      onClick={continueFromStep1WithoutPrediction}
                      disabled={!canContinueStep1 || stepTransitioning || loadingPredict}
                    >
                      {t.continueWithoutPrediction}
                    </button>
                    <button
                      type="button"
                      className="px-4 py-2 rounded-lg text-sm bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60 shadow-sm"
                      onClick={continueFromStep1WithPrediction}
                      disabled={!canContinueStep1 || stepTransitioning || loadingPredict}
                    >
                      {loadingPredict ? t.predicting : t.continueWithPrediction}
                    </button>
                  </div>
                </div>
              </div>
            </section>
          )}

          {currentStep === 2 && (
            <section className="space-y-6">
              <div>
                <p className="text-xs text-slate-500">
                  {t.stepLabel} 2 {t.of} {steps.length}
                </p>
                <h2 className="text-lg font-semibold text-slate-900">
                  {t.step2Title}
                </h2>
              </div>

              {/* Auto-fill button and hint - moved to top */}
              <div className="flex flex-wrap gap-3 items-center">
                <button
                  type="button"
                  className="px-3 py-2 rounded-lg border text-sm bg-gradient-to-r from-blue-600 to-purple-600 text-white hover:from-blue-700 hover:to-purple-700 disabled:opacity-60 shadow-sm min-w-[200px]"
                  onClick={handlePredict}
                  disabled={loadingPredict || !reports.length}
                >
                  {loadingPredict && predictionProgress
                    ? `${t.processingReport} ${predictionProgress.processing} ${t.of} ${predictionProgress.total}...`
                    : loadingPredict
                    ? t.predicting
                    : t.autoPredict}
                </button>
                <p className="text-xs text-slate-600 flex items-center gap-2">
                  <span className="inline-block w-2 h-2 rounded-full bg-amber-400" />
                  {t.autoPredictOverwrite}
                </p>
              </div>

              {/* Progress bar for LLM prediction */}
              {loadingPredict && predictionProgress && (
                <div className="bg-gradient-to-r from-blue-50 to-purple-50 border border-blue-200 rounded-xl p-4 space-y-2">
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-medium text-slate-700">
                      {t.processingReport} {predictionProgress.processing} {t.of} {predictionProgress.total}
                    </span>
                    <span className="text-slate-500">
                      {Math.round((predictionProgress.completed / predictionProgress.total) * 100)}%
                    </span>
                  </div>
                  <div className="w-full bg-slate-200 rounded-full h-3 overflow-hidden">
                    <div
                      className="bg-gradient-to-r from-blue-500 to-purple-500 h-3 rounded-full transition-all duration-300 ease-out"
                      style={{
                        width: `${(predictionProgress.completed / predictionProgress.total) * 100}%`,
                      }}
                    />
                  </div>
                  <p className="text-xs text-slate-500 animate-pulse">
                    {t.aiAnalyzing}
                  </p>
                </div>
              )}

              <div className="space-y-4">
                {reports.map((r, idx) => (
                  <ZeugnisField
                    key={r.id}
                    index={idx}
                    zeugnis={r}
                    items={items}
                  onTextChange={updateText}
                  onNameChange={updateName}
                  onMetaChange={updateMeta}
                  onItemChange={updateItemValue}
                  onEvidenceChange={updateEvidence}
                  onRemove={removeReport}
                  onResetRatings={resetReportRatings}
                  showUpload={false}
                  showControls
                  showMeta={false}
                  showTextTabs={false}
                />
              ))}
              </div>

              <div className="flex items-center justify-between border-t border-slate-200 pt-4">
                <button
                  type="button"
                  className="px-3 py-2 rounded-lg border text-sm bg-white hover:bg-slate-50"
                  onClick={goPrevStep}
                >
                  {t.back}
                </button>
                <button
                  type="button"
                  className="px-4 py-2 rounded-lg text-sm bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60"
                  onClick={continueFromStep2}
                  disabled={!canContinueStep2 || stepTransitioning}
                >
                  {t.continue}
                </button>
              </div>
            </section>
          )}

          {currentStep === 3 && (
            <section className="space-y-6">
              <div>
                <p className="text-xs text-slate-500">
                  {t.stepLabel} 3 {t.of} {steps.length}
                </p>
                <h2 className="text-lg font-semibold text-slate-900">
                  {t.resultsHeadline}
                </h2>
              </div>

              {/* Disclaimer & Reference */}
              <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 space-y-1">
                <p className="text-xs text-slate-600">
                  {t.resultsDisclaimer}
                </p>
                <p className="text-xs text-slate-400 italic">
                  {t.resultsReference}
                </p>
              </div>

              {/* Score output - Redesigned Visual Dashboard */}
              {score && (() => {
                // Determine diagnosis styling
                const diagnosisConfig = {
                  "Verdacht auf ADHS": {
                    gradient: "from-red-50 to-red-100",
                    border: "border-red-300",
                    icon: "text-red-600",
                    title: "text-red-900",
                    badge: "bg-red-600",
                  },
                  "Subklinische Hinweise auf ADHS": {
                    gradient: "from-amber-50 to-amber-100",
                    border: "border-amber-300",
                    icon: "text-amber-600",
                    title: "text-amber-900",
                    badge: "bg-amber-500",
                  },
                  "Kein Verdacht auf ADHS": {
                    gradient: "from-emerald-50 to-emerald-100",
                    border: "border-emerald-300",
                    icon: "text-emerald-600",
                    title: "text-emerald-900",
                    badge: "bg-emerald-600",
                  },
                }[score.diagnosis] || {
                  gradient: "from-slate-50 to-slate-100",
                  border: "border-slate-300",
                  icon: "text-slate-600",
                  title: "text-slate-900",
                  badge: "bg-slate-600",
                };

                // Count met criteria
                const metCount = [score.flags.symptom, score.flags.competence, score.flags.combination].filter(Boolean).length;
                const criteriaText = metCount === 3 ? t.allCriteriaMet : metCount > 0 ? t.someCriteriaMet : t.noCriteriaMet;

                // Score gauge renderer
                const renderGauge = (
                  label: string,
                  value: number,
                  threshold: number,
                  maxValue: number,
                  isInverted: boolean,
                  flag: boolean
                ) => {
                  const percentage = Math.min((value / maxValue) * 100, 100);
                  const thresholdPct = (threshold / maxValue) * 100;
                  const isExceeded = flag;

                  return (
                    <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm">
                      <div className="flex justify-between items-baseline mb-3">
                        <span className="text-base font-semibold text-slate-800">{label}</span>
                        <span className={`text-2xl font-bold ${isExceeded ? "text-red-600" : "text-emerald-600"}`}>
                          {value.toFixed(2)}
                        </span>
                      </div>

                      {/* Progress bar */}
                      <div className="relative h-4 bg-slate-100 rounded-full overflow-visible">
                        <div
                          className={`absolute h-full rounded-full transition-all duration-500 ${
                            isExceeded
                              ? "bg-gradient-to-r from-red-400 to-red-500"
                              : "bg-gradient-to-r from-emerald-400 to-emerald-500"
                          }`}
                          style={{ width: `${percentage}%` }}
                        />
                        {/* Threshold marker */}
                        <div
                          className="absolute top-0 bottom-0 w-0.5 bg-slate-700 z-10"
                          style={{ left: `${thresholdPct}%` }}
                        >
                          <div className="absolute -top-5 left-1/2 -translate-x-1/2 text-[10px] text-slate-500 whitespace-nowrap">
                            {isInverted ? "<" : ">"}{threshold}
                          </div>
                        </div>
                      </div>

                      {/* Status badge */}
                      <div className="mt-3 flex justify-end">
                        <span
                          className={`text-xs px-2.5 py-1 rounded-full font-medium ${
                            isExceeded
                              ? "bg-red-100 text-red-700"
                              : "bg-emerald-100 text-emerald-700"
                          }`}
                        >
                          {isExceeded ? t.criterionMet : t.criterionNotMet}
                        </span>
                      </div>
                    </div>
                  );
                };

                // Item distribution
                const total = score.counts.clinical + score.counts.subclinical + score.counts.neurotypical;
                const clinicalPct = total > 0 ? (score.counts.clinical / total) * 100 : 0;
                const subclinicalPct = total > 0 ? (score.counts.subclinical / total) * 100 : 0;
                const neurotypicalPct = total > 0 ? (score.counts.neurotypical / total) * 100 : 0;

                return (
                  <div className="space-y-5">
                    {/* 1. HERO DIAGNOSIS CARD */}
                    <section className={`rounded-2xl p-6 border-2 bg-gradient-to-br ${diagnosisConfig.gradient} ${diagnosisConfig.border}`}>
                      <div className="flex items-start gap-4">
                        <div className={`p-3 rounded-full bg-white/80 ${diagnosisConfig.icon}`}>
                          <svg className="w-8 h-8" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h3.75M9 15h3.75M9 18h3.75m3 .75H18a2.25 2.25 0 002.25-2.25V6.108c0-1.135-.845-2.098-1.976-2.192a48.424 48.424 0 00-1.123-.08m-5.801 0c-.065.21-.1.433-.1.664 0 .414.336.75.75.75h4.5a.75.75 0 00.75-.75 2.25 2.25 0 00-.1-.664m-5.8 0A2.251 2.251 0 0113.5 2.25H15c1.012 0 1.867.668 2.15 1.586m-5.8 0c-.376.023-.75.05-1.124.08C9.095 4.01 8.25 4.973 8.25 6.108V8.25m0 0H4.875c-.621 0-1.125.504-1.125 1.125v11.25c0 .621.504 1.125 1.125 1.125h9.75c.621 0 1.125-.504 1.125-1.125V9.375c0-.621-.504-1.125-1.125-1.125H8.25zM6.75 12h.008v.008H6.75V12zm0 3h.008v.008H6.75V15zm0 3h.008v.008H6.75V18z" />
                          </svg>
                        </div>
                        <div className="flex-1">
                          <h2 className={`text-2xl font-bold ${diagnosisConfig.title}`}>
                            {score.diagnosis}
                          </h2>
                          <p className="text-slate-600 mt-1">
                            {t.basedOnReports.replace("{n}", String(score.num_reports))}
                          </p>
                          <div className="mt-3">
                            <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-sm font-medium text-white ${diagnosisConfig.badge}`}>
                              {metCount === 3 && (
                                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor">
                                  <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
                                </svg>
                              )}
                              {criteriaText}
                            </span>
                          </div>
                        </div>
                      </div>
                    </section>

                    {/* 2. SCORE GAUGES */}
                    <div className="grid gap-4 md:grid-cols-3">
                      {renderGauge(t.symptomScore, score.symptom_score, score.thresholds.symptom, 6, false, score.flags.symptom)}
                      {renderGauge(t.competenceScore, score.competence_score, score.thresholds.competence, 4, true, score.flags.competence)}
                      {renderGauge(t.combinationScore, score.combination_score, score.thresholds.combination, 6, false, score.flags.combination)}
                    </div>

                    {/* 3. ITEM DISTRIBUTION BAR */}
                    {total > 0 && (
                      <section className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm">
                        <h3 className="text-base font-semibold text-slate-800 mb-3">
                          {t.itemDistribution}
                        </h3>
                        <div className="h-8 rounded-full overflow-hidden flex bg-slate-100">
                          {score.counts.clinical > 0 && (
                            <div
                              className="bg-red-500 flex items-center justify-center text-white text-sm font-medium transition-all"
                              style={{ width: `${clinicalPct}%` }}
                            >
                              {clinicalPct > 10 && score.counts.clinical}
                            </div>
                          )}
                          {score.counts.subclinical > 0 && (
                            <div
                              className="bg-amber-400 flex items-center justify-center text-slate-800 text-sm font-medium transition-all"
                              style={{ width: `${subclinicalPct}%` }}
                            >
                              {subclinicalPct > 10 && score.counts.subclinical}
                            </div>
                          )}
                          {score.counts.neurotypical > 0 && (
                            <div
                              className="bg-emerald-500 flex items-center justify-center text-white text-sm font-medium transition-all"
                              style={{ width: `${neurotypicalPct}%` }}
                            >
                              {neurotypicalPct > 10 && score.counts.neurotypical}
                            </div>
                          )}
                        </div>
                        <div className="flex justify-center gap-6 mt-4 text-sm">
                          <div className="flex items-center gap-2">
                            <div className="w-3 h-3 rounded-full bg-red-500" />
                            <span className="text-slate-600">{t.clinical} ({score.counts.clinical})</span>
                          </div>
                          <div className="flex items-center gap-2">
                            <div className="w-3 h-3 rounded-full bg-amber-400" />
                            <span className="text-slate-600">{t.subclinical} ({score.counts.subclinical})</span>
                          </div>
                          <div className="flex items-center gap-2">
                            <div className="w-3 h-3 rounded-full bg-emerald-500" />
                            <span className="text-slate-600">{t.neurotypical} ({score.counts.neurotypical})</span>
                          </div>
                        </div>
                      </section>
                    )}

                    {/* 4. TECHNICAL DETAILS (Collapsible) - ZEBRA Template Style */}
                    <details className="group border rounded-xl overflow-hidden bg-white" open>
                      <summary className="px-4 py-3 bg-slate-200 hover:bg-slate-300 cursor-pointer flex justify-between items-center text-left transition-colors list-none border-b-2 border-slate-800">
                        <span className="text-base font-bold text-slate-900">{t.evaluation}</span>
                        <svg className="w-5 h-5 text-slate-600 transition-transform group-open:rotate-180" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor">
                          <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 8.25l-7.5 7.5-7.5-7.5" />
                        </svg>
                      </summary>
                      <div className="p-4 space-y-4 bg-slate-100">
                        {/* 1. Bildung Rohwerte */}
                        <div className="bg-slate-200 rounded-lg overflow-hidden">
                          <div className="bg-slate-300 px-4 py-2 border-b-2 border-red-800">
                            <h4 className="text-sm font-semibold text-center text-slate-800">{t.rawScoreCalculation}</h4>
                          </div>
                          <div className="p-4 space-y-4">
                            {/* Symptom-score */}
                            <div className="flex items-start gap-4">
                              <div className="w-28 flex-shrink-0 text-sm font-medium text-slate-700 pt-2">
                                {t.symptomScore}
                              </div>
                              <div className="flex-1 space-y-2">
                                {/* Row 1: 2x clinical + subclinical = sum */}
                                <div className="flex items-center gap-2 flex-wrap">
                                  <span className="text-sm">2 x</span>
                                  <div className="flex flex-col items-center">
                                    <input type="text" readOnly value={score.counts.clinical} className="w-16 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono" />
                                    <span className="text-[10px] text-slate-600 mt-0.5">{t.sumClinicalCriteria}</span>
                                  </div>
                                  <span className="text-sm">+</span>
                                  <div className="flex flex-col items-center">
                                    <input type="text" readOnly value={score.counts.subclinical} className="w-16 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono" />
                                    <span className="text-[10px] text-slate-600 mt-0.5">{t.sumSubclinicalCriteria}</span>
                                  </div>
                                  <span className="text-sm">=</span>
                                  <div className="flex flex-col items-center">
                                    <input type="text" readOnly value={symptomRaw} className="w-20 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono font-semibold" />
                                    <span className="text-[10px] text-slate-600 mt-0.5">{t.sumSymptoms}</span>
                                  </div>
                                </div>
                                {/* Row 2: sum / reports = score */}
                                <div className="flex items-center gap-2 flex-wrap">
                                  <div className="flex flex-col items-center">
                                    <input type="text" readOnly value={symptomRaw} className="w-16 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono" />
                                    <span className="text-[10px] text-slate-600 mt-0.5">{t.sumTotal}</span>
                                  </div>
                                  <span className="text-sm">/</span>
                                  <div className="flex flex-col items-center">
                                    <input type="text" readOnly value={score.num_reports} className="w-16 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono" />
                                    <span className="text-[10px] text-slate-600 mt-0.5">{t.numberOfReports}</span>
                                  </div>
                                  <span className="text-sm">=</span>
                                  <div className="flex flex-col items-center">
                                    <input type="text" readOnly value={score.symptom_score.toFixed(2)} className="w-24 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono font-bold" />
                                    <span className="text-[10px] text-slate-600 mt-0.5">{t.symptomScore}</span>
                                  </div>
                                </div>
                              </div>
                            </div>

                            {/* Kompetenz-score */}
                            <div className="flex items-center gap-4 border-t border-slate-300 pt-4">
                              <div className="w-28 flex-shrink-0 text-sm font-medium text-slate-700">
                                {t.competenceScore}
                              </div>
                              <div className="flex items-center gap-2 flex-wrap">
                                <div className="flex flex-col items-center">
                                  <input type="text" readOnly value={score.counts.neurotypical} className="w-16 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono" />
                                  <span className="text-[10px] text-slate-600 mt-0.5">{t.sumNeurotypicalCriteria}</span>
                                </div>
                                <span className="text-sm">/</span>
                                <div className="flex flex-col items-center">
                                  <input type="text" readOnly value={score.num_reports} className="w-16 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono" />
                                  <span className="text-[10px] text-slate-600 mt-0.5">{t.numberOfReports}</span>
                                </div>
                                <span className="text-sm">=</span>
                                <div className="flex flex-col items-center">
                                  <input type="text" readOnly value={score.competence_score.toFixed(2)} className="w-24 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono font-bold" />
                                  <span className="text-[10px] text-slate-600 mt-0.5">{t.competenceScore}</span>
                                </div>
                              </div>
                            </div>

                            {/* Kombinations-score */}
                            <div className="flex items-center gap-4 border-t border-slate-300 pt-4">
                              <div className="w-28 flex-shrink-0 text-sm font-medium text-slate-700">
                                {t.combinationScore}
                              </div>
                              <div className="flex items-center gap-2 flex-wrap">
                                <div className="flex flex-col items-center">
                                  <input type="text" readOnly value={score.symptom_score.toFixed(2)} className="w-20 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono" />
                                  <span className="text-[10px] text-slate-600 mt-0.5">{t.symptomScore}</span>
                                </div>
                                <span className="text-sm">−</span>
                                <div className="flex flex-col items-center">
                                  <input type="text" readOnly value={score.competence_score.toFixed(2)} className="w-20 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono" />
                                  <span className="text-[10px] text-slate-600 mt-0.5">{t.competenceScore}</span>
                                </div>
                                <span className="text-sm">=</span>
                                <div className="flex flex-col items-center">
                                  <input type="text" readOnly value={score.combination_score.toFixed(2)} className="w-24 px-2 py-1 text-center border border-slate-400 rounded bg-white text-sm font-mono font-bold" />
                                  <span className="text-[10px] text-slate-600 mt-0.5">{t.combinationScore}</span>
                                </div>
                              </div>
                            </div>
                          </div>
                        </div>

                        {/* 2. Cut-off-Werte und Interpretation */}
                        <div className="bg-slate-200 rounded-lg overflow-hidden">
                          <div className="bg-slate-300 px-4 py-2 border-b-2 border-slate-800">
                            <h4 className="text-sm font-semibold text-center text-slate-800">{t.cutoffValuesInterpretation}</h4>
                          </div>
                          <div className="p-4">
                            <table className="w-full text-sm">
                              <thead>
                                <tr className="border-b border-slate-400">
                                  <th className="py-2 text-left font-medium text-slate-700 w-24"></th>
                                  <th className="py-2 text-center font-medium text-slate-700">{t.symptoms}</th>
                                  <th className="py-2 text-center font-medium text-slate-700">{t.competences}</th>
                                  <th className="py-2 text-center font-medium text-slate-700">{t.combination}</th>
                                </tr>
                              </thead>
                              <tbody>
                                <tr>
                                  <td className="py-2 font-medium text-slate-700">{t.rawValue}</td>
                                  <td className="py-2 text-center">
                                    <input type="text" readOnly value={score.symptom_score.toFixed(2)} className="w-20 px-2 py-1 text-center border border-slate-400 rounded bg-white font-mono" />
                                  </td>
                                  <td className="py-2 text-center">
                                    <input type="text" readOnly value={score.competence_score.toFixed(2)} className="w-20 px-2 py-1 text-center border border-slate-400 rounded bg-white font-mono" />
                                  </td>
                                  <td className="py-2 text-center">
                                    <input type="text" readOnly value={score.combination_score.toFixed(2)} className="w-20 px-2 py-1 text-center border border-slate-400 rounded bg-white font-mono" />
                                  </td>
                                </tr>
                                <tr>
                                  <td className="py-2 font-medium text-slate-700">{t.cutoff}</td>
                                  <td className="py-2 text-center font-mono text-slate-600">&gt; {score.thresholds.symptom}</td>
                                  <td className="py-2 text-center font-mono text-slate-600">&lt; {score.thresholds.competence}</td>
                                  <td className="py-2 text-center font-mono text-slate-600">&gt; {score.thresholds.combination}</td>
                                </tr>
                                <tr>
                                  <td className="py-2 font-medium text-slate-700">{t.result}</td>
                                  <td className="py-2 text-center">
                                    <span className={`px-2 py-1 rounded text-xs font-semibold ${score.flags.symptom ? "bg-red-100 text-red-700" : "bg-emerald-100 text-emerald-700"}`}>
                                      {score.flags.symptom ? t.criterionMet : t.criterionNotMet}
                                    </span>
                                  </td>
                                  <td className="py-2 text-center">
                                    <span className={`px-2 py-1 rounded text-xs font-semibold ${score.flags.competence ? "bg-red-100 text-red-700" : "bg-emerald-100 text-emerald-700"}`}>
                                      {score.flags.competence ? t.criterionMet : t.criterionNotMet}
                                    </span>
                                  </td>
                                  <td className="py-2 text-center">
                                    <span className={`px-2 py-1 rounded text-xs font-semibold ${score.flags.combination ? "bg-red-100 text-red-700" : "bg-emerald-100 text-emerald-700"}`}>
                                      {score.flags.combination ? t.criterionMet : t.criterionNotMet}
                                    </span>
                                  </td>
                                </tr>
                              </tbody>
                            </table>
                          </div>
                        </div>
                      </div>
                    </details>
                  </div>
                );
              })()}

              {/* LLM Summary Section */}
              <section className="border rounded-2xl p-4 bg-gradient-to-r from-blue-50 to-purple-50 space-y-3">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <h2 className="text-sm font-semibold text-slate-900">
                    {t.aiSummary}
                  </h2>
                  <div className="flex items-center gap-2">
                    {isDevMode && (
                      <select
                        value={summaryModel}
                        onChange={(e) => setSummaryModel(e.target.value)}
                        className="border rounded-lg px-2 py-1 text-xs min-w-[150px]"
                        disabled={summaryModels.length === 0}
                      >
                        {summaryModels.length === 0 ? (
                          <option value="">{t.summaryModelUnavailable}</option>
                        ) : (
                          summaryModels.map((m) => (
                            <option key={m.id} value={m.id}>
                              {m.label}
                            </option>
                          ))
                        )}
                      </select>
                    )}
                    <button
                      type="button"
                      className="px-3 py-1.5 rounded-lg text-xs bg-gradient-to-r from-blue-600 to-purple-600 text-white hover:from-blue-700 hover:to-purple-700 disabled:opacity-60"
                      onClick={handleGenerateSummary}
                      disabled={loadingSummary || !reports.length || !summaryModel}
                    >
                      {loadingSummary ? t.generating : t.generateSummary}
                    </button>
                  </div>
                </div>
                
                <p className="text-xs text-slate-600">
                  {t.summaryDescription}
                </p>

                {/* Outdated summary warning with detailed change info */}
                {summaryIsOutdated && llmSummary && summaryStateChanges && (
                  <div className="bg-yellow-50 border border-yellow-300 rounded-lg p-3">
                    <p className="text-xs font-semibold text-yellow-800">
                      {t.summaryOutdated}
                    </p>
                    <p className="text-xs text-yellow-700 mt-1">
                      {t.summaryOutdatedDesc}
                    </p>

                    {/* Show detailed change information */}
                    {(summaryStateChanges.reportCountChanged ||
                      summaryStateChanges.reportTextChanged ||
                      summaryStateChanges.ratingsChanged ||
                      summaryStateChanges.evidenceChanged) && (
                      <div className="text-xs text-yellow-700 mt-2 space-y-1">
                        <p className="font-medium">Änderungen erkannt:</p>
                        <ul className="list-disc list-inside">
                          {summaryStateChanges.reportCountChanged && (
                            <li>Anzahl der Zeugnisse geändert</li>
                          )}
                          {summaryStateChanges.reportTextChanged && (
                            <li>Zeugnistexte wurden bearbeitet</li>
                          )}
                          {summaryStateChanges.ratingsChanged && (
                            <li>Item-Bewertungen wurden geändert</li>
                          )}
                          {summaryStateChanges.evidenceChanged && (
                            <li>Evidenzen wurden hinzugefügt/entfernt</li>
                          )}
                        </ul>
                      </div>
                    )}
                  </div>
                )}

                <textarea
                  className="w-full border rounded-lg p-3 text-sm min-h-[150px] resize-vertical text-left bg-white"
                  placeholder={t.summaryPlaceholder}
                  value={llmSummary}
                  onChange={(e) => setLlmSummary(e.target.value)}
                />
              </section>

              {/* Notes / Anmerkungen (global) */}
              <section className="border rounded-2xl p-4 bg-slate-50 space-y-2">
                <h2 className="text-sm font-semibold text-slate-900">
                  {t.notes}
                </h2>
                <textarea
                  className="w-full border rounded-lg p-2 text-sm min-h-[80px] resize-vertical text-left bg-white"
                  placeholder={t.notesPlaceholder}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </section>

              <div className="flex items-center justify-between border-t border-slate-200 pt-4">
                <button
                  type="button"
                  className="px-3 py-2 rounded-lg border text-sm bg-white hover:bg-slate-50"
                  onClick={goPrevStep}
                >
                  {t.back}
                </button>
                <button
                  type="button"
                  className="px-3 py-2 rounded-lg border text-sm bg-purple-600 text-white hover:bg-purple-700 disabled:opacity-60"
                  onClick={handleExportPdf}
                  disabled={!score}
                >
                  {t.exportPdf}
                </button>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
};
