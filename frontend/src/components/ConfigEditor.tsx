import { useEffect, useState } from "react";

export default function ConfigEditor() {
    const [configStr, setConfigStr] = useState("Loading...");

    useEffect(() => {
        fetch("/api/config")
            .then((res) => res.json())
            .then((data) => setConfigStr(JSON.stringify(data, null, 2)))
            .catch(() => setConfigStr("Failed to load config."));
    }, []);

    return (
        <div className="bg-white rounded border border-gray-200 shadow-sm overflow-hidden h-96 flex flex-col">
            <div className="px-6 py-4 border-b border-gray-200 bg-gray-50">
                <h2 className="text-lg font-semibold text-gray-800">Active Configuration</h2>
            </div>
            <div className="flex-1 overflow-auto bg-gray-900 p-4">
                <pre className="text-green-400 text-xs font-mono">{configStr}</pre>
            </div>
        </div>
    );
}
