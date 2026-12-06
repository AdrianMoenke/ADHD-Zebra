// frontend/src/components/ZeugnisField.tsx

import React, { useEffect, useState, useMemo, useRef } from "react";
import type { ZebraItem, Zeugnis, ReportMeta, CapabilitiesResponse } from "../types/zebra_fix";
import { ZebraControls } from "./ZebraControls";
import { useTranslation } from "../i18n";
import { ArrowPathIcon } from "@heroicons/react/24/outline";
import { DocumentUpload } from "./DocumentUpload";

// Options for dropdowns
const ZEUGNISART_OPTIONS = [
  "Regelzeugnis",
  "Halbjahreszeugnis",
  "Jahreszeugnis",
  "Empfehlungszeugnis",
  "Förderplan",
  "Entwicklungsbericht",
  "Sonstige",
];

const HALBJAHR_OPTIONS = [
  "",
  "1. Halbjahr",
  "2. Halbjahr",
  "Jahreszeugnis",
];

// Generate school years from 1980 to current year + 1
function generateSchuljahrOptions(): string[] {
  const currentYear = new Date().getFullYear();
  const options: string[] = [""];
  for (let year = currentYear + 1; year >= 1980; year--) {
    options.push(`${year - 1}/${String(year).slice(2)}`);
  }
  options.push("Sonstige");
  return options;
}

const SCHULJAHR_OPTIONS = generateSchuljahrOptions();

interface ZeugnisFieldProps {
  index: number;
  zeugnis: Zeugnis;
  items: ZebraItem[];
  onTextChange: (id: string, text: string) => void;
  onNameChange: (id: string, name: string) => void;
  onMetaChange: (id: string, meta: ReportMeta) => void;
  onItemChange: (reportId: string, itemId: string, value: number) => void;
  onEvidenceChange: (reportId: string, itemId: string, evidence: string[]) => void;
  onRemove: (id: string) => void;
  onResetRatings?: (id: string) => void;
  onExtractText?: (reportId: string, file: File) => void;
  uploadState?: {
    loading: boolean;
    error?: string;
    warnings?: string[];
  };
  capabilities?: CapabilitiesResponse | null;
  showUpload?: boolean;
  showControls?: boolean;
  showMeta?: boolean;
  showTextTabs?: boolean;
  splitUpload?: boolean;
  showOriginalPreview?: boolean;
}

/**
 * Escape special regex characters in a string.
 */
function escapeRegex(str: string): string {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Normalize whitespace in a string for flexible matching.
 * Converts all whitespace sequences to single spaces and trims.
 */
function normalizeWhitespace(str: string): string {
  return str.replace(/\s+/g, " ").trim();
}

/**
 * Create a regex pattern that matches a multi-word snippet with flexible whitespace.
 * This allows the snippet to match even if whitespace differs slightly between
 * the evidence text and the original report.
 */
function createSnippetPattern(snippet: string): string {
  const normalized = normalizeWhitespace(snippet);
  if (!normalized) return "";

  // Split into words and escape each, then join with flexible whitespace pattern
  const words = normalized.split(" ").filter(w => w.length > 0);
  if (words.length === 0) return "";

  // Each word is escaped and joined with \s+ to allow flexible whitespace
  return words.map(w => escapeRegex(w)).join("\\s+");
}

/**
 * Highlight evidence snippets in the text by wrapping them in <mark> tags.
 * Handles multi-word snippets and allows flexible whitespace matching.
 */
function highlightText(text: string, snippets: string[]): React.ReactNode[] {
  if (!snippets.length || !text) {
    return [text];
  }

  // Filter empty snippets and normalize them
  const validSnippets = snippets
    .map(s => normalizeWhitespace(s))
    .filter(s => s.length > 0);

  if (!validSnippets.length) {
    return [text];
  }

  // Create patterns for each snippet
  // Sort by length (longest first) to ensure longer patterns match before shorter ones
  // that might be substrings
  const patterns = validSnippets
    .map(s => createSnippetPattern(s))
    .filter(p => p.length > 0)
    .sort((a, b) => b.length - a.length);

  if (!patterns.length) {
    return [text];
  }

  // Build a combined regex from all patterns (case-insensitive)
  // Wrap each pattern in a capturing group
  const combinedPattern = new RegExp(`(${patterns.join("|")})`, "gi");

  // Split the text by the pattern - matched parts will be included in the array
  const parts = text.split(combinedPattern);

  return parts.map((part, i) => {
    if (!part) return null;

    // Check if this part matches any snippet pattern
    const isMatch = patterns.some(pattern => {
      const testPattern = new RegExp(`^${pattern}$`, "i");
      return testPattern.test(part);
    });

    if (isMatch) {
      return (
        <mark
          key={i}
          className="bg-amber-300 text-slate-900 px-0.5 rounded"
        >
          {part}
        </mark>
      );
    }
    return part;
  }).filter(Boolean);
}

export const ZeugnisField: React.FC<ZeugnisFieldProps> = ({
  index,
  zeugnis,
  items,
  onTextChange,
  onNameChange,
  onMetaChange,
  onItemChange,
  onEvidenceChange,
  onRemove,
  onResetRatings,
  onExtractText,
  uploadState,
  capabilities,
  showUpload = true,
  showControls = true,
  showMeta = true,
  showTextTabs = false,
  splitUpload = false,
  showOriginalPreview = false,
}) => {
  const t = useTranslation();
  const defaultName = `${t.report} ${index + 1}`;
  
  // Track which evidence snippets to highlight
  const [highlightedSnippets, setHighlightedSnippets] = useState<string[]>([]);

  const [textTab, setTextTab] = useState<"extracted" | "original">("extracted");
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const [selectedText, setSelectedText] = useState<string>("");
  const [showAddEvidenceModal, setShowAddEvidenceModal] = useState(false);
  const [evidenceMenuPos, setEvidenceMenuPos] = useState<{ x: number; y: number } | null>(null);
  const [selectedItemId, setSelectedItemId] = useState<string>("");
  const [alsoSetRating, setAlsoSetRating] = useState<boolean>(true);
  
  // Memoize the highlighted text rendering
  const highlightedContent = useMemo(() => {
    if (!highlightedSnippets.length) return null;
    return highlightText(zeugnis.text, highlightedSnippets);
  }, [zeugnis.text, highlightedSnippets]);
  
  const isHighlighting = highlightedSnippets.length > 0;
  const hasRawText = Boolean(zeugnis.rawText && zeugnis.rawText.trim());
  const hasPdfOriginal =
    zeugnis.extractionMime?.toLowerCase() === "application/pdf" &&
    Boolean(zeugnis.extractionFileUrl);
  const hasImageOriginal =
    Boolean(zeugnis.extractionMime?.toLowerCase()?.startsWith("image/")) &&
    Boolean(zeugnis.extractionFileUrl);
  const showTabs = showTextTabs && hasRawText;
  const showingOriginal = showTabs && textTab === "original";

  useEffect(() => {
    if (!showTabs && textTab !== "extracted") {
      setTextTab("extracted");
    }
  }, [showTabs, textTab]);

  useEffect(() => {
    if (!selectedItemId && items.length > 0) {
      setSelectedItemId(items[0].id);
    }
  }, [items, selectedItemId]);

  const handleSelectionChange = () => {
    const el = textareaRef.current;
    if (!el) {
      setSelectedText("");
      setEvidenceMenuPos(null);
      return;
    }
    const start = el.selectionStart;
    const end = el.selectionEnd;
    if (start === end) {
      setSelectedText("");
      setEvidenceMenuPos(null);
      return;
    }
    const text = el.value.slice(start, end).trim();
    setSelectedText(text);
    setEvidenceMenuPos(null);
  };

  const handleAddEvidenceFromSelection = () => {
    if (!selectedText || !selectedItemId) return;
    const currentSnippets = zeugnis.itemEvidence?.[selectedItemId] || [];
    onEvidenceChange(zeugnis.id, selectedItemId, [...currentSnippets, selectedText]);

    if (alsoSetRating) {
      // Set minimum rating of 1 when evidence is added (works for both symptom and competence items)
      const currentVal = zeugnis.itemValues[selectedItemId] || 0;
      if (currentVal === 0) {
        onItemChange(zeugnis.id, selectedItemId, 1);
      }
    }
    setShowAddEvidenceModal(false);
    setSelectedText("");
  };

  // Helper to update meta fields
  const updateMeta = (field: keyof ReportMeta, value: string) => {
    onMetaChange(zeugnis.id, { ...zeugnis.meta, [field]: value });
  };

  const meta = zeugnis.meta || {
    zeugnisart: "",
    halbjahr: "",
    schuljahr: "",
  };
  
  const showUploadPanel = showUpload && onExtractText;

  const layoutClass =
    showControls || (splitUpload && showUploadPanel)
      ? "grid gap-6 md:grid-cols-2 items-start"
      : "flex flex-col";

  return (
    <div className="border rounded-2xl p-4 bg-white shadow-sm space-y-4">
      {/* Header row with name and remove */}
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <svg
            className="h-4 w-4 text-slate-500"
            viewBox="0 0 20 20"
            fill="currentColor"
            aria-hidden="true"
          >
            <path d="M13.586 3.172a2 2 0 0 1 2.828 2.828l-8.49 8.49a2 2 0 0 1-.878.505l-3.07.82a.5.5 0 0 1-.61-.61l.82-3.07a2 2 0 0 1 .505-.879l8.49-8.49Z" />
            <path d="M12.172 4.586 15.414 7.83" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
          </svg>
          <input
            type="text"
            className="text-base font-semibold text-slate-900 bg-transparent border-b border-transparent hover:border-slate-300 focus:border-blue-500 focus:outline-none px-1 py-0.5 min-w-[200px]"
            value={zeugnis.name || defaultName}
            placeholder={defaultName}
            onChange={(e) => onNameChange(zeugnis.id, e.target.value)}
          />
        </div>
        <div className="flex items-center gap-2">
          {onResetRatings && (
            <button
              type="button"
              className="text-xs px-2 py-1 rounded bg-orange-100 text-orange-700 hover:bg-orange-200 transition-colors flex items-center gap-1"
              onClick={() => onResetRatings(zeugnis.id)}
              title="Alle Bewertungen und Evidenzen für dieses Zeugnis zurücksetzen"
            >
              <ArrowPathIcon className="w-3 h-3" />
              Zurücksetzen
            </button>
          )}
          <button
            type="button"
            className="text-xs text-red-600 hover:underline"
            onClick={() => onRemove(zeugnis.id)}
          >
            {t.remove}
          </button>
        </div>
      </div>

      {/* Meta info row */}
      {showMeta && (
        <div className="flex flex-wrap gap-3 items-end bg-slate-50 rounded-lg p-3">
          {/* Zeugnisart */}
          <div className="flex flex-col gap-1">
            <label className="text-xs text-slate-600">{t.reportType}</label>
            <select
              className="border rounded px-2 py-1 text-sm min-w-[140px]"
              value={meta.zeugnisart}
              onChange={(e) => updateMeta("zeugnisart", e.target.value)}
            >
              <option value="">{t.reportTypeSelect}</option>
              {ZEUGNISART_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
          </div>
          
          {/* Custom Zeugnisart (only if "Sonstige" selected) */}
          {meta.zeugnisart === "Sonstige" && (
            <div className="flex flex-col gap-1">
              <label className="text-xs text-slate-600">{t.otherType}</label>
              <input
                type="text"
                className="border rounded px-2 py-1 text-sm w-[140px]"
                placeholder={t.otherTypePlaceholder}
                value={meta.zeugnisart_custom || ""}
                onChange={(e) => updateMeta("zeugnisart_custom", e.target.value)}
              />
            </div>
          )}

          {/* Halbjahr */}
          <div className="flex flex-col gap-1">
            <label className="text-xs text-slate-600">{t.semester}</label>
            <select
              className="border rounded px-2 py-1 text-sm min-w-[120px]"
              value={meta.halbjahr}
              onChange={(e) => updateMeta("halbjahr", e.target.value)}
            >
              {HALBJAHR_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt || t.reportTypeSelect}
                </option>
              ))}
            </select>
          </div>

          {/* Schuljahr */}
          <div className="flex flex-col gap-1">
            <label className="text-xs text-slate-600">{t.schoolYear}</label>
            <select
              className="border rounded px-2 py-1 text-sm min-w-[100px]"
              value={meta.schuljahr}
              onChange={(e) => updateMeta("schuljahr", e.target.value)}
            >
              {SCHULJAHR_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt || t.reportTypeSelect}
                </option>
              ))}
            </select>
          </div>
          
          {/* Custom Schuljahr (only if "Sonstige" selected) */}
          {meta.schuljahr === "Sonstige" && (
            <div className="flex flex-col gap-1">
              <label className="text-xs text-slate-600">{t.otherYear}</label>
              <input
                type="text"
                className="border rounded px-2 py-1 text-sm w-[100px]"
                placeholder={t.otherYearPlaceholder}
                value={meta.schuljahr_custom || ""}
                onChange={(e) => updateMeta("schuljahr_custom", e.target.value)}
              />
            </div>
          )}
        </div>
      )}

      <div className={layoutClass}>
        {splitUpload && showUploadPanel && (
          <div className="flex flex-col">
            <DocumentUpload
              label={t.uploadDocument}
              helperText={t.uploadHint}
              loadingText={t.uploadExtracting}
              subText={
                capabilities?.image_ocr_available
                  ? t.uploadHintImages
                  : t.uploadHintPdfOnly
              }
              accept={
                capabilities?.image_ocr_available
                  ? "application/pdf,image/png,image/jpeg,image/webp"
                  : "application/pdf"
              }
              isLoading={uploadState?.loading}
              error={uploadState?.error}
              warnings={uploadState?.warnings}
              onFileSelected={(file) => onExtractText(zeugnis.id, file)}
            />
            {showOriginalPreview && zeugnis.extractionFileUrl && (
              <div className="mt-3 border rounded-xl bg-white shadow-sm overflow-hidden">
                <div className="px-3 py-2 text-xs font-semibold text-slate-700 border-b border-slate-100 flex items-center justify-between">
                  <span>{t.originalPreview}</span>
                  <span className="text-[11px] text-slate-500">
                    {zeugnis.extractionMime || "Datei"}
                  </span>
                </div>
                {hasPdfOriginal ? (
                  <object
                    data={zeugnis.extractionFileUrl}
                    type="application/pdf"
                    className="w-full h-[520px]"
                  >
                    <p className="p-3 text-xs text-slate-600">
                      <a
                        href={zeugnis.extractionFileUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="text-blue-600 underline"
                      >
                        {t.openPdf}
                      </a>
                    </p>
                  </object>
                ) : hasImageOriginal ? (
                  <img
                    src={zeugnis.extractionFileUrl}
                    alt={t.originalText}
                    className="max-h-[380px] w-full object-contain bg-slate-100"
                  />
                ) : (
                  <div className="p-3 text-xs text-slate-600">
                    {t.originalText}: {t.reportTextPlaceholder}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* Text Input */}
        <div className="flex flex-col">
          {!splitUpload && showUploadPanel && (
            <div className="mb-3">
              <DocumentUpload
                label={t.uploadDocument}
                helperText={t.uploadHint}
                loadingText={t.uploadExtracting}
                subText={
                  capabilities?.image_ocr_available
                    ? t.uploadHintImages
                    : t.uploadHintPdfOnly
                }
                accept={
                  capabilities?.image_ocr_available
                    ? "application/pdf,image/png,image/jpeg,image/webp"
                    : "application/pdf"
                }
                isLoading={uploadState?.loading}
                error={uploadState?.error}
                warnings={uploadState?.warnings}
                onFileSelected={(file) => onExtractText(zeugnis.id, file)}
              />
              {showOriginalPreview && zeugnis.extractionFileUrl && (
                <div className="mt-3 border rounded-xl bg-white shadow-sm overflow-hidden">
                  <div className="px-3 py-2 text-xs font-semibold text-slate-700 border-b border-slate-100 flex items-center justify-between">
                    <span>{t.originalPreview}</span>
                    <span className="text-[11px] text-slate-500">
                      {zeugnis.extractionMime || "Datei"}
                    </span>
                  </div>
                  {hasPdfOriginal ? (
                    <object
                      data={zeugnis.extractionFileUrl}
                    type="application/pdf"
                    className="w-full h-[520px]"
                  >
                    <p className="p-3 text-xs text-slate-600">
                      <a
                        href={zeugnis.extractionFileUrl}
                        target="_blank"
                          rel="noreferrer"
                          className="text-blue-600 underline"
                        >
                          {t.openPdf}
                        </a>
                      </p>
                    </object>
                  ) : hasImageOriginal ? (
                    <img
                      src={zeugnis.extractionFileUrl}
                      alt={t.originalText}
                    className="max-h-[560px] w-full object-contain bg-slate-100"
                  />
                  ) : (
                    <div className="p-3 text-xs text-slate-600">
                      {t.originalText}: {t.reportTextPlaceholder}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
          {showTabs && (
            <div className="flex items-center gap-2 mb-2 text-xs">
              <button
                type="button"
                className={`px-2 py-1 rounded-full border transition-colors ${
                  showingOriginal
                    ? "border-slate-300 text-slate-600 bg-white"
                    : "border-blue-500 text-blue-600 bg-blue-50"
                }`}
                onClick={() => setTextTab("extracted")}
              >
                {t.extractedText}
              </button>
              <button
                type="button"
                className={`px-2 py-1 rounded-full border transition-colors ${
                  showingOriginal
                    ? "border-blue-500 text-blue-600 bg-blue-50"
                    : "border-slate-300 text-slate-600 bg-white"
                }`}
                onClick={() => setTextTab("original")}
              >
                {t.originalText}
              </button>
            </div>
          )}
          <label className="text-sm font-medium mb-1">
            {t.reportText}
            {isHighlighting && !showingOriginal && (
              <span className="ml-2 text-xs text-amber-600 font-normal">
                {t.evidenceHighlighted}
              </span>
            )}
          </label>
          <div className="relative">
            {showingOriginal ? (
              hasPdfOriginal ? (
                <div className="w-full border rounded-lg overflow-hidden bg-slate-50">
                  <object
                    data={zeugnis.extractionFileUrl}
                    type="application/pdf"
                    className="w-full min-h-[600px]"
                  >
                    <p className="p-4 text-sm text-slate-600">
                      {t.originalText}: {t.reportTextPlaceholder}{" "}
                      <a
                        href={zeugnis.extractionFileUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="text-blue-600 underline"
                      >
                        {t.openPdf}
                      </a>
                    </p>
                  </object>
                </div>
              ) : hasImageOriginal ? (
                <div className="w-full border rounded-lg overflow-hidden bg-slate-50 flex items-center justify-center min-h-[600px]">
                  <img
                    src={zeugnis.extractionFileUrl}
                    alt={t.originalText}
                    className="max-h-[900px] w-full object-contain bg-slate-100"
                  />
                </div>
              ) : (
                <div className="w-full border rounded-lg p-3 text-sm min-h-[600px] text-left bg-slate-50 whitespace-pre-wrap text-slate-700">
                  {zeugnis.rawText || ""}
                </div>
              )
            ) : (
              <>
                {/* Regular textarea for editing */}
                <textarea
                  ref={textareaRef}
                  className={`w-full border rounded-lg p-3 text-sm min-h-[600px] resize-vertical text-left transition-opacity ${
                    isHighlighting ? "opacity-0" : "opacity-100"
                  }`}
                  placeholder={t.reportTextPlaceholder}
                  value={zeugnis.text}
                  onChange={(e) => onTextChange(zeugnis.id, e.target.value)}
                  onMouseUp={handleSelectionChange}
                  onKeyUp={handleSelectionChange}
                  onContextMenu={(e) => {
                    const sel = window.getSelection()?.toString().trim();
                    if (!sel) return;
                    e.preventDefault();
                    setSelectedText(sel);
                    setEvidenceMenuPos({ x: e.clientX, y: e.clientY });
                    setShowAddEvidenceModal(true);
                  }}
                />
                
                {/* Highlighted overlay (shown when hovering over evidence) */}
                {isHighlighting && (
                  <div
                    className="absolute inset-0 border rounded-lg p-3 text-sm min-h-[900px] overflow-auto text-left bg-white whitespace-pre-wrap pointer-events-none"
                  >
                    {highlightedContent}
                  </div>
                )}

                {/* Selection toolbar */}
                {selectedText && (
                  <div className="mt-2 flex items-center gap-2 text-xs text-slate-700">
                    <span className="px-2 py-1 rounded bg-amber-50 border border-amber-200">
                      {t.selectedText}: “{selectedText.slice(0, 80)}{selectedText.length > 80 ? "…" : ""}”
                    </span>
                    <button
                      type="button"
                      className="px-2 py-1 rounded bg-blue-600 text-white hover:bg-blue-700 shadow-sm"
                      onClick={() => setShowAddEvidenceModal((prev) => !prev)}
                    >
                      {t.addEvidenceFromSelection}
                    </button>
                    <button
                      type="button"
                      className="text-slate-500 hover:text-slate-800"
                      onClick={() => setSelectedText("")}
                    >
                      ×
                    </button>
                  </div>
                )}

                {showAddEvidenceModal && selectedText && (
                  <div
                    className={`fixed z-50 ${
                      evidenceMenuPos
                        ? ""
                        : "inset-0 flex items-center justify-center bg-slate-900/20"
                    }`}
                    style={
                      evidenceMenuPos
                        ? {
                            top: Math.min(evidenceMenuPos.y, window.innerHeight - 260),
                            left: Math.min(evidenceMenuPos.x, window.innerWidth - 360),
                          }
                        : undefined
                    }
                    onClick={(e) => {
                      // Close when clicking backdrop (only for centered mode)
                      if (!evidenceMenuPos && e.target === e.currentTarget) {
                        setShowAddEvidenceModal(false);
                      }
                    }}
                  >
                    <div className="bg-white border border-slate-200 shadow-xl rounded-2xl p-4 w-[340px] space-y-3">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-semibold text-slate-900">
                            {t.addEvidenceFromSelection}
                          </p>
                          <p className="text-[11px] text-slate-600 mt-1 leading-snug">
                            “{selectedText.slice(0, 140)}{selectedText.length > 140 ? "…" : ""}”
                          </p>
                        </div>
                        <button
                          type="button"
                          className="text-slate-400 hover:text-slate-700"
                          onClick={() => {
                            setShowAddEvidenceModal(false);
                            setEvidenceMenuPos(null);
                          }}
                        >
                          ×
                        </button>
                      </div>

                      <div className="flex flex-col gap-1">
                        <label className="text-[11px] font-medium text-slate-600">
                          {t.chooseItem}
                        </label>
                        <select
                          value={selectedItemId}
                          onChange={(e) => setSelectedItemId(e.target.value)}
                          className="border rounded-lg px-2 py-1 text-sm"
                        >
                          {items.map((it) => (
                            <option key={it.id} value={it.id}>
                              [{it.id}] {it.label}
                            </option>
                          ))}
                        </select>
                      </div>

                      <label className="flex items-center gap-2 text-xs text-slate-700">
                        <input
                          type="checkbox"
                          className="w-4 h-4"
                          checked={alsoSetRating}
                          onChange={(e) => setAlsoSetRating(e.target.checked)}
                        />
                        {t.alsoSetRating}
                      </label>

                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          className="px-3 py-1.5 rounded-lg border text-sm"
                          onClick={() => {
                            setShowAddEvidenceModal(false);
                            setEvidenceMenuPos(null);
                          }}
                        >
                          {t.back}
                        </button>
                        <button
                          type="button"
                          className="px-3 py-1.5 rounded-lg text-sm bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60 shadow-sm"
                          onClick={handleAddEvidenceFromSelection}
                          disabled={!selectedText || !selectedItemId}
                        >
                          {t.addEvidence}
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </div>

        {/* Zebra Controls */}
        {showControls && (
          <div className="flex flex-col">
            <label className="text-sm font-medium mb-1">{t.zebraItems}</label>
            <div className="border rounded-xl bg-gray-50 p-3 max-h-[900px] overflow-y-auto">
              <ZebraControls
                items={items}
                values={zeugnis.itemValues}
                evidence={zeugnis.itemEvidence}
                confidence={zeugnis.itemConfidence}
                onChange={(itemId, value) =>
                  onItemChange(zeugnis.id, itemId, value)
                }
                onEvidenceChange={(itemId, snippets) =>
                  onEvidenceChange(zeugnis.id, itemId, snippets)
                }
                onHoverEvidence={setHighlightedSnippets}
              />
            </div>
          </div>
        )}
      </div>

    </div>
  );
};
