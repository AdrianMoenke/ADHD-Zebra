import { useState } from 'react';
import { History, Trash2, ChevronRight, X, Pencil, Check } from 'lucide-react';
import type { SavedSession } from '../hooks/useSessionHistory';
import { CUTOFF_INTEGRATED } from '../utils/explanations';

interface HistoryPanelProps {
    sessions: SavedSession[];
    onLoad: (session: SavedSession) => void;
    onDelete: (id: string) => void;
    onRename: (id: string, newLabel: string) => void;
    onClose: () => void;
}

export default function HistoryPanel({ sessions, onLoad, onDelete, onRename, onClose }: HistoryPanelProps) {
    const [editingId, setEditingId] = useState<string | null>(null);
    const [editValue, setEditValue] = useState('');

    const startRename = (session: SavedSession) => {
        setEditingId(session.id);
        setEditValue(session.label);
    };

    const commitRename = () => {
        if (editingId && editValue.trim()) {
            onRename(editingId, editValue.trim());
        }
        setEditingId(null);
        setEditValue('');
    };

    return (
        <div
            className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-900/40 backdrop-blur-sm p-4 animate-backdrop-fade"
            onClick={onClose}
        >
            <div
                className="w-full max-w-md bg-white rounded-2xl shadow-2xl overflow-hidden animate-panel-fade"
                onClick={(e) => e.stopPropagation()}
            >
                {/* Header */}
                <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100">
                    <div className="flex items-center gap-2">
                        <History className="w-5 h-5 text-slate-600" />
                        <h2 className="text-base font-bold text-slate-800">Frühere Analysen</h2>
                    </div>
                    <button
                        onClick={onClose}
                        className="text-slate-400 hover:text-slate-600 transition-colors"
                        aria-label="Schließen"
                    >
                        <X className="w-5 h-5" />
                    </button>
                </div>

                {/* Session list */}
                <div className="divide-y divide-slate-50 max-h-[60vh] overflow-y-auto">
                    {sessions.length === 0 ? (
                        <div className="flex flex-col items-center justify-center py-12 text-slate-400">
                            <History className="w-10 h-10 mb-3 opacity-30" />
                            <p className="text-sm">Keine gespeicherten Analysen</p>
                            <p className="text-xs mt-1 text-slate-300">Analysen werden nach dem Upload gespeichert</p>
                        </div>
                    ) : (
                        sessions.map((session) => {
                            const date = new Date(session.savedAt);
                            const timeStr = date.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
                            const dateStr = date.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
                            const idx = session.metrics.integrated_index;
                            const isAuffaellig = idx > CUTOFF_INTEGRATED;
                            const isEditing = editingId === session.id;

                            return (
                                <div key={session.id} className="flex items-center gap-3 px-5 py-4 hover:bg-slate-50 group transition-colors">
                                    {/* Status dot */}
                                    <div className={`w-2.5 h-2.5 rounded-full flex-shrink-0 ${isAuffaellig ? 'bg-red-500' : 'bg-green-500'}`} />

                                    {/* Info */}
                                    <div className="flex-1 min-w-0">
                                        {isEditing ? (
                                            <div className="flex items-center gap-1.5">
                                                <input
                                                    type="text"
                                                    value={editValue}
                                                    onChange={(e) => setEditValue(e.target.value)}
                                                    onKeyDown={(e) => {
                                                        if (e.key === 'Enter') commitRename();
                                                        if (e.key === 'Escape') setEditingId(null);
                                                    }}
                                                    autoFocus
                                                    className="flex-1 min-w-0 px-2 py-1 text-sm font-semibold text-slate-700 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-200 focus:border-blue-400 bg-white"
                                                />
                                                <button
                                                    onClick={commitRename}
                                                    className="p-1 text-slate-500 hover:text-slate-800 transition-colors"
                                                    aria-label="Speichern"
                                                >
                                                    <Check className="w-4 h-4" />
                                                </button>
                                            </div>
                                        ) : (
                                            <div className="flex items-center gap-1 min-w-0">
                                                <p className="text-sm font-semibold text-slate-700 truncate">{session.label}</p>
                                                <button
                                                    onClick={() => startRename(session)}
                                                    className="opacity-0 group-hover:opacity-100 p-0.5 text-slate-300 hover:text-slate-600 transition-all flex-shrink-0"
                                                    aria-label="Umbenennen"
                                                >
                                                    <Pencil className="w-3 h-3" />
                                                </button>
                                            </div>
                                        )}
                                        <p className="text-xs text-slate-400 mt-0.5">
                                            {dateStr} · {timeStr} · {session.files.length} {session.files.length === 1 ? 'Zeugnis' : 'Zeugnisse'}
                                        </p>
                                        <p className="text-xs mt-0.5">
                                            <span className={`font-medium ${isAuffaellig ? 'text-red-600' : 'text-green-700'}`}>
                                                {session.metrics.dominant_subtype}
                                            </span>
                                            <span className="text-slate-400 ml-1">(Index: {idx.toFixed(2)})</span>
                                        </p>
                                    </div>

                                    {/* Actions */}
                                    <div className="flex items-center gap-1 flex-shrink-0">
                                        <button
                                            onClick={() => onDelete(session.id)}
                                            className="opacity-0 group-hover:opacity-100 p-1.5 text-slate-300 hover:text-red-400 transition-all rounded-lg hover:bg-red-50"
                                            aria-label="Löschen"
                                        >
                                            <Trash2 className="w-4 h-4" />
                                        </button>
                                        <button
                                            onClick={() => onLoad(session)}
                                            className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-800 text-white text-xs font-semibold rounded-lg hover:bg-slate-700 transition-colors"
                                        >
                                            Öffnen
                                            <ChevronRight className="w-3 h-3" />
                                        </button>
                                    </div>
                                </div>
                            );
                        })
                    )}
                </div>

                {/* Footer note */}
                <div className="px-6 py-3 bg-slate-50 border-t border-slate-100">
                    <p className="text-xs text-slate-400 text-center">
                        Analysen werden nur für diese Browser-Sitzung gespeichert
                    </p>
                </div>
            </div>
        </div>
    );
}
