import { TooltipProps } from 'recharts';

const CustomTooltip = ({ active, payload, label }: TooltipProps<number, string>) => {
    if (active && payload && payload.length) {
        return (
            <div style={{
                background: '#fff',
                padding: '10px 14px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                boxShadow: '0 4px 12px rgba(0,0,0,0.08)',
                fontSize: '13px',
            }}>
                <p style={{ fontWeight: 600, color: '#334155', marginBottom: '6px' }}>{label}</p>
                {payload.map((entry, index) => (
                    <div key={index} style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '3px' }}>
                        <span style={{ width: 8, height: 8, borderRadius: '50%', background: entry.stroke || entry.color, display: 'inline-block' }} />
                        <span style={{ color: '#64748b' }}>{entry.name}:</span>
                        <span style={{ fontWeight: 600, fontFamily: 'monospace' }}>{entry.value !== null && entry.value !== undefined ? entry.value : '–'}</span>
                    </div>
                ))}
            </div>
        );
    }
    return null;
};

export default CustomTooltip;
