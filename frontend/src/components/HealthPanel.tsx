import { useEffect, useState } from "react";
import type { GroupStatus } from "../hooks/useStatusStream";

interface HealthPanelProps {
    groups: GroupStatus[];
}

interface MailboxHealth {
    id: string;
    status: "ok" | "error" | "pending";
    last_success_at: string | null;
}

const mailboxStyle = {
    ok: { dot: "bg-green-500", label: "Connected" },
    error: { dot: "bg-red-500 animate-pulse", label: "Unreachable" },
    pending: { dot: "bg-gray-400", label: "Not checked yet" },
};

export default function HealthPanel({ groups }: HealthPanelProps) {
    const [mailboxes, setMailboxes] = useState<MailboxHealth[] | null>(null);
    const [backendDown, setBackendDown] = useState(false);

    useEffect(() => {
        const fetchHealth = async () => {
            try {
                const res = await fetch("/api/health");
                if (!res.ok) throw new Error(`HTTP ${res.status}`);
                setMailboxes((await res.json()).mailboxes);
                setBackendDown(false);
            } catch {
                setBackendDown(true);
            }
        };
        fetchHealth();
        const int = setInterval(fetchHealth, 5000);
        return () => clearInterval(int);
    }, []);

    const activeAlerts = groups.filter((g) => g.status === "ALERTING").length;
    const failing = mailboxes?.filter((m) => m.status === "error").length ?? 0;

    let dot = "bg-green-500";
    let summary = "All mailboxes reachable";
    if (backendDown) {
        dot = "bg-red-500 animate-pulse";
        summary = "Backend unreachable";
    } else if (failing > 0) {
        dot = "bg-red-500 animate-pulse";
        summary = `${failing} mailbox${failing > 1 ? "es" : ""} unreachable`;
    } else if (!mailboxes || mailboxes.some((m) => m.status === "pending")) {
        dot = "bg-gray-400";
        summary = "Waiting for first mailbox check";
    }

    return (
        <div className="bg-white/40 backdrop-blur-xl border border-white/50 shadow-lg rounded-2xl p-5 mx-4 sm:mx-0 mb-6 transition-all duration-300 hover:bg-white/50">
            <div className="flex items-center justify-between">
                <div className="flex items-center space-x-3">
                    <div className={`h-3 w-3 rounded-full ${dot}`}></div>
                    <span className="text-sm font-medium text-gray-700">{summary}</span>
                </div>
                <div className="text-sm">
                    <span className="text-gray-500">Active Alerts: </span>
                    <span className={`font-bold ${activeAlerts > 0 ? "text-red-600" : "text-gray-900"}`}>
                        {activeAlerts}
                    </span>
                </div>
            </div>
            {!backendDown && mailboxes && (
                <ul className="mt-4 space-y-2 text-sm">
                    {mailboxes.map((m) => (
                        <li key={m.id} className="flex items-center justify-between">
                            <span className="flex items-center space-x-2">
                                <span className={`h-2 w-2 rounded-full ${mailboxStyle[m.status].dot}`}></span>
                                <span className="font-medium text-gray-800">{m.id}</span>
                                <span className="text-gray-500">{mailboxStyle[m.status].label}</span>
                            </span>
                            <span className="text-gray-500">
                                Last successful check:{" "}
                                <span className="font-medium text-gray-900">
                                    {m.last_success_at ? new Date(m.last_success_at).toLocaleString() : "Never"}
                                </span>
                            </span>
                        </li>
                    ))}
                </ul>
            )}
        </div>
    );
}
