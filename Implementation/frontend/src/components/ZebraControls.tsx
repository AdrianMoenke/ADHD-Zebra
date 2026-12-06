// frontend/src/components/ZebraControls.tsx

import React, { useState, useMemo } from "react";
import type { ZebraItem } from "../types/zebra_fix";
import { useTranslation } from "../i18n";
import { RatingSelector } from "./ui/RatingSelector";
import { CopyButton } from "./ui/CopyButton";

interface ZebraControlsProps {
  items: ZebraItem[];
  values: Record<string, number>;
  evidence: Record<string, string[]>;
  confidence?: Record<string, number>; // 0.0-1.0, only from Qwen predictor
  onChange: (itemId: string, value: number) => void;
  onEvidenceChange: (itemId: string, evidence: string[]) => void;
  onHoverEvidence?: (snippets: string[]) => void;
}

export const ZebraControls: React.FC<ZebraControlsProps> = ({
  items,
  values,
  evidence,
  confidence,
  onChange,
  onEvidenceChange,
  onHoverEvidence,
}) => {
  const t = useTranslation();

  // Filter state
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedGroup, setSelectedGroup] = useState<string>("all");
  const [showOnlyRated, setShowOnlyRated] = useState(false);
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(new Set());

  // Get unique group names
  const groupNames = useMemo(() => {
    const names = new Set<string>();
    for (const item of items) {
      names.add(item.group);
    }
    return Array.from(names);
  }, [items]);

  // Filter items based on search, group, and rating
  const filteredItems = useMemo(() => {
    return items.filter((item) => {
      // Group filter
      if (selectedGroup !== "all" && item.group !== selectedGroup) {
        return false;
      }
      
      // Rating filter
      if (showOnlyRated && (values[item.id] ?? 0) === 0) {
        return false;
      }
      
      // Search filter
      if (searchQuery.trim()) {
        const query = searchQuery.toLowerCase();
        const matchesId = item.id.toLowerCase().includes(query);
        const matchesLabel = item.label.toLowerCase().includes(query);
        const matchesDesc = item.description.toLowerCase().includes(query);
        if (!matchesId && !matchesLabel && !matchesDesc) {
          return false;
        }
      }
      
      return true;
    });
  }, [items, values, selectedGroup, showOnlyRated, searchQuery]);

  // Group filtered items
  const groups = useMemo(() => {
    const map = new Map<string, ZebraItem[]>();
    for (const item of filteredItems) {
      if (!map.has(item.group)) map.set(item.group, []);
      map.get(item.group)!.push(item);
    }
    return Array.from(map.entries());
  }, [filteredItems]);

  // Count rated items
  const ratedCount = useMemo(() => {
    return items.filter((item) => (values[item.id] ?? 0) > 0).length;
  }, [items, values]);

  // Count items rated > 0 but missing evidence
  const missingEvidenceCount = useMemo(() => {
    return items.filter((item) => {
      const rating = values[item.id] ?? 0;
      if (rating === 0) return false;
      const snippets = evidence[item.id] ?? [];
      return !snippets.some((s) => s.trim() !== "");
    }).length;
  }, [items, values, evidence]);

  const toggleGroupCollapse = (groupName: string) => {
    setCollapsedGroups((prev) => {
      const next = new Set(prev);
      if (next.has(groupName)) {
        next.delete(groupName);
      } else {
        next.add(groupName);
      }
      return next;
    });
  };

  if (!items.length) {
    return <p className="text-sm text-gray-500">{t.noItemsLoaded}</p>;
  }

  return (
    <div className="space-y-3 text-left">
      {/* Filter Controls */}
      <div className="sticky top-0 bg-gray-50 pb-2 space-y-2 border-b border-gray-200 z-10">
        {/* Search */}
        <input
          type="text"
          className="w-full border rounded-lg px-3 py-1.5 text-sm"
          placeholder={t.searchItems}
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
        />
        
        <div className="flex flex-wrap gap-2 items-center">
          {/* Group filter */}
          <select
            className="border rounded-lg px-2 py-1 text-xs"
            value={selectedGroup}
            onChange={(e) => setSelectedGroup(e.target.value)}
          >
            <option value="all">{t.allGroups}</option>
            {groupNames.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
          
          {/* Show only rated checkbox */}
          <label className="flex items-center gap-1.5 text-xs text-slate-600 cursor-pointer">
            <input
              type="checkbox"
              className="w-3.5 h-3.5"
              checked={showOnlyRated}
              onChange={(e) => setShowOnlyRated(e.target.checked)}
            />
            {t.onlyRated} ({ratedCount})
          </label>
        </div>
        
        {/* Results count */}
        <div className="text-xs text-slate-500">
          {filteredItems.length} {t.itemsOf} {items.length} {t.items}
        </div>
      </div>

      {/* Evidence validation warning banner */}
      {missingEvidenceCount > 0 && (
        <div className="flex items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2">
          <svg className="w-4 h-4 text-amber-600 shrink-0" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126ZM12 15.75h.007v.008H12v-.008Z" />
          </svg>
          <span className="text-xs text-amber-800">
            {t.evidenceMissingSummary.replace("{n}", String(missingEvidenceCount))}
          </span>
        </div>
      )}

      {/* Items grouped */}
      {groups.map(([groupName, groupItems]) => {
        const isCollapsed = collapsedGroups.has(groupName);
        const groupRatedCount = groupItems.filter((item) => (values[item.id] ?? 0) > 0).length;
        
        return (
          <div key={groupName} className="space-y-2">
            {/* Group Label - Clickable to collapse */}
            <button
              type="button"
              className="flex items-center gap-2 w-full text-left"
              onClick={() => toggleGroupCollapse(groupName)}
            >
              <span className="text-xs">{isCollapsed ? "▶" : "▼"}</span>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 flex-1">
                {groupName}
              </h3>
              <span className="text-xs text-slate-400">
                {groupRatedCount > 0 && `${groupRatedCount} ${t.rated} · `}
                {groupItems.length} {t.items}
              </span>
            </button>

            {!isCollapsed && (
              <div className="space-y-3">
                {groupItems.map((item) => {
              const currentValue = values[item.id] ?? 0;
              const snippets = evidence[item.id] ?? [];

              const hasEvidence = snippets.length > 0 && snippets.some(s => s.trim() !== "");
              const isPositive = item.polarity === "P";

              return (
                <div
                  key={item.id}
                  className={`border rounded-lg p-2 shadow-sm transition-colors ${
                    isPositive
                      ? "border-l-4 border-l-emerald-400 bg-emerald-50/40"
                      : "bg-white"
                  } ${
                    hasEvidence ? "cursor-pointer hover:border-amber-400 hover:bg-amber-50" : ""
                  }`}
                  onMouseEnter={() => {
                    if (hasEvidence && onHoverEvidence) {
                      onHoverEvidence(snippets.filter(s => s.trim() !== ""));
                    }
                  }}
                  onMouseLeave={() => {
                    if (onHoverEvidence) {
                      onHoverEvidence([]);
                    }
                  }}
                >
                  {/* Item Label + Beschreibung */}
                  <div className="font-medium text-slate-800 flex items-center gap-2 flex-wrap">
                    <span className="opacity-70 text-slate-500 text-xs">
                      [{item.id}]
                    </span>
                    <span>{item.label}</span>
                    <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-full ${
                      isPositive
                        ? "bg-emerald-100 text-emerald-700"
                        : "bg-slate-100 text-slate-500"
                    }`}>
                      {isPositive ? t.polarityCompetence : t.polaritySymptom}
                    </span>
                    {hasEvidence && (
                      <span className="text-xs text-amber-600" title={t.hoverToHighlight}>
                        🔍
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-slate-600 mb-2">
                    {item.description}
                  </div>

                  {/* Rating Dropdown */}
                  <div className="flex items-center gap-2 mb-2">
                    <label className="text-xs text-slate-600 whitespace-nowrap">
                      {t.rating}:
                    </label>
                    <div className="flex-1 max-w-[240px]">
                      <RatingSelector
                        polarity={item.polarity}
                        value={currentValue}
                        allowedValues={item.allowed_values}
                        onChange={(value) => onChange(item.id, value)}
                      />
                    </div>
                    {/* Confidence score (only from Qwen) */}
                    {confidence?.[item.id] !== undefined && (
                      <span
                        className={`text-xs font-medium ${
                          confidence[item.id] >= 0.8
                            ? "text-green-600"
                            : confidence[item.id] >= 0.5
                            ? "text-amber-500"
                            : "text-red-500"
                        }`}
                        title={`Model confidence: ${Math.round(confidence[item.id] * 100)}%`}
                      >
                        {Math.round(confidence[item.id] * 100)}%
                      </span>
                    )}
                  </div>

                  {/* Warning: rated but no evidence */}
                  {currentValue > 0 && !hasEvidence && (
                    <div className="flex items-center gap-1.5 mb-2 px-2 py-1 rounded bg-amber-50 border border-amber-200">
                      <svg className="w-3.5 h-3.5 text-amber-500 shrink-0" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126ZM12 15.75h.007v.008H12v-.008Z" />
                      </svg>
                      <span className="text-[11px] text-amber-700">{t.evidenceMissing}</span>
                    </div>
                  )}

                  {/* Evidence Section */}
                  <div className="text-xs text-slate-600 mb-1 font-semibold">
                    {t.evidence}:
                  </div>
                  <p className="text-[11px] text-slate-500 mb-1">
                    {t.evidenceSelectionHint}
                  </p>

                  <div className="space-y-1">
                    {snippets.map((snippet, idx) => (
                      <div key={idx} className="flex items-center gap-2">
                        <input
                          type="text"
                          className="w-full border rounded px-2 py-1 text-xs"
                          value={snippet}
                          placeholder={t.evidencePlaceholder}
                          onChange={(e) => {
                            const updated = [...snippets];
                            updated[idx] = e.target.value;
                            onEvidenceChange(item.id, updated);
                          }}
                        />

                        <CopyButton text={snippet} className="shrink-0" />

                        {/* Remove button */}
                        <button
                          className="text-red-500 text-xs px-1"
                          onClick={() => {
                            const updated = snippets.filter((_, i) => i !== idx);
                            onEvidenceChange(item.id, updated);
                          }}
                        >
                          x
                        </button>
                      </div>
                    ))}
                  </div>

                  {/* Add button */}
                  {snippets.length < 2 && (
                    <button
                      className="text-blue-600 text-xs mt-1"
                      onClick={() => {
                        const selection =
                          typeof window !== "undefined"
                            ? window.getSelection()?.toString().trim()
                            : "";
                        const snippet = selection && selection.length > 0 ? selection : "";
                        const updated = [...snippets, snippet];
                        onEvidenceChange(item.id, updated);
                      }}
                    >
                      {t.addEvidence}
                    </button>
                  )}
                </div>
              );
            })}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};
