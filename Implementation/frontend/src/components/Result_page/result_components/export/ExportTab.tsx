import { useMemo } from 'react';
import { FileDown, Calendar } from 'lucide-react';
import { AnalysisFile, AnalysisMetrics } from '../../../../types';
import { ReportGenerator } from '../../../../utils/ReportGenerator';

interface ExportTabProps {
    files: AnalysisFile[];
    metrics: AnalysisMetrics | null;
}

export default function ExportTab({ files, metrics }: ExportTabProps) {
    const finishedCount = useMemo(() => {
        if (!files) return 0;
        return files.filter((f) => f.status === 'done').length;
    }, [files]);

    const handleDownloadPDF = () => {
        ReportGenerator.generatePDF({ files, metrics });
    };

    const today = new Date().toLocaleDateString('de-DE', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
    });

    return (
        <div>
            {/* Header */}
            <div className="result-content-header">
                <h1>Export</h1>
                <p>Ergebnisse als Bericht herunterladen</p>
            </div>

            {/* Export panel */}
            <div id="export-tab" className="export-panel">
                <h3>PDF-Report generieren</h3>
                <p className="export-desc">
                    Erstellen Sie einen druckfertigen Bericht mit allen Analyse-Ergebnissen, Scores und
                    Entwicklungsverläufen.
                </p>

                <div className="export-info-row">
                    <span className="label">Analysierte Dokumente</span>
                    <span className="value">{finishedCount} / {files.length}</span>
                </div>

                <div className="export-info-row">
                    <span className="label">Integrierter Index</span>
                    <span className="value">
                        {metrics?.integrated_index !== undefined
                            ? metrics.integrated_index.toFixed(2)
                            : 'N/A'}
                    </span>
                </div>

                <div className="export-info-row">
                    <span className="label">Dominanter Subtyp</span>
                    <span className="value">{metrics?.dominant_subtype || '–'}</span>
                </div>

                <div className="export-info-row">
                    <span className="label flex items-center gap-1">
                        <Calendar size={14} />
                        Datum
                    </span>
                    <span className="value">{today}</span>
                </div>

                <div className="export-actions">
                    <button className="btn-export primary" onClick={handleDownloadPDF}>
                        <FileDown size={18} />
                        Report herunterladen
                    </button>
                </div>

                <p className="text-xs text-slate-400 mt-6">
                    Die generierte PDF enthält keine klinische Diagnose. Dieses Dokument dient
                    ausschließlich als Unterstützung für Fachpersonal.
                </p>
            </div>
        </div>
    );
}
