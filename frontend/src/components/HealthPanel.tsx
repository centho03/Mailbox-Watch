import type { GroupStatus } from "../hooks/useStatusStream";

interface Props {
  groups: GroupStatus[];
  connected: boolean;
  error: string | null;
}

function timeAgo(iso: string | null): string {
  if (!iso) return "never";
  const diff = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (diff < 60)  return `${diff}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  return `${Math.floor(diff / 3600)}h ago`;
}

export default function HealthPanel({ groups, connected, error }: Props) {
  const alerting  = groups.filter(g => g.status === "ALERTING").length;
  const warning   = groups.filter(g => g.status === "WARNING").length;
  const healthy   = groups.filter(g => g.status === "OK").length;
  const lastCheck = groups.reduce<string | null>((best, g) => {
    if (!g.last_checked_at) return best;
    if (!best) return g.last_checked_at;
    return g.last_checked_at > best ? g.last_checked_at : best;
  }, null);

  const overallOK = alerting === 0 && warning === 0 && groups.length > 0;

  return (
    <header className="glass-pill mx-4 mt-4 rounded-2xl px-5 py-3 flex items-center justify-between flex-wrap gap-4">
      {/* ── Wordmark ── */}
      <div className="flex items-center gap-3">
        <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-violet-400 to-indigo-500 flex items-center justify-center shadow-sm">
          <span className="text-white text-sm">✉</span>
        </div>
        <div>
          <span className="text-sm font-semibold text-gray-800 tracking-tight">Mailbox Watch</span>
          <div className="flex items-center gap-1.5 mt-0.5">
            <span
              className={`inline-block w-1.5 h-1.5 rounded-full ${
                connected ? "bg-emerald-400" : "bg-red-400"
              }`}
            />
            <span className="text-[10px] text-gray-400">
              {connected ? "live" : "disconnected"}
            </span>
          </div>
        </div>
      </div>

      {/* ── Metric pills ── */}
      <div className="flex items-center gap-2 flex-wrap">
        {groups.length > 0 && (
          <MetricPill value={groups.length} label="groups" color="bg-white/60 text-gray-600 border-white/80" />
        )}
        {healthy > 0 && (
          <MetricPill value={healthy} label="healthy" color="bg-emerald-100/70 text-emerald-700 border-emerald-200/60" dot="bg-emerald-400" />
        )}
        {warning > 0 && (
          <MetricPill value={warning} label="warning" color="bg-amber-100/70 text-amber-700 border-amber-200/60" dot="bg-amber-400" />
        )}
        {alerting > 0 && (
          <MetricPill value={alerting} label={alerting === 1 ? "alert" : "alerts"} color="bg-red-100/70 text-red-700 border-red-200/60" dot="bg-red-400 animate-pulse" />
        )}
        {overallOK && (
          <span className="text-xs font-medium text-emerald-600 bg-emerald-50/70 border border-emerald-200/60 px-2.5 py-1 rounded-full">
            All systems OK
          </span>
        )}

        <span className="hidden sm:block w-px h-4 bg-gray-300/60" />

        <span className="text-xs text-gray-400">checked {timeAgo(lastCheck)}</span>

        {error && (
          <span className="text-xs text-red-500 bg-red-50/60 px-2 py-0.5 rounded-full border border-red-200/50">
            {error}
          </span>
        )}
      </div>
    </header>
  );
}

function MetricPill({
  value, label, color, dot,
}: {
  value: number;
  label: string;
  color: string;
  dot?: string;
}) {
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full border backdrop-blur-sm ${color}`}>
      {dot && <span className={`w-1.5 h-1.5 rounded-full ${dot}`} />}
      <span className="font-semibold">{value}</span> {label}
    </span>
  );
}
