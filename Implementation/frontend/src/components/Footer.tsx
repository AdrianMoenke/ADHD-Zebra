import { ShieldCheck, Cpu, BookOpen } from 'lucide-react';

interface FooterProps {
    onShowDisclaimer: () => void;
    onShowAIUsage: () => void;
    onShowInstruction: () => void;
    showInstruction?: boolean;
    helpOpen?: boolean;
    className?: string;
}

export default function Footer({ onShowDisclaimer, onShowAIUsage, onShowInstruction, showInstruction = true, helpOpen = false, className = '' }: FooterProps) {
    return (
        <footer className={`py-8 ${className}`}>
            <div className="flex flex-wrap justify-center items-center gap-x-8 gap-y-4 text-sm text-slate-500">
                {showInstruction && (
                    <button
                        onClick={(e) => { e.preventDefault(); onShowInstruction(); }}
                        className="relative flex items-center hover:text-blue-600 transition-colors group"
                    >
                        <BookOpen className="w-4 h-4 mr-1.5 text-slate-400 group-hover:text-blue-500 transition-colors" />
                        <span>Nutzungsanleitung</span>
                        {helpOpen && <span className="ml-2 inline-block bg-blue-500 text-white text-[10px] px-2 py-0.5 rounded-full">Hilfe</span>}
                    </button>
                )}

                <button
                    onClick={(e) => { e.preventDefault(); onShowDisclaimer(); }}
                    className="flex items-center hover:text-blue-600 transition-colors group"
                >
                    <ShieldCheck className="w-4 h-4 mr-1.5 text-slate-400 group-hover:text-blue-500 transition-colors" />
                    <span>Disclaimer</span>
                </button>

                <button
                    onClick={(e) => { e.preventDefault(); onShowAIUsage(); }}
                    className="flex items-center hover:text-blue-600 transition-colors group"
                >
                    <Cpu className="w-4 h-4 mr-1.5 text-slate-400 group-hover:text-blue-500 transition-colors" />
                    <span>KI-Nutzungshinweis</span>
                </button>
            </div>
        </footer>
    )
}