import { useState } from "react";
import { useStatusStream } from "./hooks/useStatusStream";
import HealthPanel from "./components/HealthPanel";
import StatusTable from "./components/StatusTable";
import AlertHistory from "./components/AlertHistory";
import ConfigEditor from "./components/ConfigEditor";

type Tab = "status" | "alerts" | "config";

const TAB_CONFIG: { id: Tab; label: string; icon: string }[] = [
  { id: "status",  label: "Status",  icon: "▤" },
  { id: "alerts",  label: "Alerts",  icon: "◎" },
  { id: "config",  label: "Config",  icon: "⊛" },
];

export default function App() {
  const { groups, connected, error } = useStatusStream();
  const [tab, setTab] = useState<Tab>("status");

  return (
    <div className="min-h-screen flex flex-col">
      {/* ── Top health bar ── */}
      <HealthPanel groups={groups} connected={connected} error={error} />

      {/* ── Floating glass tab pill ── */}
      <div className="flex justify-center pt-4 pb-2 px-4">
        <nav
          className="glass-pill rounded-2xl p-1 flex gap-1"
          aria-label="Navigation"
        >
          {TAB_CONFIG.map(({ id, label, icon }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`
                relative px-5 py-2 text-sm font-medium rounded-xl transition-all duration-200 select-none
                ${
                  tab === id
                    ? "bg-white/80 text-violet-700 shadow-sm"
                    : "text-gray-500 hover:text-gray-700 hover:bg-white/30"
                }
              `}
            >
              <span className="mr-1.5 opacity-70">{icon}</span>
              {label}
            </button>
          ))}
        </nav>
      </div>

      {/* ── Main content ── */}
      <main className="flex-1 px-4 pb-8 max-w-7xl w-full mx-auto">
        {tab === "status" && (
          <div className="glass rounded-2xl overflow-hidden">
            <div className="px-6 py-4 border-b border-white/50">
              <h2 className="text-sm font-semibold text-gray-700 tracking-tight">Keyword Group Status</h2>
              <p className="text-xs text-gray-400/80 mt-0.5">Live · updates every 5 s via SSE</p>
            </div>
            <StatusTable groups={groups} />
          </div>
        )}

        {tab === "alerts" && (
          <div className="glass rounded-2xl p-6">
            <AlertHistory />
          </div>
        )}

        {tab === "config" && (
          <div className="glass rounded-2xl p-6">
            <ConfigEditor />
          </div>
        )}
      </main>

      <footer className="text-center text-[11px] text-gray-400/70 py-4">
        Mailbox Watch · {connected ? "stream live" : "stream disconnected"}
      </footer>
    </div>
  );
}
