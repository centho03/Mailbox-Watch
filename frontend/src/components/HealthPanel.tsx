import type { GroupStatus } from "../hooks/useStatusStream";

interface HealthPanelProps {
    groups: GroupStatus[];
}

export default function HealthPanel({ groups }: HealthPanelProps) {
    const activeAlerts = groups.filter((g) => g.status === "ALERTING").length;
    const lastCheck = groups[0]?.last_checked_at ? new Date(groups[0].last_checked_at) : null;

    return (
        <div className="bg-white rounded border border-gray-200 shadow-sm p-4 flex items-center justify-between mb-6">
            <div className="flex items-center space-x-2">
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
