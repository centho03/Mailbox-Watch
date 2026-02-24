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
        <div className="bg-white rounded border border-gray-200 shadow-sm overflow-hidden flex flex-col h-96">
            <div className="px-6 py-4 border-b border-gray-200 bg-gray-50 flex justify-between items-center z-10">
                <h2 className="text-lg font-semibold text-gray-800">Alert History</h2>
                <span className="text-xs text-gray-500 bg-white px-2 py-1 border border-gray-200 rounded">
                    Last 50 events
                </span>
            </div>
            <div className="flex-1 overflow-y-auto p-4 bg-slate-50 relative inset-0">
                <ul className="space-y-3">
                    {logs.length === 0 ? (
                        <div className="flex justify-center items-center h-full break-normal text-gray-500 italic mt-8">
                            No alerts have been recorded.
                        </div>
                    ) : (
                        logs.map((log) => (
                            <li
                                key={log.id}
                                className="bg-white border-l-4 border-red-500 rounded p-3 shadow-sm text-sm"
                            >
                                <div className="flex justify-between text-gray-500 mb-1 text-xs">
                                    <span className="font-semibold text-gray-700">
                                        {log.group_name}
                                    </span>
                                    <span>{new Date(log.triggered_at).toLocaleString()}</span>
                                </div>
                                <div className="text-gray-800">{log.message}</div>
                            </li>
                        ))
                    )}
                </ul>
            </div>
        </div>
    );
}
