import { useState, useRef, useEffect } from 'react'
import type { DragEvent } from 'react'
import { UploadFileItem, UploadProps } from '../types'

// Verfügbare Klassenstufen
const AVAILABLE_YEARS = [1, 2, 3, 4];
const isSupportedUploadFile = (file: File) => {
  const name = file.name.toLowerCase();
  const isPdf = name.endsWith('.pdf') || file.type === 'application/pdf';
  const isTxt = name.endsWith('.txt') || file.type.includes('text');
  const isImage = ['.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp', '.webp'].some(ext => name.endsWith(ext)) || file.type.startsWith('image/');
  return isPdf || isTxt || isImage;
};

import { ArrowLeft, ArrowRight, Upload as UploadIcon, BookOpen, ShieldCheck, Cpu } from 'lucide-react';

export default function Upload({ onUpload, onSelectionChange, onBack, onImportSession, onShowInstruction, onShowDisclaimer, onShowAIUsage }: UploadProps) {
  const [isDragging, setIsDragging] = useState(false)
  const [selectedItems, setSelectedItems] = useState<UploadFileItem[]>([])
  const [isUploading, setIsUploading] = useState(false);
  const [step, setStep] = useState(1); // 1: Upload, 2: Grade Selection

  const fileInputRef = useRef<HTMLInputElement>(null)

  // Notify parent about selection state
  useEffect(() => {
    if (onSelectionChange) {
      onSelectionChange(selectedItems.length > 0);
    }
  }, [selectedItems, onSelectionChange]);

  // If items are cleared, go back to step 1
  useEffect(() => {
    if (selectedItems.length === 0 && step > 1) {
      setStep(1);
    }
  }, [selectedItems, step]);

  // --- HELPER: DATEIEN HINZUFÜGEN ---
  const addFiles = (files: File[]) => {
    try {
      const newItems: UploadFileItem[] = files.map(file => {
        // Fallback for older browsers like older Safari
        const secureId = (typeof crypto !== 'undefined' && crypto.randomUUID)
          ? crypto.randomUUID()
          : Math.random().toString(36).substring(2, 15);

        return {
          id: secureId,
          file: file,
          year: 0, // 0 = Bitte wählen
          isHalfYear: false
        };
      });

      setSelectedItems(prev => [...prev, ...newItems]);
      setStep(2);
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : String(err);
      alert("Fehler beim Hinzufügen der Datei: " + errorMessage);
      console.error(err);
    }
  }

  const handleJsonImport = (file: File) => {
    if (!onImportSession) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const result = e.target?.result as string;
        const data = JSON.parse(result);
        if (data && data.files && data.metrics) {
          onImportSession(data);
        } else {
          alert("Die hochgeladene JSON-Datei hat nicht das erwartete Format (es fehlen 'files' oder 'metrics').");
        }
      } catch {
        alert("Fehler beim Lesen der JSON-Datei.");
      }
    };
    reader.readAsText(file);
  };

  // --- DRAG & DROP HANDLER ---
  useEffect(() => {
    // Prevent default browser behavior if file is dropped outside dropzone
    const preventGlobal = (e: Event) => e.preventDefault();
    window.addEventListener('dragover', preventGlobal, false);
    window.addEventListener('drop', preventGlobal, false);
    return () => {
      window.removeEventListener('dragover', preventGlobal, false);
      window.removeEventListener('drop', preventGlobal, false);
    };
  }, []);

  const handleDragEnter = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.dataTransfer) {
      e.dataTransfer.dropEffect = 'copy';
    }
    setIsDragging(true);
  }

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
  }

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.dataTransfer) {
      e.dataTransfer.dropEffect = 'copy';
    }
  }

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);

    let droppedFiles: File[] = [];
    if (e.dataTransfer.items) {
      // Use DataTransferItemList interface to access the file(s)
      droppedFiles = Array.from(e.dataTransfer.items)
        .filter(item => item.kind === 'file')
        .map(item => item.getAsFile() as File)
        .filter(file => file !== null);
    } else if (e.dataTransfer.files) {
      // Use DataTransfer interface to access the file(s)
      droppedFiles = Array.from(e.dataTransfer.files);
    }

    // Check for JSON session import first
    const jsonFile = droppedFiles.find(f => f.name.toLowerCase().endsWith('.json') || f.type.includes('json'));
    if (jsonFile) {
      handleJsonImport(jsonFile);
      return;
    }

    // Explicitly filter for allowed types so we don't proceed with unsupported formats
    const validFiles = droppedFiles.filter(isSupportedUploadFile);

    if (validFiles.length > 0) {
      addFiles(validFiles);
    } else if (droppedFiles.length > 0) {
      alert("Bitte laden Sie nur PDF-, TXT- oder Bilddateien hoch (erkannt als inkompatibel).");
    }
  }

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      const selected = Array.from(e.target.files);
      
      const jsonFile = selected.find(f => f.name.toLowerCase().endsWith('.json') || f.type.includes('json'));
      if (jsonFile) {
        handleJsonImport(jsonFile);
        e.target.value = '';
        return;
      }

      const validFiles = selected.filter(isSupportedUploadFile);

      if (validFiles.length > 0) {
        addFiles(validFiles);
      } else if (selected.length > 0) {
        alert("Bitte laden Sie nur PDF-, TXT- oder Bilddateien hoch (erkannt als inkompatibel).");
      }
    }
    e.target.value = '';
  }



  // --- METADATA UPDATE ---
  const updateMeta = (id: string, field: keyof UploadFileItem, value: UploadFileItem[keyof UploadFileItem]) => {
    setSelectedItems(prev => prev.map(item =>
      item.id === id ? { ...item, [field]: value } : item
    ));
  }

  const updateItem = (id: string, updates: Partial<UploadFileItem>) => {
    setSelectedItems(prev => prev.map(item => item.id === id ? { ...item, ...updates } : item));
  };

  const handleRemoveFile = (id: string) => {
    setSelectedItems(prev => prev.filter(item => item.id !== id));
  }

  // --- VALIDATION HELPER ---
  const getCollisionError = (item: UploadFileItem): string | null => {
    if (item.year === 0) return "Bitte Klasse wählen";
    const duplicate = selectedItems.find(other =>
      other.id !== item.id &&
      other.year === item.year &&
      other.isHalfYear === item.isHalfYear
    );
    if (duplicate) return "Doppelte Belegung!";
    return null;
  };

  const getYearUsageCount = (year: number) => {
    return selectedItems.filter(i => i.year === year).length;
  };

  const isStartAllowed = selectedItems.length > 0 && selectedItems.every(item => {
    if (item.year === 0) return false;
    const collision = selectedItems.some(
      other => other.id !== item.id && other.year === item.year && other.isHalfYear === item.isHalfYear
    );
    if (collision && !item.isRepeating) return false;
    return true;
  });


  // --- START ---
  const handleStartAnalysis = async () => {
    if (!isStartAllowed || isUploading) return;

    // Button SOFORT sperren, damit der Nutzer nicht mehrfach klickt
    // (der LLM-Status-Check kann mehrere Sekunden dauern).
    setIsUploading(true);

    try {
      // The prototype uses the configured KIT LLM backend.
      try {
        const res = await fetch("/api/system/llm_status");
        const data = await res.json();
        if (data.status !== "ok") {
          alert(data.details || "Das konfigurierte KIT-Modell ist nicht erreichbar. Bitte API-Konfiguration und Backend prüfen.");
          setIsUploading(false);
          return;
        }
      } catch (e) {
        console.error("Connection check failed", e);
        alert("Verbindungsprüfung fehlgeschlagen. Ist das Backend erreichbar?");
        setIsUploading(false);
        return;
      }

      await onUpload(selectedItems);
    } finally {
      setIsUploading(false);
    }
  }

  // --- HEADER CONTENT ---
  const getHeaderContent = () => {
    switch (step) {
      case 1:
        return {
          step: "Schritt 1 / 2",
          title: "Zeugnisse hochladen",
          desc: "Diese Analyse bezieht sich auf genau einen Patienten. Laden Sie ein oder mehrere Zeugnisse dieser Person hoch."
        };
      case 2:
        return {
          step: "Schritt 2 / 2",
          title: "Klassenstufen wählen",
          desc: "Bitte ordnen Sie jedem Zeugnis die entsprechende Klasse (1-4) und das Halbjahr zu."
        };
      default:
        return { step: "", title: "", desc: "" };
    }
  };

  const header = getHeaderContent();

  return (
    <div className="w-full font-sans flex flex-col min-h-screen">
      <div className="flex-1 overflow-y-auto">
      <div id="upload-stepper" className="w-full max-w-4xl mx-auto border-b border-slate-100 pb-6 mb-8 pt-2">
        <div className="flex items-center justify-center gap-4">
          {[1, 2, 3].map((s) => (
            <div key={s} className="flex items-center gap-4">
              <div className={`
                w-10 h-10 rounded-full flex items-center justify-center text-sm font-bold transition-all duration-500 z-10
                ${step === s
                  ? 'bg-slate-800 text-white shadow-lg scale-110 ring-4 ring-slate-100 delay-300'
                  : step > s
                    ? 'bg-slate-200 text-slate-600'
                    : 'bg-slate-100 text-slate-300'}
              `}>
                {step > s ? <i className="fa-solid fa-check text-lg animate-scale-in"></i> : s}
              </div>
              {s < 3 && (
                <div className="w-12 h-1 bg-slate-100 rounded-full relative overflow-hidden">
                  <div
                    className={`absolute top-0 left-0 h-full bg-slate-300 transition-all duration-700 ease-out ${step > s ? 'w-full' : 'w-0'}`}
                  />
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className={`w-full mx-auto text-center relative transition-all duration-500 ${step === 2 ? 'max-w-6xl' : 'max-w-4xl'}`}>
        <div className="mb-8">
          <h2 className="text-3xl font-bold text-slate-800 mb-2 transition-all">{header.title}</h2>
          <p className="text-slate-500 max-w-lg mx-auto transition-all">
            {header.desc}
          </p>
              <p className="mx-auto mt-3 max-w-xl rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm font-medium text-amber-800">
                Wichtig: Eine Analyse umfasst immer genau einen Patienten. Mehrere hochgeladene Zeugnisse müssen zu derselben Person gehören.
              </p>
        </div>

        <input
          type="file"
          ref={fileInputRef}
          multiple
          onChange={handleFileSelect}
          className="hidden"
          accept=".pdf,.txt,.json,.png,.jpg,.jpeg,.tif,.tiff,.bmp,.webp"
        />

        {/* STEP 1: UPLOAD */}
        {step === 1 && (
          <div className="animate-pop-in">
            {/* Main Upload Container */}
            <div
              id="upload-dropzone"
              className={`group cursor-pointer relative flex flex-col items-center justify-center p-10 rounded-xl transition-all duration-300 w-full max-w-lg mx-auto bg-white border-2 border-dashed ${isDragging ? 'border-blue-500 bg-blue-50 shadow-blue-200' : 'border-slate-300 hover:border-blue-400 hover:shadow-lg'}`}
              onDragEnter={handleDragEnter}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
            >
              {/* Interactive Card */}
              <div className="relative w-16 h-16 mb-5">
                <div className={`
                    absolute inset-0 rounded-xl border-2 border-dashed border-blue-400
                    transition-opacity duration-300 pointer-events-none
                    ${isDragging ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'}
                  `} />
                <div className={`
                    absolute inset-0 bg-slate-50 rounded-xl shadow-lg border border-slate-100
                    flex items-center justify-center
                    transition-all duration-300 ease-out transform
                    ${isDragging ? '-translate-y-2 -translate-x-2 shadow-xl' : 'group-hover:-translate-y-2 group-hover:-translate-x-2 group-hover:shadow-xl'}
                  `}>
                  <UploadIcon className="w-6 h-6 text-slate-700" strokeWidth={1.5} />
                </div>
              </div>

              {/* Text */}
              <h3 className="text-lg font-bold text-slate-800 mb-2 pointer-events-none select-none">Dateien hier ablegen</h3>
              <p className="text-sm text-slate-400 font-medium pointer-events-none select-none text-center">
                Unterstützte Formate: PDF, TXT, Bilddateien, JSON
              </p>
            </div>


          </div>
        )}

        {/* STEP 2: CLASSIFICATION */}
        {step === 2 && (
          <div className="animate-slide-in-right">
            <ul className="grid grid-cols-1 md:grid-cols-3 gap-8 mb-8 max-h-[500px] overflow-y-auto overflow-x-hidden custom-scrollbar p-1">
              {selectedItems.map((item) => {
                const error = getCollisionError(item);
                const isError = !!error && item.year !== 0;
                return (
                  <li key={item.id} className={`group relative flex flex-col p-4 rounded-xl border transition-all shadow-lg hover:shadow-xl ${isError ? 'bg-red-50 border-red-300' : 'bg-white border-slate-200 hover:border-blue-300'}`}>
                    <div className="flex justify-between items-start mb-3">
                      <div className="flex items-center gap-3 overflow-hidden flex-1 min-w-0 mr-2">
                        <div className={`w-10 h-10 rounded-lg shrink-0 flex items-center justify-center shadow-sm ${item.file.name.toLowerCase().endsWith('.pdf') ? 'bg-gradient-to-br from-red-400 to-red-600 text-white' : 'bg-gradient-to-br from-blue-400 to-blue-600 text-white'}`}>
                          <i className={`fa-solid ${item.file.name.toLowerCase().endsWith('.pdf') ? 'fa-file-pdf' : 'fa-file-lines'} text-lg`}></i>
                        </div>
                        <div className="flex flex-col overflow-hidden text-left w-full items-start">
                          <span className="truncate font-semibold text-slate-700 text-sm" title={item.file.name}>{item.file.name}</span>
                          <span className="text-xs text-gray-400 font-medium text-left">{(item.file.size / 1024).toFixed(1)} KB</span>
                        </div>
                      </div>
                      <button onClick={(e) => { e.stopPropagation(); handleRemoveFile(item.id) }} className="absolute -top-2 -right-2 w-6 h-6 rounded-full bg-white border border-slate-200 text-slate-400 hover:text-red-500 hover:border-red-200 hover:bg-red-50 flex items-center justify-center shadow-sm transition-all opacity-0 group-hover:opacity-100 z-10">
                        <i className="fa-solid fa-times text-xs"></i>
                      </button>
                    </div>

                    <div className="flex items-end gap-3 text-sm mt-auto">
                      <div className="flex flex-col gap-1 flex-1 items-start">
                        <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider leading-none text-left">Klasse:</span>
                        <div className="flex gap-1 w-full">
                          {AVAILABLE_YEARS.map(year => {
                            const isFull = getYearUsageCount(year) >= 2;
                            const isCurrent = item.year === year;
                            const disabled = !isCurrent && isFull;
                            return (
                              <button
                                key={year}
                                onClick={(e) => { e.stopPropagation(); if (!disabled) updateMeta(item.id, 'year', year); }}
                                title={`Klasse ${year}`}
                                className={`
                                  flex-1 py-1.5 rounded-lg text-xs font-bold border transition-all
                                  ${isCurrent
                                    ? 'bg-blue-50 border-blue-600 text-blue-700 shadow-sm'
                                    : disabled
                                      ? 'bg-slate-50 border-slate-100 text-slate-300 cursor-not-allowed'
                                      : 'bg-white border-slate-200 text-slate-500 hover:border-slate-400 hover:text-slate-700'
                                  }
                                `}
                                disabled={disabled}
                              >
                                {year}
                              </button>
                            );
                          })}
                        </div>
                      </div>

                      <div className="w-px h-8 bg-slate-200 mx-1"></div>

                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          updateMeta(item.id, 'isHalfYear', !item.isHalfYear);
                        }}
                        title="Halbjahr"
                        className={`
                          px-3 py-1.5 rounded-lg text-xs font-bold border transition-all cursor-pointer uppercase tracking-wider
                          ${item.isHalfYear
                            ? 'bg-blue-50 border-blue-600 text-blue-700 shadow-sm'
                            : 'bg-white border-slate-200 text-slate-500 hover:border-slate-300 hover:bg-slate-50'
                          }
                        `}
                      >
                        Halbjahr
                      </button>
                    </div>
                    {isError && <div className="mt-2 text-red-600 text-xs font-bold flex items-center bg-red-100/50 p-1.5 rounded"><i className="fa-solid fa-triangle-exclamation mr-1.5"></i>Doppelte Belegung!</div>}
                    {(() => {
                      const collision = selectedItems.some(
                        other => other.id !== item.id && other.year === item.year && item.year !== 0 && other.isHalfYear === item.isHalfYear
                      );
                      return collision ? (
                        <div className="flex items-center gap-2 mt-2">
                          <input
                            type="checkbox"
                            id={`repeat-${item.id}`}
                            checked={item.isRepeating ?? false}
                            onChange={e => updateItem(item.id, { isRepeating: e.target.checked })}
                            className="w-4 h-4"
                          />
                          <label htmlFor={`repeat-${item.id}`} className="text-sm text-amber-700 font-medium">
                            Als Wiederholung markieren
                          </label>
                        </div>
                      ) : null;
                    })()}
                  </li>
                );
              })}

              {/* Add more files card */}
              <li
                className="flex flex-col items-center justify-center p-4 rounded-xl border-2 border-dashed border-slate-200 hover:border-blue-400 hover:bg-blue-50/30 transition-all cursor-pointer min-h-[140px]"
                onClick={() => fileInputRef.current?.click()}
              >
                <i className="fa-solid fa-plus text-xl text-slate-300 mb-2"></i>
                <span className="text-sm font-medium text-slate-400">Weitere Dateien</span>
              </li>
            </ul>


          </div>
        )}


      </div>

      </div>

      {/* Sticky bottom footer */}
      <div className="sticky bottom-0 bg-white border-t border-slate-200 px-4 py-3 shadow-lg">
        <div className="w-full max-w-6xl mx-auto flex items-center justify-between gap-4">
          {/* Left: Zurück + help links */}
          <div className="flex items-center gap-1 flex-wrap">
            <button
              onClick={step === 1 ? onBack : () => setSelectedItems([])}
              className="flex items-center text-slate-500 hover:text-slate-800 transition-colors group px-3 py-2 rounded-lg hover:bg-slate-50"
            >
              <ArrowLeft className="w-4 h-4 mr-1.5 group-hover:-translate-x-1 transition-transform" />
              Zurück
            </button>

            <span className="text-slate-200 text-lg select-none">|</span>

            {onShowInstruction && (
              <button
                onClick={onShowInstruction}
                className="flex items-center gap-1.5 text-sm text-slate-500 hover:text-blue-600 transition-colors group px-3 py-2 rounded-lg hover:bg-slate-50"
              >
                <BookOpen className="w-4 h-4 text-slate-400 group-hover:text-blue-500 transition-colors" />
                Nutzungsanleitung
              </button>
            )}
            {onShowDisclaimer && (
              <button
                onClick={onShowDisclaimer}
                className="flex items-center gap-1.5 text-sm text-slate-500 hover:text-blue-600 transition-colors group px-3 py-2 rounded-lg hover:bg-slate-50"
              >
                <ShieldCheck className="w-4 h-4 text-slate-400 group-hover:text-blue-500 transition-colors" />
                Disclaimer
              </button>
            )}
            {onShowAIUsage && (
              <button
                onClick={onShowAIUsage}
                className="flex items-center gap-1.5 text-sm text-slate-500 hover:text-blue-600 transition-colors group px-3 py-2 rounded-lg hover:bg-slate-50"
              >
                <Cpu className="w-4 h-4 text-slate-400 group-hover:text-blue-500 transition-colors" />
                KI-Nutzungshinweise
              </button>
            )}
          </div>

          {/* Right: Analyse starten (step 2 only) */}
          {step === 2 && (
            <button
              onClick={handleStartAnalysis}
              disabled={!isStartAllowed || isUploading}
              className={`
              relative overflow-hidden font-bold py-3 px-8 rounded-full shadow-lg transition-all group shrink-0
              ${isStartAllowed
                  ? 'bg-white text-slate-700 border border-slate-200 hover:shadow-xl hover:border-slate-700 cursor-pointer'
                  : 'bg-slate-200 text-slate-400 cursor-not-allowed'}
             `}
            >
              {isStartAllowed && (
                <span className="absolute inset-0 w-0 bg-slate-700 transition-all duration-300 ease-out group-hover:w-full"></span>
              )}
              <span className={`relative z-10 flex items-center gap-2 transition-colors duration-300 ${isStartAllowed ? 'group-hover:text-white' : ''}`}>
                {isUploading ? "Wird gestartet..." : "Analyse starten"}
                {!isUploading && <ArrowRight className={`w-4 h-4 transition-transform ${isStartAllowed ? 'group-hover:translate-x-1' : ''}`} />}
              </span>
            </button>
          )}
        </div>
      </div>

    </div>
  )
}
