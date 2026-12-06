import { AnalysisMetrics, SingleFileResult, ValenceType } from '../types';
import { getCategoryLabel } from '../utils/categoryLabel';

interface DashboardProps {
    metrics: AnalysisMetrics | null;
    files: SingleFileResult[];
}

export default function Dashboard({ metrics, files }: DashboardProps) {
    // 1. Farbwahl für Score
    const hasData = !!metrics;
    const indexValue = hasData ? metrics?.integrated_index : "EMPTY";
    const subtypeValue = hasData ? metrics?.dominant_subtype : "EMPTY";
    const indexColor = hasData && (metrics!.integrated_index < -0.5) ? '#d32f2f' : (hasData ? '#388e3c' : '#ccc');

    // 2. Symptome sammeln (für Vor-Analyse)
    const allSymptoms = files.flatMap(f => f.content.annotations)
        .filter(a => a.type === ValenceType.SYMPTOM);

    // Gruppieren nach Kategorie
    const symptomsByCategory: Record<string, typeof allSymptoms> = {};
    allSymptoms.forEach(sym => {
        const cat = sym.category || 'Sonstiges';
        if (!symptomsByCategory[cat]) symptomsByCategory[cat] = [];
        symptomsByCategory[cat].push(sym);
    });

    return (
        <div style={{ maxWidth: '1000px', margin: '0 auto' }}>
            <header style={{ marginBottom: '2rem', borderBottom: '1px solid #eee', paddingBottom: '1rem', textAlign: 'left' }}>
                <h1 style={{ margin: 0 }}>Anamnese Report</h1>
                <p style={{ color: '#666', margin: '0.5rem 0 0' }}>Generiert am {new Date().toLocaleDateString('de-DE')}</p>
            </header>

            {/* --- TOP: KEY METRICS --- */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem', marginBottom: '2rem' }}>

                {/* CARD 1: INTEGRATED INDEX */}
                <div style={{
                    background: 'white', padding: '1.5rem', borderRadius: '8px',
                    boxShadow: '0 2px 4px rgba(0,0,0,0.05)', textAlign: 'left'
                }}>
                    <h4 style={{ margin: '0 0 0.5rem', color: '#666', fontSize: '0.9rem', textTransform: 'uppercase' }}>Integrated Index</h4>
                    <div style={{ fontSize: '2.5rem', fontWeight: 'bold', color: indexColor }}>
                        {indexValue}
                    </div>
                </div>

                {/* CARD 2: DOMINANT SUBTYPE */}
                <div style={{
                    background: 'white', padding: '1.5rem', borderRadius: '8px',
                    boxShadow: '0 2px 4px rgba(0,0,0,0.05)', textAlign: 'left'
                }}>
                    <h4 style={{ margin: '0 0 0.5rem', color: '#666', fontSize: '0.9rem', textTransform: 'uppercase' }}>Dominanter Subtyp</h4>
                    <div style={{ fontSize: '1.5rem', fontWeight: '500', color: hasData ? 'inherit' : '#ccc' }}>
                        {subtypeValue}
                    </div>
                </div>
            </div>

            {/* --- DETAILS: VOR-ANALYSE (Symptom Liste) --- */}
            <div style={{ textAlign: 'left' }}>
                <h3 style={{ marginBottom: '1rem' }}>Vor-Analyse (Symptome & Indizien)</h3>

                {allSymptoms.length === 0 && (
                    <p style={{ color: '#777' }}>Keine Auffälligkeiten gefunden oder noch keine Daten vorhanden.</p>
                )}

                {Object.entries(symptomsByCategory).map(([category, items]) => (
                    <div key={category} style={{ marginBottom: '1.5rem' }}>
                        <h4 style={{ marginBottom: '0.5rem', borderBottom: '2px solid #eee', display: 'inline-block' }}>{getCategoryLabel(category)}</h4>
                        <ul style={{ marginTop: '0.5rem', paddingLeft: '1.2rem' }}>
                            {items.map((item, idx) => (
                                <li key={idx} style={{ marginBottom: '0.3rem', color: '#444' }}>
                                    <strong>{item.subcategory}:</strong> "{item.text_segment}"
                                    <span style={{ fontSize: '0.8rem', color: '#888', marginLeft: '0.5rem' }}>(Klasse ?)</span>
                                </li>
                            ))}
                        </ul>
                    </div>
                ))}
            </div>
        </div>

    )
}