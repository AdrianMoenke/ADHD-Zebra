import { useState } from 'react';
import { OcrExtractedFile } from '../types';

interface OcrTextEditorProps {
  files: OcrExtractedFile[];
  onSave: (editedFiles: { file_id: string; text: string }[]) => void;
  onCancel: () => void;
}

export default function OcrTextEditor({ files, onSave, onCancel }: OcrTextEditorProps) {
  const [texts, setTexts] = useState<Record<string, string>>(
    Object.fromEntries(files.map(f => [f.file_id, f.extracted_text]))
  );
  const [activeFileId, setActiveFileId] = useState(files[0]?.file_id ?? '');

  const activeFile = files.find(f => f.file_id === activeFileId);

  return (
    <div className="flex flex-col h-screen bg-slate-50">
      {/* Header */}
      <div className="bg-white border-b border-slate-200 px-6 py-4 shrink-0">
        <h1 className="text-xl font-bold text-slate-900">Zeugnistext prüfen und bearbeiten</h1>
        <p className="text-sm text-slate-500 mt-1">
          Prüfen Sie den extrahierten Text und korrigieren Sie ggf. OCR-Fehler, bevor die Analyse startet.
        </p>
      </div>

      {/* File Tabs — only if multiple files */}
      {files.length > 1 && (
        <div className="bg-white border-b border-slate-200 px-6 flex gap-2 overflow-x-auto shrink-0">
          {files.map(f => (
            <button
              key={f.file_id}
              onClick={() => setActiveFileId(f.file_id)}
              className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap ${
                f.file_id === activeFileId
                  ? 'border-slate-800 text-slate-900'
                  : 'border-transparent text-slate-500 hover:text-slate-700'
              }`}
            >
              {f.year ? `Klasse ${f.year}${f.is_half_year ? ' (HJ)' : ''}` : f.filename}
            </button>
          ))}
        </div>
      )}

      {/* Text Editor Area */}
      <div className="flex-1 overflow-y-auto px-6 py-4">
        {activeFile && (
          <div className="max-w-4xl mx-auto">
            <p className="text-xs text-slate-400 mb-2">{activeFile.filename}</p>
            <textarea
              value={texts[activeFileId] ?? ''}
              onChange={e => setTexts(prev => ({ ...prev, [activeFileId]: e.target.value }))}
              className="w-full min-h-[60vh] p-4 border border-slate-200 rounded-xl font-serif text-slate-800 text-sm leading-relaxed resize-y focus:outline-none focus:ring-2 focus:ring-slate-400 bg-white shadow-sm"
              placeholder="Extrahierter Text erscheint hier..."
              spellCheck={false}
            />
          </div>
        )}
      </div>

      {/* Sticky Footer — always visible */}
      <div className="sticky bottom-0 bg-white border-t border-slate-200 px-6 py-4 flex items-center justify-between shadow-lg shrink-0">
        <button
          onClick={onCancel}
          className="px-6 py-2.5 rounded-full border border-slate-300 text-slate-600 font-semibold hover:bg-slate-50 transition-colors"
        >
          Abbrechen
        </button>
        <button
          onClick={() => onSave(files.map(f => ({ file_id: f.file_id, text: texts[f.file_id] ?? f.extracted_text })))}
          className="px-8 py-2.5 rounded-full bg-slate-800 text-white font-bold hover:bg-slate-900 transition-colors shadow-md"
        >
          Speichern und analysieren
        </button>
      </div>
    </div>
  );
}
