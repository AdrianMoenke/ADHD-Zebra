// frontend/src/components/ui/RatingSelector.tsx
import React from "react";
import type { Polarity } from "../../types/zebra_fix";
import { useTranslation } from "../../i18n";

interface RatingSelectorProps {
  polarity: Polarity;
  value: number;
  allowedValues: number[];
  onChange: (value: number) => void;
}

const baseOptions = {
  N: [
    { value: 0, labelKey: "ratingSymptomNone", className: "text-slate-500" },
    { value: 1, labelKey: "ratingSymptomMild", className: "text-amber-600" },
    { value: 2, labelKey: "ratingSymptomStrong", className: "text-red-600" },
  ],
  P: [
    { value: 0, labelKey: "ratingCompetenceNone", className: "text-slate-500" },
    { value: 1, labelKey: "ratingCompetencePresent", className: "text-emerald-600" },
  ],
} as const;

export const RatingSelector: React.FC<RatingSelectorProps> = ({
  polarity,
  value,
  allowedValues,
  onChange,
}) => {
  const t = useTranslation();
  const options =
    baseOptions[polarity].filter((opt) => allowedValues.includes(opt.value)) ||
    [];
  const current = options.find((opt) => opt.value === value);

  return (
    <select
      className={`w-full border rounded-md px-2 py-1 text-sm ${
        current?.className || "text-slate-700"
      }`}
      value={value}
      onChange={(event) => onChange(Number(event.target.value))}
      aria-label={t.rating}
    >
      {options.map((opt) => (
        <option key={opt.value} value={opt.value} className="text-slate-700">
          {t[opt.labelKey as keyof typeof t]}
        </option>
      ))}
    </select>
  );
};
