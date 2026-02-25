import type { GroupStatus } from "../hooks/useStatusStream";

const badgeColor = {
    OK: "bg-green-100 text-green-800",
    WARNING: "bg-yellow-100 text-yellow-800",
    ALERTING: "bg-red-100 text-red-800",
};

interface StatusTableProps {
    groups: GroupStatus[];
}

export default function StatusTable({ groups }: StatusTableProps) {
    return (
        <div className="bg-white/40 backdrop-blur-xl border border-white/50 shadow-lg rounded-2xl overflow-hidden mb-8 transition-all duration-300 hover:shadow-xl">
            <div className="px-6 py-4 border-b border-white/30 bg-white/20">
                <h2 className="text-lg font-semibold text-gray-800">Mailbox Status Overview</h2>
            </div>
            <div className="overflow-x-auto">
                <table className="w-full text-left text-sm whitespace-nowrap">
                    <thead className="bg-white/30 backdrop-blur-md uppercase text-gray-600 border-b border-white/40">
                        <tr>
                            <th className="px-6 py-3 font-medium">Keyword Group</th>
                            <th className="px-6 py-3 font-medium">Status</th>
                            <th className="px-6 py-3 font-medium">Last Email</th>
                            <th className="px-6 py-3 font-medium text-center">Expected Every</th>
                            <th className="px-6 py-3 font-medium text-center">Elapsed</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-white/20">
                        {groups.length === 0 ? (
                            <tr>
                                <td colSpan={5} className="px-6 py-12 text-center text-gray-600 italic">
                                    Fetching statuses from backend...
                                </td>
                            </tr>
                        ) : (
                            groups.map((g) => (
                                <tr key={g.group_name} className="hover:bg-white/40 transition-colors">
                                    <td className="px-6 py-4 font-semibold text-gray-800">
                                        {g.group_name}
                                    </td>
                                    <td className="px-6 py-4">
                                        <span
                                            className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium uppercase tracking-wide ${badgeColor[g.status]
                                                }`}
                                        >
                                            {g.status}
                                        </span>
                                    </td>
                                    <td className="px-6 py-4 text-gray-600">
                                        {g.last_seen_at
                                            ? new Date(g.last_seen_at).toLocaleString()
                                            : "Never"}
                                    </td>
                                    <td className="px-6 py-4 text-center text-gray-600">
                                        {g.interval_minutes} min
                                    </td>
                                    <td className="px-6 py-4 text-center text-gray-600">
                                        <span
                                            className={`${g.elapsed_minutes >= g.interval_minutes ? "text-red-600 font-semibold" : ""
                                                }`}
                                        >
                                            {g.elapsed_minutes} min
                                        </span>
                                    </td>
                                </tr>
                            ))
                        )}
                    </tbody>
                </table>
            </div>
        </div>
    );
}
