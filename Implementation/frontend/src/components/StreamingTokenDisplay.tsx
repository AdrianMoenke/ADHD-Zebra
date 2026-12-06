// frontend/src/components/StreamingTokenDisplay.tsx

import React, { useRef, useEffect, useMemo } from "react";

interface Props {
  tokens: string;
  phase: "negative" | "positive" | "confidence" | "";
  isActive: boolean;
  useReasoning?: boolean;
}

/**
 * Terminal-like display for streaming LLM tokens during prediction.
 * Used in dev mode to visualize the model's generation process.
 * When useReasoning is enabled, the display is taller and highlights reasoning content.
 */
export const StreamingTokenDisplay: React.FC<Props> = ({
  tokens,
  phase,
  isActive,
  useReasoning = false,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom as new tokens arrive
  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [tokens]);

  // Parse tokens to highlight reasoning sections
  const { displayContent, isInReasoning } = useMemo(() => {
    if (!useReasoning) {
      return { displayContent: tokens, isInReasoning: false };
    }

    // Check if we're currently inside a reasoning section
    const hasOpenTag = tokens.includes("<begruendung>");
    const hasCloseTag = tokens.includes("</begruendung>");
    const inReasoning = hasOpenTag && !hasCloseTag;

    return { displayContent: tokens, isInReasoning: inReasoning };
  }, [tokens, useReasoning]);

  const phaseLabel = useMemo(() => {
    if (phase === "negative") {
      return useReasoning ? "Analysiere Symptome (mit Begründung)..." : "Analysiere Symptome...";
    }
    if (phase === "positive") {
      return useReasoning ? "Analysiere Kompetenzen (mit Begründung)..." : "Analysiere Kompetenzen...";
    }
    if (phase === "confidence") {
      return "Berechne Konfidenzwerte...";
    }
    return "";
  }, [phase, useReasoning]);

  // Taller display when reasoning mode is on (more content to show)
  const heightClass = useReasoning ? "max-h-72" : "max-h-48";

  return (
    <div
      ref={containerRef}
      className={`mt-4 p-3 bg-slate-900 rounded-lg text-xs font-mono overflow-y-auto ${heightClass}`}
    >
      {phaseLabel && (
        <div className="text-slate-500 mb-2 text-[10px] uppercase tracking-wider flex items-center gap-2">
          {phaseLabel}
          {isInReasoning && (
            <span className="text-amber-400 normal-case">
              (Reasoning...)
            </span>
          )}
        </div>
      )}
      <pre className={`whitespace-pre-wrap break-words leading-relaxed ${isInReasoning ? "text-amber-300" : "text-green-400"}`}>
        {displayContent}
        {isActive && <span className="animate-pulse text-green-300">|</span>}
      </pre>
    </div>
  );
};
