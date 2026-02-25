import { useEffect, useState } from "react";

interface AlertLog {
    id: number;
    group_name: string;
    status: string;
    message: string;
    triggered_at: string;
}

export default function AlertHistory() {
    const [logs, setLogs] = useState<AlertLog[]>([]);

    useEffect(() => {
        // Polling history since it's not on SSE stream
        const fetchHistory = async () => {
            try {
                const res = await fetch("/api/alerts");
                const data = await res.json();
                setLogs(data);
            } catch (e) {
                console.error("Failed to fetch alert history");
            }
        };
        fetchHistory();
        const int = setInterval(fetchHistory, 10000);
        return () => clearInterval(int);
    }, []);

    return (
        <div className="bg-white/40 backdrop-blur-xl border border-white/50 shadow-lg rounded-2xl overflow-hidden flex flex-col h-96 transition-all duration-300 hover:shadow-xl">
            <div className="px-6 py-4 border-b border-white/30 bg-white/20 flex justify-between items-center z-10">
                <h2 className="text-lg font-semibold text-gray-800">Alert History</h2>
                <span className="text-xs text-blue-900 bg-white/40 px-2 py-1 backdrop-blur-md rounded-full border border-white/50 shadow-sm">
                    Last 50 events
                </span>
            </div>
            <div className="flex-1 overflow-y-auto p-4 relative inset-0">
                <ul className="space-y-3">
                    {logs.length === 0 ? (
                        <div className="flex justify-center items-center h-full break-normal text-gray-500 italic mt-8">
                            No alerts have been recorded.
                        </div>
                    ) : (
                        logs.map((log) => (
                            <li
                                key={log.id}
                                className="bg-white/60 backdrop-blur-md border border-white/50 border-l-4 border-l-red-400 rounded-xl p-4 shadow-sm text-sm hover:translate-x-1 transition-transform"
                            >
                                <div className="flex justify-between text-gray-600 mb-1 text-xs">
                                    <span className="font-semibold text-gray-800">
                                        {log.group_name}
                                    </span>
                                    <span className="opacity-80">{new Date(log.triggered_at).toLocaleString()}</span>
                                </div>
                                <div className="text-gray-900 font-medium">{log.message}</div>
                            </li>
                        ))
                    )}
                </ul>
            </div>
        </div>
    );
}
