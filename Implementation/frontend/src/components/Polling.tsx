
interface PollingProps {
    progress: number;
}

export default function Polling({ progress }: PollingProps) {
    // Helper für Status-Text, falls nötig. 
    // Hier einfach hardcoded "Dokumente werden analysiert..." 

    return (
        <div className="bg-white rounded-xl shadow-lg p-10 text-center">
            <h2 className="text-2xl font-semibold mb-6">Dokumente werden analysiert...</h2>

            <div className="w-full bg-gray-200 rounded-full h-4 mb-4 overflow-hidden">
                <div
                    className="bg-blue-600 h-4 rounded-full transition-all duration-500"
                    style={{ width: `${progress}%` }}
                ></div>
            </div>
            <p className="text-slate-500 mb-8">{progress}% abgeschlossen</p>

            {/* Hier könnte man noch File-Progress anzeigen, wenn wir die Daten aus dem Hook durchreichen würden. 
                Fürs Erste reicht der Gesamtfortschritt wie im Backend MVP. */}

            <div className="flex justify-center">
                <i className="fa-solid fa-spinner fa-spin text-blue-500 text-3xl"></i>
            </div>
        </div>
    )
}