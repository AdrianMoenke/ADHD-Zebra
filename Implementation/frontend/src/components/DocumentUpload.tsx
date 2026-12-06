// frontend/src/components/DocumentUpload.tsx
import React, { useRef, useState } from "react";

interface DocumentUploadProps {
  accept: string;
  label: string;
  helperText?: string;
  subText?: string;
  loadingText?: string;
  isLoading?: boolean;
  disabled?: boolean;
  error?: string;
  warnings?: string[];
  onFileSelected: (file: File) => void;
}

export const DocumentUpload: React.FC<DocumentUploadProps> = ({
  accept,
  label,
  helperText = "",
  subText,
  loadingText,
  isLoading = false,
  disabled = false,
  error,
  warnings,
  onFileSelected,
}) => {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragActive, setDragActive] = useState(false);

  const handleFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    onFileSelected(files[0]);
  };

  return (
    <div className="space-y-2">
      <label className="text-sm font-medium text-slate-700">{label}</label>

      <button
        type="button"
        className={`relative w-full rounded-xl border-2 border-dashed px-4 py-6 text-left transition-colors ${
          dragActive ? "border-blue-400 bg-blue-50" : "border-slate-200 bg-slate-50"
        } ${disabled ? "cursor-not-allowed opacity-60" : "hover:border-blue-300 hover:bg-blue-50/60"}`}
        disabled={disabled || isLoading}
        onClick={() => inputRef.current?.click()}
        onDragEnter={(e) => {
          e.preventDefault();
          if (disabled || isLoading) return;
          setDragActive(true);
        }}
        onDragOver={(e) => {
          e.preventDefault();
          if (disabled || isLoading) return;
          setDragActive(true);
        }}
        onDragLeave={(e) => {
          e.preventDefault();
          setDragActive(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          if (disabled || isLoading) return;
          setDragActive(false);
          handleFiles(e.dataTransfer.files);
        }}
      >
        <div className="flex flex-col gap-1">
          <span className="text-sm text-slate-700 flex items-center gap-2">
            {isLoading && (
              <span className="inline-block w-4 h-4 rounded-full border-2 border-blue-300 border-t-blue-600 animate-spin" />
            )}
            {isLoading ? loadingText || helperText : helperText}
          </span>
          {subText && (
            <span className="text-xs text-slate-500">{subText}</span>
          )}
        </div>
      </button>

      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => handleFiles(e.target.files)}
      />
      {error && (
        <div className="text-xs text-red-600 bg-red-50 border border-red-200 rounded-lg px-2 py-1">
          {error}
        </div>
      )}

      {warnings && warnings.length > 0 && (
        <div className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-2 py-1">
          {warnings.join(" ")}
        </div>
      )}
    </div>
  );
};
