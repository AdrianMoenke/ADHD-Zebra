import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';
import { AnalysisMetrics, AnalysisFile, AnalysisCategory } from '../types';
import { getCategoryLabel } from './categoryLabel';

interface ReportData {
    files: AnalysisFile[];
    metrics: AnalysisMetrics | null;
}

export class ReportGenerator {
    static generatePDF(data: ReportData, sessionId?: string) {
        const doc = new jsPDF();
        const pageWidth = doc.internal.pageSize.width;

        // Title
        doc.setFontSize(22);
        doc.text("ADHS Analyse Report", pageWidth / 2, 20, { align: 'center' });

        // Date & ID
        doc.setFontSize(10);
        doc.setTextColor(100);
        doc.text(`Erstellt am: ${new Date().toLocaleDateString()}`, pageWidth - 15, 10, { align: 'right' });
        if (sessionId) {
            doc.text(`Session ID: ${sessionId.slice(0, 8)}...`, 15, 10, { align: 'left' });
        }

        doc.setTextColor(0);

        let yPos = 40;

        // --- 0. Student Details (Box) ---
        doc.setFillColor(248, 250, 252); // slate-50
        doc.setDrawColor(226, 232, 240); // slate-200
        doc.roundedRect(14, yPos - 5, pageWidth - 28, 25, 3, 3, 'FD'); // Fill and Draw

        doc.setFontSize(10);
        doc.setFont("helvetica", "bold");
        doc.text("Patientendetails", 18, yPos + 1);
        
        doc.setFont("helvetica", "normal");
        doc.text("Vorname: __________________", 18, yPos + 12);
        doc.text("Nachname: __________________", 78, yPos + 12);
        doc.text("Geburtsdatum: ____________", 140, yPos + 12);
        yPos += 35;

        // --- 1. Aggregated Metrics / Overview Cards ---
        if (data.metrics) {
            doc.setFontSize(14);
            doc.setFont("helvetica", "bold");
            doc.text("Zusammenfassung (Ø Gesamt)", 14, yPos);
            doc.setFont("helvetica", "normal");
            yPos += 8;

            const integratedIndex = data.metrics.integrated_index !== undefined
                ? data.metrics.integrated_index.toFixed(2)
                : "N/A";

            const avgSym = data.metrics.avg_symptom_score?.toFixed(2) || "0.00";
            const avgComp = data.metrics.avg_competence_score?.toFixed(2) || "0.00";

            const cardWidth = 55;
            const cardHeight = 22;
            let currentX = 14;

            // Box 1: Integrierter Index (neutral – Blau steht für Kompetenzen)
            doc.setFillColor(248, 250, 252); // slate-50
            doc.setDrawColor(226, 232, 240); // slate-200
            doc.roundedRect(currentX, yPos, cardWidth, cardHeight, 3, 3, 'FD');
            doc.setTextColor(30, 41, 59); // slate-800
            doc.setFontSize(9);
            doc.text("Integrierter Index", currentX + 5, yPos + 8);
            doc.setFontSize(16);
            doc.setFont("helvetica", "bold");
            doc.text(integratedIndex, currentX + 5, yPos + 17);
            
            currentX += cardWidth + 8;

            // Box 2: Ø Symptomscore (Orange)
            doc.setFillColor(255, 247, 237); // orange-50
            doc.setDrawColor(254, 215, 170); // orange-200
            doc.roundedRect(currentX, yPos, cardWidth, cardHeight, 3, 3, 'FD');
            doc.setTextColor(124, 45, 18); // orange-900
            doc.setFontSize(9);
            doc.setFont("helvetica", "normal");
            doc.text("Ø Symptomscore", currentX + 5, yPos + 8);
            doc.setFontSize(16);
            doc.setFont("helvetica", "bold");
            doc.text(avgSym, currentX + 5, yPos + 17);

            currentX += cardWidth + 8;

            // Box 3: Ø Kompetenzscore (Blue)
            doc.setFillColor(239, 246, 255); // blue-50
            doc.setDrawColor(191, 219, 254); // blue-200
            doc.roundedRect(currentX, yPos, cardWidth, cardHeight, 3, 3, 'FD');
            doc.setTextColor(30, 58, 138); // blue-900
            doc.setFontSize(9);
            doc.setFont("helvetica", "normal");
            doc.text("Ø Kompetenzscore", currentX + 5, yPos + 8);
            doc.setFontSize(16);
            doc.setFont("helvetica", "bold");
            doc.text(avgComp, currentX + 5, yPos + 17);

            doc.setTextColor(0);
            doc.setFont("helvetica", "normal");
            yPos += cardHeight + 15;

            // --- 1.5 Development Chart ---
            const chartData = data.files
                .filter(f => f.status === 'done' && f.year)
                .sort((a,b) => {
                    if (a.year !== b.year) return (a.year || 0) - (b.year || 0);
                    return a.isHalfYear ? -1 : 1;
                })
                .map(f => ({
                    label: `Kl.${f.year}${f.isHalfYear ? '(HJ)' : ''}`,
                    sym: f.result?.file_metrics.symptom_score || 0,
                    comp: f.result?.file_metrics.competence_score || 0
                }));

            if (chartData.length > 0) {
                doc.setFontSize(14);
                doc.setFont("helvetica", "bold");
                doc.text("Entwicklungsverlauf", 14, yPos);
                yPos += 6;

                const chartX = 20;
                const chartY = yPos;
                const chartW = pageWidth - 40;
                const chartH = 45;
                
                // Draw background / axes
                doc.setDrawColor(226, 232, 240); // slate-200
                doc.setFillColor(248, 250, 252); // slate-50
                doc.rect(chartX, chartY, chartW, chartH, 'FD');

                // Max Y score (e.g., 20)
                const maxY = Math.max(10, ...chartData.map(d => Math.max(d.sym, d.comp))) + 2;

                // Y-Axis labels (0, maxY/2, maxY)
                doc.setFontSize(8);
                doc.setTextColor(100);
                doc.text(maxY.toString(), chartX - 6, chartY + 4);
                doc.text("0", chartX - 6, chartY + chartH);

                // Grid lines
                doc.setDrawColor(200);
                doc.line(chartX, chartY + chartH / 2, chartX + chartW, chartY + chartH / 2); // middle
                doc.line(chartX, chartY, chartX + chartW, chartY); // top

                const stepX = chartW / Math.max(1, (chartData.length - 1));
                const pointsSym: number[][] = [];
                const pointsComp: number[][] = [];

                chartData.forEach((d, i) => {
                    const x = chartX + (chartData.length === 1 ? chartW / 2 : i * stepX);
                    const ySym = chartY + chartH - ((d.sym / maxY) * chartH);
                    const yComp = chartY + chartH - ((d.comp / maxY) * chartH);
                    
                    pointsSym.push([x, ySym]);
                    pointsComp.push([x, yComp]);

                    // X-Axis labels
                    doc.text(d.label, x - 5, chartY + chartH + 5);
                });

                // Draw lines
                doc.setLineWidth(0.8);
                // Comp Line (Blue)
                doc.setDrawColor(59, 130, 246); // blue-500
                for (let i = 0; i < pointsComp.length - 1; i++) {
                    doc.line(pointsComp[i][0], pointsComp[i][1], pointsComp[i+1][0], pointsComp[i+1][1]);
                }
                // Sym Line (Orange)
                doc.setDrawColor(249, 115, 22); // orange-500
                for (let i = 0; i < pointsSym.length - 1; i++) {
                    doc.line(pointsSym[i][0], pointsSym[i][1], pointsSym[i+1][0], pointsSym[i+1][1]);
                }

                // Draw Dots
                doc.setFillColor(255, 255, 255);
                pointsComp.forEach(p => {
                    doc.setDrawColor(59, 130, 246);
                    doc.circle(p[0], p[1], 1.5, 'FD');
                });
                pointsSym.forEach(p => {
                    doc.setDrawColor(249, 115, 22);
                    doc.circle(p[0], p[1], 1.5, 'FD');
                });

                // Legend
                doc.setFillColor(249, 115, 22);
                doc.circle(chartX + 10, chartY - 3, 1.5, 'F');
                doc.text("Symptom", chartX + 15, chartY - 2);

                doc.setFillColor(59, 130, 246);
                doc.circle(chartX + 45, chartY - 3, 1.5, 'F');
                doc.text("Kompetenz", chartX + 50, chartY - 2);

                doc.setTextColor(0);
                yPos += chartH + 15;
            }
        }

        // --- 2. File Details ---
        data.files
            .filter(f => f.status === 'done' && f.result)
            .sort((a, b) => (a.year || 0) - (b.year || 0)) // Sort by year
            .forEach((f) => {
                doc.addPage();
                yPos = 20;

                doc.setFontSize(16);
                doc.text(`Analyse-Details: Klasse ${f.year || '-'} ${f.isHalfYear ? '(Halbjahr)' : ''}`, 14, yPos);
                yPos += 6;

                doc.setFontSize(10);
                doc.setTextColor(100);
                doc.text(`(Dateiname: ${f.filename})`, 14, yPos);
                doc.setTextColor(0);
                yPos += 12;

                const fileMetrics = f.result?.file_metrics;
                const sym = fileMetrics?.symptom_score || 0;
                const comp = fileMetrics?.competence_score || 0;

                // Badges/Text Row (Replaces visual badges from UI)
                doc.setFontSize(11);
                doc.text(`Symptomscore: ${sym}   |   Kompetenzscore: ${comp}`, 14, yPos);
                yPos += 15;

                // Document segments table
                doc.setFontSize(14);
                doc.text("Erkannte Segmente", 14, yPos);
                yPos += 8;

                const annotations = f.result?.content.annotations.filter(ann => 
                    ann.category !== AnalysisCategory.IRRELEVANT
                ) || [];

                const tableBody = annotations.map(ann => {
                    let typeLabel = '-';
                    if (ann.category === AnalysisCategory.COMPETENCE) {
                        typeLabel = 'Kompetenz';
                    } else if (ann.category === AnalysisCategory.SYMPTOM) {
                        if (ann.severity === 2) {
                            typeLabel = 'Klinisch';
                        } else if (ann.severity === 1) {
                            typeLabel = 'Subklinisch';
                        } else {
                            typeLabel = 'Symptom';
                        }
                    }

                    const catLabel = getCategoryLabel(ann.category) + (ann.subcategory && ann.subcategory !== 'General' ? ` (${ann.subcategory})` : '');
                    const confLabel = `${(ann.confidence * 100).toFixed(0)}%`;
                    
                    return [
                        ann.text_segment,
                        catLabel,
                        confLabel,
                        typeLabel
                    ];
                });

                if (tableBody.length > 0) {
                    autoTable(doc, {
                        startY: yPos,
                        head: [['Erkanntes Segment', 'Kategorie', 'Konfidenz', 'Typ']],
                        body: tableBody,
                        theme: 'grid',
                        headStyles: { fillColor: [40, 40, 40] },
                        styles: { fontSize: 9, halign: 'left' },
                        columnStyles: {
                            0: { cellWidth: 90 }, // Segment 
                            1: { cellWidth: 40 }, // Kategorie
                            2: { cellWidth: 20 }, // Konfidenz
                            3: { fontStyle: 'bold', cellWidth: 30 } // Typ
                        },
                        didParseCell: function (data) {
                            if (data.section === 'body' && data.column.index === 3) {
                                if (data.cell.raw === 'Klinisch') {
                                    data.cell.styles.textColor = [220, 38, 38]; // red-600
                                } else if (data.cell.raw === 'Subklinisch') {
                                    data.cell.styles.textColor = [217, 119, 6]; // amber-600
                                } else if (data.cell.raw === 'Kompetenz') {
                                    data.cell.styles.textColor = [29, 78, 216]; // blue-700
                                }
                            }
                        }
                    });

                    const lastAutoTableFinalY = (doc as jsPDF & { lastAutoTable?: { finalY: number } }).lastAutoTable?.finalY;
                    yPos = (lastAutoTableFinalY ?? yPos) + 15;
                } else {
                    doc.setFontSize(10);
                    doc.setTextColor(100);
                    doc.text("Keine relevanten Segmente in dieser Datei erkannt.", 14, yPos);
                    doc.setTextColor(0);
                    yPos += 10;
                }
            });

        // --- Footer Disclaimer ---
        const pageCount = doc.getNumberOfPages();
        for (let i = 1; i <= pageCount; i++) {
            doc.setPage(i);
            doc.setFontSize(8);
            doc.setTextColor(150);
            doc.text(`Seite ${i} von ${pageCount} - Automatisch generierter Report (KI-gestützt). Keine klinische Diagnose.`, pageWidth / 2, doc.internal.pageSize.height - 10, { align: 'center' });
        }

        // Save
        const filename = `ADHS_Analyse_Report_${sessionId || 'manual'}.pdf`;
        doc.save(filename);
    }
}
