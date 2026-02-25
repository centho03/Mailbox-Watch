import { useEffect, useState, useRef } from "react";

// ── Types ─────────────────────────────────────────────────────────
interface Mailbox {
  id: string;
  host: string;
  port: number;
  tls: boolean;
  username: string;
  password_env: string;
}

interface KeywordGroup {
  name: string;
  mailbox_id: string;
  sender_filter: string;
  keywords: string[];
  matching_mode: "keyword" | "hybrid";
  interval_minutes: number;
  alert_cooldown_minutes: number;
}

interface Alerting {
  smtp_host: string;
  smtp_port: number;
  from_addr: string;
  to_addrs: string[];
}

interface Config {
  mailboxes: Mailbox[];
  keyword_groups: KeywordGroup[];
  alerting: Alerting;
}

type SaveState = "idle" | "saving" | "ok" | "error";

// ── YAML serialiser ───────────────────────────────────────────────
function toYaml(cfg: Config): string {
  const lines: string[] = [];
  lines.push("mailboxes:");
  for (const mb of cfg.mailboxes) {
    lines.push(`  - id: ${mb.id}`);
    lines.push(`    host: ${mb.host}`);
    lines.push(`    port: ${mb.port}`);
    lines.push(`    tls: ${mb.tls}`);
    lines.push(`    username: ${mb.username}`);
    lines.push(`    password_env: ${mb.password_env}`);
  }
  lines.push("");
  lines.push("keyword_groups:");
  for (const kg of cfg.keyword_groups) {
    lines.push(`  - name: "${kg.name}"`);
    lines.push(`    mailbox_id: ${kg.mailbox_id}`);
    lines.push(`    sender_filter: "${kg.sender_filter}"`);
    lines.push(`    keywords:`);
    for (const kw of kg.keywords) lines.push(`      - "${kw}"`);
    lines.push(`    matching_mode: ${kg.matching_mode}`);
    lines.push(`    interval_minutes: ${kg.interval_minutes}`);
    lines.push(`    alert_cooldown_minutes: ${kg.alert_cooldown_minutes}`);
  }
  lines.push("");
  lines.push("alerting:");
  lines.push(`  smtp_host: ${cfg.alerting.smtp_host}`);
  lines.push(`  smtp_port: ${cfg.alerting.smtp_port}`);
  lines.push(`  from_addr: ${cfg.alerting.from_addr}`);
  lines.push(`  to_addrs:`);
  for (const addr of cfg.alerting.to_addrs) lines.push(`    - ${addr}`);
  return lines.join("\n");
}

function blankMailbox(): Mailbox {
  return { id: "", host: "", port: 993, tls: true, username: "", password_env: "IMAP_PASSWORD" };
}

function blankGroup(mailboxes: Mailbox[]): KeywordGroup {
  return {
    name: "",
    mailbox_id: mailboxes[0]?.id ?? "",
    sender_filter: "",
    keywords: [],
    matching_mode: "keyword",
    interval_minutes: 60,
    alert_cooldown_minutes: 30,
  };
}

// ── Shared field components ───────────────────────────────────────
function FieldLabel({ children, hint }: { children: React.ReactNode; hint?: string }) {
  return (
    <div className="mb-1">
      <span className="text-xs font-medium text-gray-600">{children}</span>
      {hint && <span className="text-[11px] text-gray-400 ml-1.5">{hint}</span>}
    </div>
  );
}

function Input({
  value, onChange, placeholder, type = "text", disabled,
}: {
  value: string | number;
  onChange: (v: string) => void;
  placeholder?: string;
  type?: string;
  disabled?: boolean;
}) {
  return (
    <input
      type={type}
      value={value}
      onChange={e => onChange(e.target.value)}
      placeholder={placeholder}
      disabled={disabled}
      className="w-full text-sm px-3 py-2 rounded-xl bg-white/50 border border-white/60 focus:outline-none focus:ring-2 focus:ring-violet-300/60 placeholder:text-gray-300 text-gray-700 disabled:opacity-50 disabled:cursor-not-allowed transition"
    />
  );
}

function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      onClick={() => onChange(!checked)}
      className="flex items-center gap-2.5 group"
    >
      <div className={`relative w-9 h-5 rounded-full transition-colors ${checked ? "bg-violet-500" : "bg-gray-300"}`}>
        <div className={`absolute top-0.5 left-0.5 w-4 h-4 bg-white rounded-full shadow-sm transition-transform ${checked ? "translate-x-4" : ""}`} />
      </div>
      <span className="text-sm text-gray-600 group-hover:text-gray-800 transition-colors">{label}</span>
    </button>
  );
}

// Chip / tag input for keywords and email lists
function ChipInput({
  values,
  onChange,
  placeholder,
}: {
  values: string[];
  onChange: (vals: string[]) => void;
  placeholder?: string;
}) {
  const [draft, setDraft] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  function commit() {
    const trimmed = draft.trim();
    if (trimmed && !values.includes(trimmed)) {
      onChange([...values, trimmed]);
    }
    setDraft("");
  }

  function handleKey(e: React.KeyboardEvent) {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      commit();
    } else if (e.key === "Backspace" && draft === "" && values.length > 0) {
      onChange(values.slice(0, -1));
    }
  }

  return (
    <div
      className="flex flex-wrap gap-1.5 px-3 py-2 rounded-xl bg-white/50 border border-white/60 min-h-[42px] cursor-text focus-within:ring-2 focus-within:ring-violet-300/60 transition"
      onClick={() => inputRef.current?.focus()}
    >
      {values.map(v => (
        <span key={v} className="inline-flex items-center gap-1 bg-violet-100/80 text-violet-700 text-xs font-medium px-2 py-0.5 rounded-lg">
          {v}
          <button
            type="button"
            onClick={e => { e.stopPropagation(); onChange(values.filter(x => x !== v)); }}
            className="text-violet-400 hover:text-violet-700 leading-none"
          >
            ×
          </button>
        </span>
      ))}
      <input
        ref={inputRef}
        value={draft}
        onChange={e => setDraft(e.target.value)}
        onKeyDown={handleKey}
        onBlur={commit}
        placeholder={values.length === 0 ? placeholder : ""}
        className="flex-1 min-w-[120px] text-sm bg-transparent outline-none placeholder:text-gray-300 text-gray-700"
      />
    </div>
  );
}

function SectionHeader({ icon, title, subtitle }: { icon: string; title: string; subtitle: string }) {
  return (
    <div className="flex items-center gap-3 mb-4">
      <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-violet-400/80 to-indigo-500/80 flex items-center justify-center text-white text-sm shadow-sm">
        {icon}
      </div>
      <div>
        <h3 className="text-sm font-semibold text-gray-700">{title}</h3>
        <p className="text-[11px] text-gray-400">{subtitle}</p>
      </div>
    </div>
  );
}

function GlassCard({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={`bg-white/35 border border-white/60 rounded-2xl p-5 ${className}`}>
      {children}
    </div>
  );
}

// ── Main component ────────────────────────────────────────────────
export default function ConfigEditor() {
  const [config, setConfig]       = useState<Config | null>(null);
  const [loading, setLoading]     = useState(true);
  const [fetchErr, setFetchErr]   = useState<string | null>(null);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [saveMsg, setSaveMsg]     = useState("");
  const [dirty, setDirty]         = useState(false);

  function update(fn: (c: Config) => Config) {
    setConfig(prev => prev ? fn(prev) : prev);
    setDirty(true);
  }

  async function loadConfig() {
    setLoading(true);
    setFetchErr(null);
    try {
      const res = await fetch("/api/config");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const cfg = await res.json();
      setConfig({
        mailboxes:      cfg.mailboxes      ?? [],
        keyword_groups: cfg.keyword_groups ?? [],
        alerting:       cfg.alerting       ?? { smtp_host: "", smtp_port: 587, from_addr: "", to_addrs: [] },
      });
      setDirty(false);
    } catch (e) {
      setFetchErr(String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { loadConfig(); }, []);

  async function handleSave() {
    if (!config) return;
    setSaveState("saving");
    setSaveMsg("");
    try {
      const res = await fetch("/api/config", {
        method:  "PUT",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify({ yaml_content: toYaml(config) }),
      });
      const data = await res.json();
      if (!res.ok) {
        setSaveState("error");
        setSaveMsg(data.detail ?? "Save failed");
      } else {
        setSaveState("ok");
        setSaveMsg("Configuration saved and applied ✓");
        setDirty(false);
        setTimeout(() => setSaveState("idle"), 5000);
      }
    } catch (e) {
      setSaveState("error");
      setSaveMsg(String(e));
    }
  }

  // ── Render ──
  if (loading) return (
    <div className="flex items-center justify-center py-16">
      <div className="w-6 h-6 rounded-full border-2 border-violet-300 border-t-violet-600 animate-spin" />
    </div>
  );

  if (fetchErr) return (
    <p className="text-sm text-red-500 py-4 bg-red-50/50 rounded-xl px-4">{fetchErr}</p>
  );

  if (!config) return null;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-gray-700 tracking-tight">Configuration</h2>
          <p className="text-xs text-gray-400/80 mt-0.5">Changes apply immediately after saving</p>
        </div>
        <div className="flex items-center gap-2">
          {dirty && (
            <span className="text-[11px] text-amber-600 bg-amber-50/70 border border-amber-200/60 px-2.5 py-1 rounded-full">
              Unsaved changes
            </span>
          )}
          <button
            onClick={() => { loadConfig(); }}
            className="text-xs font-medium text-gray-500 bg-white/50 hover:bg-white/70 border border-white/70 px-3 py-1.5 rounded-xl transition-all shadow-sm"
          >
            Reset
          </button>
          <button
            onClick={handleSave}
            disabled={saveState === "saving" || !dirty}
            className="text-xs font-medium text-white bg-violet-500 hover:bg-violet-600 px-4 py-1.5 rounded-xl transition-all shadow-sm disabled:opacity-40 disabled:cursor-not-allowed"
          >
            {saveState === "saving" ? "Saving…" : "Save Changes"}
          </button>
        </div>
      </div>

      {saveState === "ok" && (
        <p className="text-xs text-emerald-600 bg-emerald-50/60 border border-emerald-200/50 rounded-xl px-4 py-2.5">{saveMsg}</p>
      )}
      {saveState === "error" && (
        <p className="text-xs text-red-600 bg-red-50/60 border border-red-200/50 rounded-xl px-4 py-2.5">{saveMsg}</p>
      )}

      {/* ── Section 1: Email Accounts ── */}
      <section>
        <SectionHeader icon="✉" title="Email Accounts" subtitle="IMAP mailboxes to monitor" />
        <div className="space-y-3">
          {config.mailboxes.map((mb, i) => (
            <GlassCard key={i}>
              <div className="flex items-start justify-between mb-4">
                <span className="text-xs font-semibold text-violet-600 bg-violet-50/60 border border-violet-200/40 px-2 py-0.5 rounded-full">
                  Account {i + 1}
                </span>
                {config.mailboxes.length > 1 && (
                  <button
                    onClick={() => update(c => ({ ...c, mailboxes: c.mailboxes.filter((_, j) => j !== i) }))}
                    className="text-xs text-red-400 hover:text-red-600 transition-colors"
                  >
                    Remove
                  </button>
                )}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <FieldLabel hint="used to link groups to this account">Account ID</FieldLabel>
                  <Input value={mb.id} placeholder="main" onChange={v => update(c => {
                    const m = [...c.mailboxes]; m[i] = { ...m[i], id: v }; return { ...c, mailboxes: m };
                  })} />
                </div>
                <div>
                  <FieldLabel hint="hostname or IP">IMAP Server</FieldLabel>
                  <Input value={mb.host} placeholder="imap.gmail.com" onChange={v => update(c => {
                    const m = [...c.mailboxes]; m[i] = { ...m[i], host: v }; return { ...c, mailboxes: m };
                  })} />
                </div>
                <div>
                  <FieldLabel>Port</FieldLabel>
                  <Input type="number" value={mb.port} onChange={v => update(c => {
                    const m = [...c.mailboxes]; m[i] = { ...m[i], port: Number(v) }; return { ...c, mailboxes: m };
                  })} />
                </div>
                <div className="flex items-end pb-1.5">
                  <Toggle
                    checked={mb.tls}
                    label="Use TLS encryption"
                    onChange={v => update(c => {
                      const m = [...c.mailboxes]; m[i] = { ...m[i], tls: v }; return { ...c, mailboxes: m };
                    })}
                  />
                </div>
                <div>
                  <FieldLabel>Username / Email</FieldLabel>
                  <Input value={mb.username} placeholder="monitor@example.com" onChange={v => update(c => {
                    const m = [...c.mailboxes]; m[i] = { ...m[i], username: v }; return { ...c, mailboxes: m };
                  })} />
                </div>
                <div>
                  <FieldLabel hint="env var holding the password">Password Env Var</FieldLabel>
                  <Input value={mb.password_env} placeholder="IMAP_PASSWORD" onChange={v => update(c => {
                    const m = [...c.mailboxes]; m[i] = { ...m[i], password_env: v }; return { ...c, mailboxes: m };
                  })} />
                </div>
              </div>
            </GlassCard>
          ))}
          <button
            onClick={() => update(c => ({ ...c, mailboxes: [...c.mailboxes, blankMailbox()] }))}
            className="w-full text-xs font-medium text-violet-600 bg-white/40 hover:bg-white/60 border border-dashed border-violet-300/60 px-4 py-3 rounded-2xl transition-all"
          >
            + Add Email Account
          </button>
        </div>
      </section>

      {/* ── Section 2: Keyword Groups ── */}
      <section>
        <SectionHeader icon="⌖" title="Watch Groups" subtitle="Define what emails to watch for and how often to expect them" />
        <div className="space-y-3">
          {config.keyword_groups.map((kg, i) => (
            <GlassCard key={i}>
              <div className="flex items-start justify-between mb-4">
                <span className="text-xs font-semibold text-indigo-600 bg-indigo-50/60 border border-indigo-200/40 px-2 py-0.5 rounded-full">
                  {kg.name || `Group ${i + 1}`}
                </span>
                <button
                  onClick={() => update(c => ({ ...c, keyword_groups: c.keyword_groups.filter((_, j) => j !== i) }))}
                  className="text-xs text-red-400 hover:text-red-600 transition-colors"
                >
                  Remove
                </button>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="sm:col-span-2">
                  <FieldLabel>Group Name</FieldLabel>
                  <Input value={kg.name} placeholder="Monthly Sales Report" onChange={v => update(c => {
                    const g = [...c.keyword_groups]; g[i] = { ...g[i], name: v }; return { ...c, keyword_groups: g };
                  })} />
                </div>
                <div>
                  <FieldLabel hint="only emails from this address are checked">Sender Filter</FieldLabel>
                  <Input value={kg.sender_filter} placeholder="reports@company.com" onChange={v => update(c => {
                    const g = [...c.keyword_groups]; g[i] = { ...g[i], sender_filter: v }; return { ...c, keyword_groups: g };
                  })} />
                </div>
                <div>
                  <FieldLabel>Email Account</FieldLabel>
                  <select
                    value={kg.mailbox_id}
                    onChange={e => update(c => {
                      const g = [...c.keyword_groups]; g[i] = { ...g[i], mailbox_id: e.target.value }; return { ...c, keyword_groups: g };
                    })}
                    className="w-full text-sm px-3 py-2 rounded-xl bg-white/50 border border-white/60 focus:outline-none focus:ring-2 focus:ring-violet-300/60 text-gray-700 transition"
                  >
                    {config.mailboxes.map(mb => (
                      <option key={mb.id} value={mb.id}>{mb.id || mb.username || "Unnamed"}</option>
                    ))}
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <FieldLabel hint="press Enter or comma to add">Keywords to match</FieldLabel>
                  <ChipInput
                    values={kg.keywords}
                    placeholder="Type a keyword and press Enter…"
                    onChange={v => update(c => {
                      const g = [...c.keyword_groups]; g[i] = { ...g[i], keywords: v }; return { ...c, keyword_groups: g };
                    })}
                  />
                </div>
                <div>
                  <FieldLabel hint="how often to expect this email">Check Every (minutes)</FieldLabel>
                  <Input type="number" value={kg.interval_minutes} onChange={v => update(c => {
                    const g = [...c.keyword_groups]; g[i] = { ...g[i], interval_minutes: Number(v) }; return { ...c, keyword_groups: g };
                  })} />
                </div>
                <div>
                  <FieldLabel hint="min gap between repeat alerts">Alert Cooldown (minutes)</FieldLabel>
                  <Input type="number" value={kg.alert_cooldown_minutes} onChange={v => update(c => {
                    const g = [...c.keyword_groups]; g[i] = { ...g[i], alert_cooldown_minutes: Number(v) }; return { ...c, keyword_groups: g };
                  })} />
                </div>
                <div className="sm:col-span-2">
                  <FieldLabel hint="hybrid uses AI to improve accuracy">Matching Mode</FieldLabel>
                  <div className="flex gap-2">
                    {(["keyword", "hybrid"] as const).map(mode => (
                      <button
                        key={mode}
                        type="button"
                        onClick={() => update(c => {
                          const g = [...c.keyword_groups]; g[i] = { ...g[i], matching_mode: mode }; return { ...c, keyword_groups: g };
                        })}
                        className={`flex-1 text-sm py-2 rounded-xl border transition-all font-medium ${
                          kg.matching_mode === mode
                            ? "bg-violet-500 text-white border-violet-500 shadow-sm"
                            : "bg-white/40 text-gray-500 border-white/60 hover:bg-white/60"
                        }`}
                      >
                        {mode === "keyword" ? "Keywords only" : "Keywords + AI"}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </GlassCard>
          ))}
          <button
            onClick={() => update(c => ({ ...c, keyword_groups: [...c.keyword_groups, blankGroup(c.mailboxes)] }))}
            className="w-full text-xs font-medium text-indigo-600 bg-white/40 hover:bg-white/60 border border-dashed border-indigo-300/60 px-4 py-3 rounded-2xl transition-all"
          >
            + Add Watch Group
          </button>
        </div>
      </section>

      {/* ── Section 3: Alert Delivery ── */}
      <section>
        <SectionHeader icon="↗" title="Alert Delivery" subtitle="Where to send alerts when a group misses its window" />
        <GlassCard>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <FieldLabel>SMTP Server</FieldLabel>
              <Input value={config.alerting.smtp_host} placeholder="smtp.gmail.com" onChange={v => update(c => ({
                ...c, alerting: { ...c.alerting, smtp_host: v },
              }))} />
            </div>
            <div>
              <FieldLabel>SMTP Port</FieldLabel>
              <Input type="number" value={config.alerting.smtp_port} onChange={v => update(c => ({
                ...c, alerting: { ...c.alerting, smtp_port: Number(v) },
              }))} />
            </div>
            <div className="sm:col-span-2">
              <FieldLabel hint="the 'From' address on alert emails">Send Alerts From</FieldLabel>
              <Input value={config.alerting.from_addr} placeholder="alerts@yourcompany.com" onChange={v => update(c => ({
                ...c, alerting: { ...c.alerting, from_addr: v },
              }))} />
            </div>
            <div className="sm:col-span-2">
              <FieldLabel hint="press Enter or comma to add multiple">Send Alerts To</FieldLabel>
              <ChipInput
                values={config.alerting.to_addrs}
                placeholder="ops@yourcompany.com"
                onChange={v => update(c => ({ ...c, alerting: { ...c.alerting, to_addrs: v } }))}
              />
            </div>
          </div>
        </GlassCard>
      </section>
    </div>
  );
}
