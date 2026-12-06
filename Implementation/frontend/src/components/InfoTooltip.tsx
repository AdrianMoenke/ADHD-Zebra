import { useEffect, useRef, useState } from 'react';
import { Info } from 'lucide-react';

/** Info symbol that explains a value on hover; opens below when there is no room above. */
export default function InfoTooltip({ text }: { text: string }) {
    const [visible, setVisible] = useState(false);
    const [above, setAbove] = useState(true);
    const iconRef = useRef<HTMLSpanElement>(null);

    useEffect(() => {
        if (visible && iconRef.current) {
            const rect = iconRef.current.getBoundingClientRect();
            setAbove(rect.top > 120);
        }
    }, [visible]);

    return (
        <span
            ref={iconRef}
            className="relative inline-flex items-center ml-1 cursor-help"
            onMouseEnter={() => setVisible(true)}
            onMouseLeave={() => setVisible(false)}
        >
            <Info size={13} className="text-slate-400 hover:text-slate-600 transition-colors" />
            {visible && (
                <span
                    className={`absolute left-1/2 -translate-x-1/2 z-50 w-64 p-2.5 rounded-lg shadow-lg bg-slate-800 text-white text-xs leading-relaxed font-normal normal-case tracking-normal pointer-events-none animate-fade-in-quick ${
                        above ? 'bottom-full mb-2' : 'top-full mt-2'
                    }`}
                >
                    {text}
                    <span className={`absolute left-1/2 -translate-x-1/2 w-2 h-2 bg-slate-800 rotate-45 ${
                        above ? 'top-full -mt-1' : 'bottom-full -mb-1'
                    }`} />
                </span>
            )}
        </span>
    );
}
