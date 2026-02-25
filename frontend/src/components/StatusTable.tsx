import type { GroupStatus } from "../hooks/useStatusStream";

interface Props {
  groups: GroupStatus[];
}

const statusMeta: Record<GroupStatus["status"], { label: string; dot: string; text: string }> = {
  OK:       { label: "OK",      dot: "bg-emerald-400",               text: "text-emerald-700" },
  WARNING:  { label: "Warning", dot: "bg-amber-400",                 text: "text-amber-700"   },
  ALERTING: { label: "Alert",   dot: "bg-red-500 animate-pulse",     text: "text-red-700"     },
};

function fmtDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso + (iso.endsWith("Z") ? "" : "Z")).toLocaleString(undefined, {
    month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

function fmtElapsed(minutes: number | null): string {
  if (minutes === null) return "—";
  if (minutes < 1) return "< 1 m";
  if (minutes < 60) return `${Math.round(minutes)} m`;
  return `${(minutes / 60).toFixed(1)} h`;
}

export default function StatusTable({ groups }: Props) {
  if (groups.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-gray-400">
        <div className="w-16 h-16 rounded-2xl bg-white/50 flex items-center justify-center mb-4 text-3xl shadow-sm border border-white/60">
          ✉
        </div>
        <p className="text-base font-medium text-gray-500">No groups configured yet</p>
        <p className="text-sm mt-1 text-gray-400">
          Add groups in <code className="text-violet-600 bg-violet-50 px-1 rounded">config.yaml</code> and restart
        </p>
      </div>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead>
          <tr className="border-b border-white/40">
            {["Group", "Status", "Last Email", "Every", "Elapsed", "Alerts", "Last Checked"].map(h => (
              <th
                key={h}
                className="px-5 py-3 text-left text-[11px] font-semibold text-gray-400 uppercase tracking-widest whitespace-nowrap"
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {groups.map((g, i) => {
            const meta = statusMeta[g.status];
            return (
              <tr
                key={g.group_name}
                className={`border-b border-white/30 last:border-0 transition-colors hover:bg-white/30 ${
                  i % 2 !== 0 ? "bg-white/10" : ""
                }`}
              >
                <td className="px-5 py-3.5 font-medium text-gray-800 whitespace-nowrap">
                  {g.group_name}
                </td>

                <td className="px-5 py-3.5">
                  <span className={`inline-flex items-center gap-1.5 text-xs font-semibold ${meta.text}`}>
                    <span className={`w-2 h-2 rounded-full ${meta.dot}`} />
                    {meta.label}
                  </span>
                </td>

                <td className="px-5 py-3.5 text-gray-500 whitespace-nowrap font-mono text-xs">
                  {fmtDate(g.last_seen_at)}
                </td>

                <td className="px-5 py-3.5 text-gray-500 whitespace-nowrap">
                  {g.interval_minutes} m
                </td>

                <td className="px-5 py-3.5 whitespace-nowrap font-mono text-xs">
                  <span className={meta.text}>{fmtElapsed(g.elapsed_minutes)}</span>
                </td>

                <td className="px-5 py-3.5 text-center">
                  <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-white/50 text-xs font-semibold text-gray-600 border border-white/70">
                    {g.alert_count ?? 0}
                  </span>
                </td>

                <td className="px-5 py-3.5 text-gray-400 whitespace-nowrap font-mono text-xs">
                  {fmtDate(g.last_checked_at)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
