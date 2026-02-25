import { useEffect, useState } from "react";
import type { AlertEntry } from "../hooks/useStatusStream";

const statusMeta: Record<string, { dot: string; bg: string; text: string }> = {
  ALERTING: { dot: "bg-red-400",    bg: "bg-red-50/60 border-red-200/60",       text: "text-red-700"     },
  WARNING:  { dot: "bg-amber-400",  bg: "bg-amber-50/60 border-amber-200/60",   text: "text-amber-700"   },
  OK:       { dot: "bg-emerald-400", bg: "bg-emerald-50/60 border-emerald-200/60", text: "text-emerald-700" },
};

function fmtDate(iso: string): string {
  return new Date(iso + (iso.endsWith("Z") ? "" : "Z")).toLocaleString(undefined, {
    month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

export default function AlertHistory() {
  const [alerts, setAlerts]   = useState<AlertEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError]     = useState<string | null>(null);

  async function fetchAlerts() {
    try {
      const res = await fetch("/api/alerts");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setAlerts(await res.json());
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetchAlerts();
    const id = setInterval(fetchAlerts, 15_000);
    return () => clearInterval(id);
  }, []);

  return (
    <div>
      <div className="flex items-center justify-between mb-5">
        <div>
          <h2 className="text-sm font-semibold text-gray-700 tracking-tight">Alert History</h2>
          <p className="text-xs text-gray-400/80 mt-0.5">Auto-refreshes every 15 s</p>
        </div>
        <button
          onClick={fetchAlerts}
          className="text-xs font-medium text-violet-600 bg-white/60 hover:bg-white/80 border border-white/70 px-3 py-1.5 rounded-xl transition-all shadow-sm"
        >
          Refresh
        </button>
      </div>

      {loading && (
        <div className="flex items-center justify-center py-12">
          <div className="w-6 h-6 rounded-full border-2 border-violet-300 border-t-violet-600 animate-spin" />
        </div>
      )}

      {error && (
        <p className="text-sm text-red-500 text-center py-8 bg-red-50/50 rounded-xl">{error}</p>
      )}

      {!loading && !error && alerts.length === 0 && (
        <div className="flex flex-col items-center py-16 text-gray-400">
          <div className="w-12 h-12 rounded-2xl bg-white/50 flex items-center justify-center text-2xl mb-3 border border-white/60 shadow-sm">
            ✓
          </div>
          <p className="text-sm font-medium text-gray-500">All quiet — no alerts yet</p>
        </div>
      )}

      {!loading && !error && alerts.length > 0 && (
        <ul className="space-y-2 max-h-[480px] overflow-y-auto pr-1">
          {alerts.map(a => {
            const meta = statusMeta[a.status] ?? { dot: "bg-gray-400", bg: "bg-white/50 border-gray-200/60", text: "text-gray-700" };
            return (
              <li
                key={a.id}
                className={`glass-dark rounded-xl px-4 py-3 border ${meta.bg} transition-all`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <span className={`w-2 h-2 rounded-full mt-0.5 shrink-0 ${meta.dot}`} />
                    <span className={`text-sm font-semibold ${meta.text}`}>{a.group_name}</span>
                  </div>
                  <time className="text-[11px] text-gray-400 whitespace-nowrap shrink-0 font-mono">
                    {fmtDate(a.triggered_at)}
                  </time>
                </div>
                <p className="text-xs text-gray-500 mt-1.5 ml-4 leading-relaxed">{a.message}</p>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
