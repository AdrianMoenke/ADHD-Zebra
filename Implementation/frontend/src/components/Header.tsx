
import brainIcon from '../assets/brain-icon-final.png';

interface HeaderProps {
    onReset?: () => void;
    className?: string;
    children?: React.ReactNode;
    landingMode?: boolean;
}

export default function Header({ onReset, className = '', children, landingMode = false }: HeaderProps) {
    return (
        <header
            className={`pt-8 mb-2 ${onReset ? 'cursor-pointer hover:opacity-80 transition-opacity' : ''} ${className}`}
            onClick={onReset}
        >
            <div className="w-full max-w-2xl mx-auto text-left">
                <div className={`flex items-start ${landingMode ? 'justify-center' : ''}`}>
                    <img
                        src={brainIcon}
                        alt="Brain Icon"
                        className={`h-16 w-auto mr-4 flex-shrink-0 -mt-2 ${landingMode ? 'animate-spin-in' : 'animate-fade-in-slow'}`}
                    />
                    <div className="relative">
                        {/* Text Container */}
                        <div className={landingMode ? "opacity-0-start animate-wipe-right delay-700" : "animate-fade-in"}>
                            <h1 className="text-4xl font-bold text-slate-900 mb-1">
                                ADHS Analyse-Assistent
                            </h1>
                            <p className="text-slate-500 text-sm">
                                Laden Sie Zeugnisse (PDF/TXT) hoch, um eine Vor-Analyse zu starten.
                            </p>
                        </div>

                        {/* Buttons/Children Container */}
                        {children && (
                            <div
                                className={`${landingMode ? 'mt-12 gap-8 animate-pop-in' : 'mt-6 gap-4'} flex flex-wrap`}
                                onClick={(e) => e.stopPropagation()}
                            >
                                {children}
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </header>
    )
}