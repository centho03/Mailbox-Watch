import type { GroupStatus } from "../hooks/useStatusStream";

interface HealthPanelProps {
    groups: GroupStatus[];
}

export default function HealthPanel({ groups }: HealthPanelProps) {
    const activeAlerts = groups.filter((g) => g.status === "ALERTING").length;
    const lastCheck = groups[0]?.last_checked_at ? new Date(groups[0].last_checked_at) : null;

    return (
        <div className="bg-white/40 backdrop-blur-xl border border-white/50 shadow-lg rounded-2xl p-5 flex items-center justify-between mx-4 sm:mx-0 mb-6 transition-all duration-300 hover:bg-white/50">
            <div className="flex items-center space-x-3">
                <div
                    className={`h-3 w-3 rounded-full ${activeAlerts > 0 ? "bg-red-500 animate-pulse" : "bg-green-500"
                        }`}
                ></div>
                <span className="text-sm font-medium text-gray-700">
                    Backend System Health
                </span>
            </div>
            <div className="flex space-x-6 text-sm">
                <div>
                    <span className="text-gray-500">Last Checked: </span>
                    <span className="font-medium text-gray-900">
                        {lastCheck ? lastCheck.toLocaleTimeString() : "Pending..."}
                    </span>
                </div>
                <div>
                    <span className="text-gray-500">Active Alerts: </span>
                    <span
                        className={`font-bold ${activeAlerts > 0 ? "text-red-600" : "text-gray-900"
                            }`}
                    >
                        {activeAlerts}
                    </span>
                </div>
            </div>
        </div>
    );
}
