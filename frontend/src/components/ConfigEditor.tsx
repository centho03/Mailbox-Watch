import { useEffect, useState } from "react";

export default function ConfigEditor() {
    const [token, setToken] = useState(sessionStorage.getItem("admin_token") || "");
    const [password, setPassword] = useState("");

    const [config, setConfig] = useState<any>(null);
    const [loading, setLoading] = useState(false);
    const [saving, setSaving] = useState(false);
    const [msg, setMsg] = useState("");

    useEffect(() => {
        if (token) {
            loadConfig();
        }
    }, [token]);

    const handleLogin = async (e: React.FormEvent) => {
        e.preventDefault();
        setLoading(true);
        setMsg("");
        try {
            const res = await fetch("/api/login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ password })
            });
            if (!res.ok) {
                const body = await res.json().catch(() => null);
                throw new Error(typeof body?.detail === "string" ? body.detail : "Login failed");
            }
            const data = await res.json();
            sessionStorage.setItem("admin_token", data.token);
            setToken(data.token);
            setMsg("");
        } catch (e: any) {
            setMsg(e.message);
        } finally {
            setLoading(false);
        }
    };

    const loadConfig = () => {
        setLoading(true);
        fetch("/api/config", {
            headers: { "Authorization": `Bearer ${token}` }
        })
            .then((res) => {
                if (!res.ok) {
                    if (res.status === 401) {
                        sessionStorage.removeItem("admin_token");
                        setToken("");
                    }
                    throw new Error("Failed to load config.");
                }
                return res.json();
            })
            .then((data) => {
                setConfig(data);
                setLoading(false);
            })
            .catch((e) => {
                setMsg(e.message);
                setLoading(false);
            });
    };

    const handleSave = async () => {
        setSaving(true);
        setMsg("");
        try {
            const res = await fetch("/api/config", {
                method: "PUT",
                headers: {
                    "Content-Type": "application/json",
                    "Authorization": `Bearer ${token}`
                },
                body: JSON.stringify(config),
            });
            if (!res.ok) {
                if (res.status === 401) {
                    sessionStorage.removeItem("admin_token");
                    setToken("");
                }
                const body = await res.json().catch(() => null);
                throw new Error(typeof body?.detail === "string" ? body.detail : "Failed to save");
            }
            setMsg("Configuration saved! Backend is reloading.");
            setTimeout(() => setMsg(""), 3000);
        } catch (e: any) {
            setMsg(`Error: ${e.message || "could not save config"}`);
        } finally {
            setSaving(false);
        }
    };

    if (!token) {
        return (
            <div className="bg-white/40 backdrop-blur-xl border border-white/50 shadow-lg rounded-2xl flex flex-col mt-6 mb-8 max-w-md mx-auto p-8 transform transition-all hover:-translate-y-1 hover:shadow-2xl">
                <h2 className="text-2xl font-bold text-gray-800 mb-4 tracking-tight">Admin Login Required</h2>
                <p className="text-sm text-gray-700 mb-6 font-medium">Editing the configuration requires an administrator password.</p>
                <form onSubmit={handleLogin} className="space-y-4">
                    <div>
                        <input
                            type="password"
                            placeholder="Enter Admin Password"
                            className="w-full bg-white/70 border-white/50 rounded-xl p-3 border shadow-inner backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                        />
                    </div>
                    {msg && <p className="text-red-500 text-sm">{msg}</p>}
                    <button
                        type="submit"
                        disabled={loading || !password}
                        className="w-full bg-blue-600/90 hover:bg-blue-600 text-white px-4 py-3 rounded-xl font-bold tracking-wide shadow-md transition-all hover:shadow-lg disabled:opacity-50"
                    >
                        {loading ? "Verifying..." : "Login"}
                    </button>
                </form>
            </div>
        );
    }

    if (loading || !config) return <div className="p-4 border border-white/50 rounded-2xl shadow-sm bg-white/40 backdrop-blur-md mt-6 mb-8 text-gray-800 font-medium text-center">Loading config...</div>;

    return (
        <div className="bg-white/40 backdrop-blur-xl border border-white/50 shadow-lg rounded-2xl flex flex-col mt-6 mb-8 transition-all duration-300">
            <div className="px-6 py-4 border-b border-white/30 bg-white/20 flex justify-between items-center rounded-t-2xl">
                <h2 className="text-lg font-bold text-gray-800">Configuration Editor</h2>
                <div className="flex items-center space-x-4">
                    {msg && <span className={`text-sm font-semibold px-3 py-1.5 rounded-full shadow-sm ${msg.includes("Error") ? "text-red-700 bg-red-100/80 backdrop-blur-sm border border-red-200" : "text-emerald-700 bg-emerald-100/80 backdrop-blur-sm border border-emerald-200"}`}>{msg}</span>}
                    <button
                        onClick={() => {
                            sessionStorage.removeItem("admin_token");
                            setToken("");
                        }}
                        className="text-gray-600 hover:text-gray-900 text-sm font-semibold px-2 hover:underline decoration-2 underline-offset-4 transition-all"
                    >
                        Logout
                    </button>
                    <button
                        onClick={handleSave}
                        disabled={saving}
                        className="bg-indigo-600/90 backdrop-blur-sm hover:bg-indigo-600 text-white px-5 py-2 rounded-xl font-semibold text-sm transition-all shadow-md hover:shadow-lg hover:-translate-y-0.5 disabled:opacity-50 disabled:hover:translate-y-0"
                    >
                        {saving ? "Saving..." : "Save Config & Reload"}
                    </button>
                </div>
            </div>

            <div className="p-6 space-y-8 overflow-auto max-h-[800px] scrollbar-thin scrollbar-thumb-white/40 scrollbar-track-transparent">
                {/* Guidelines Banner */}
                <div className="bg-indigo-50/60 backdrop-blur-md border border-indigo-200/50 p-5 rounded-xl shadow-inner">
                    <h3 className="text-md font-bold text-indigo-900 mb-2">How to use the Configuration Editor</h3>
                    <ul className="list-disc list-inside text-sm text-blue-900 space-y-1">
                        <li><strong>Global Constants:</strong> Sets the base frequency at which monitored mailboxes are actively checked.</li>
                        <li><strong>Keyword Groups:</strong> Define what emails to look for. Set a target <em>Interval (Deadline)</em> date and time; if the email isn't seen by that deadline, an alert is triggered.</li>
                        <li><strong>Alert Settings:</strong> Configure the SMTP server used to send out notification warnings, and who they go to.</li>
                        <li><strong>Mailboxes:</strong> Add IMAP connections to external inboxes. Passwords are read from <code>.env</code>; enter the variable name here, not the password.</li>
                    </ul>
                </div>

                {/* Global Settings */}
                <section>
                    <h3 className="text-md font-bold text-gray-800 border-b border-white/40 pb-2 mb-4 drop-shadow-sm">Global Constants</h3>
                    <div className="grid grid-cols-2 gap-4">
                        <div>
                            <label className="block text-sm font-semibold text-gray-700 mb-1">Polling Interval (Seconds)</label>
                            <input
                                type="number"
                                className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                value={config.polling_interval_seconds}
                                onChange={(e) => setConfig({ ...config, polling_interval_seconds: parseInt(e.target.value) })}
                            />
                        </div>
                    </div>
                </section>

                {/* Keyword Groups */}
                <section>
                    <div className="flex justify-between items-center border-b border-white/40 pb-2 mb-4">
                        <h3 className="text-md font-bold text-gray-800 drop-shadow-sm">Keyword Groups</h3>
                        <button
                            onClick={() => {
                                const newGroups = [...config.keyword_groups];
                                newGroups.push({
                                    name: "New Keyword Group",
                                    mailbox_id: "main",
                                    sender_filter: "",
                                    keywords: [],
                                    matching_mode: "hybrid",
                                    interval_minutes: 5
                                });
                                setConfig({ ...config, keyword_groups: newGroups });
                            }}
                            className="bg-emerald-100/80 backdrop-blur-sm hover:bg-emerald-200/90 text-emerald-800 border border-emerald-200 px-4 py-1.5 rounded-lg text-xs font-bold transition-all shadow-sm hover:shadow"
                        >
                            + Add Group
                        </button>
                    </div>
                    <div className="space-y-6">
                        {config.keyword_groups.map((group: any, i: number) => (
                            <div key={i} className="bg-white/50 backdrop-blur-md p-5 rounded-2xl border border-white/60 shadow-sm hover:shadow-md transition-shadow">
                                <div className="flex justify-between items-center mb-5">
                                    <input
                                        type="text"
                                        className="font-bold text-lg text-gray-800 bg-transparent border-b-2 border-transparent hover:border-white/80 focus:border-indigo-500 focus:outline-none px-1 w-2/3 transition-colors placeholder-gray-500"
                                        value={group.name}
                                        onChange={(e) => {
                                            const newGroups = [...config.keyword_groups];
                                            newGroups[i].name = e.target.value;
                                            setConfig({ ...config, keyword_groups: newGroups });
                                        }}
                                    />
                                    <button
                                        onClick={() => {
                                            if (confirm(`Delete group "${group.name}"?`)) {
                                                const newGroups = [...config.keyword_groups];
                                                newGroups.splice(i, 1);
                                                setConfig({ ...config, keyword_groups: newGroups });
                                            }
                                        }}
                                        className="text-red-500 hover:text-red-700 text-sm font-bold bg-white/40 hover:bg-white/60 px-3 py-1 rounded-lg backdrop-blur-sm border border-red-100 transition-all shadow-sm"
                                    >
                                        Delete
                                    </button>
                                </div>

                                <div className="grid grid-cols-2 gap-5 mb-5">
                                    <div>
                                        <label className="block text-sm font-semibold text-gray-700 mb-1">Sender Filter (Optional)</label>
                                        <input
                                            type="text"
                                            className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                            value={group.sender_filter || ""}
                                            onChange={(e) => {
                                                const newGroups = [...config.keyword_groups];
                                                newGroups[i].sender_filter = e.target.value;
                                                setConfig({ ...config, keyword_groups: newGroups });
                                            }}
                                        />
                                    </div>
                                    <div>
                                        <label className="block text-sm font-semibold text-gray-700 mb-1">Interval (Deadline)</label>
                                        <input
                                            type="datetime-local"
                                            className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                            value={new Date(Date.now() + (group.interval_minutes || 0) * 60000 - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16)}
                                            onChange={(e) => {
                                                const selectedDt = new Date(e.target.value).getTime();
                                                const now = Date.now();
                                                let diff = Math.floor((selectedDt - now) / 60000);
                                                if (diff < 1) diff = 1;
                                                const newGroups = [...config.keyword_groups];
                                                newGroups[i].interval_minutes = diff;
                                                setConfig({ ...config, keyword_groups: newGroups });
                                            }}
                                        />
                                    </div>
                                    <div>
                                        <label className="block text-sm font-semibold text-gray-700 mb-1">Matching Mode</label>
                                        <select
                                            className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                            value={group.matching_mode}
                                            onChange={(e) => {
                                                const newGroups = [...config.keyword_groups];
                                                newGroups[i].matching_mode = e.target.value;
                                                setConfig({ ...config, keyword_groups: newGroups });
                                            }}
                                        >
                                            <option value="keyword">Keywords only</option>
                                            <option value="hybrid">Hybrid (keywords, then AI)</option>
                                            <option value="semantic">Semantic (AI only)</option>
                                        </select>
                                    </div>
                                    <div>
                                        <label className="block text-sm font-semibold text-gray-700 mb-1">Reminder Every (Minutes)</label>
                                        <input
                                            type="number"
                                            min={1}
                                            placeholder="Empty = alert once"
                                            className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                            value={group.alert_cooldown_minutes ?? ""}
                                            onChange={(e) => {
                                                const newGroups = [...config.keyword_groups];
                                                newGroups[i].alert_cooldown_minutes = e.target.value === "" ? null : parseInt(e.target.value);
                                                setConfig({ ...config, keyword_groups: newGroups });
                                            }}
                                        />
                                    </div>
                                </div>

                                <div className="mb-5">
                                    <label className="block text-sm font-semibold text-gray-700 mb-1">Match Patterns (Regular Expressions, One Per Line)</label>
                                    <textarea
                                        rows={2}
                                        placeholder="report-\d+"
                                        className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                        value={(group.patterns ?? []).join("\n")}
                                        onChange={(e) => {
                                            const newGroups = [...config.keyword_groups];
                                            newGroups[i].patterns = e.target.value.split("\n");
                                            setConfig({ ...config, keyword_groups: newGroups });
                                        }}
                                    />
                                </div>

                                <div>
                                    <label className="block text-sm font-semibold text-gray-700 mb-2">Match Keywords (Tier 2)</label>
                                    <div className="flex flex-wrap gap-2 mb-3">
                                        {group.keywords.map((kw: string, kwIdx: number) => (
                                            <span key={kwIdx} className="bg-indigo-100/80 border border-indigo-200 backdrop-blur-sm text-indigo-900 font-medium text-sm px-3 py-1 rounded-full flex items-center shadow-sm">
                                                {kw}
                                                <button
                                                    className="ml-2 text-blue-600 hover:text-blue-900"
                                                    onClick={() => {
                                                        const newGroups = [...config.keyword_groups];
                                                        newGroups[i].keywords.splice(kwIdx, 1);
                                                        setConfig({ ...config, keyword_groups: newGroups });
                                                    }}
                                                >×</button>
                                            </span>
                                        ))}
                                    </div>
                                    <div className="flex mt-2 shadow-sm rounded-lg overflow-hidden border border-white/50 bg-white/40 focus-within:ring-2 focus-within:ring-indigo-300 focus-within:bg-white transition-all">
                                        <input
                                            type="text"
                                            placeholder="Add new keyword..."
                                            className="bg-transparent p-2 text-sm flex-1 outline-none placeholder-gray-500 text-gray-800 font-medium"
                                            onKeyDown={(e) => {
                                                if (e.key === 'Enter' && e.currentTarget.value) {
                                                    const newGroups = [...config.keyword_groups];
                                                    newGroups[i].keywords.push(e.currentTarget.value);
                                                    setConfig({ ...config, keyword_groups: newGroups });
                                                    e.currentTarget.value = "";
                                                }
                                            }}
                                        />
                                        <button
                                            className="bg-indigo-50/50 hover:bg-indigo-100 px-4 text-indigo-700 font-bold text-sm transition-colors border-l border-white/50"
                                            onClick={(e) => {
                                                const input = e.currentTarget.previousElementSibling as HTMLInputElement;
                                                if (input.value) {
                                                    const newGroups = [...config.keyword_groups];
                                                    newGroups[i].keywords.push(input.value);
                                                    setConfig({ ...config, keyword_groups: newGroups });
                                                    input.value = "";
                                                }
                                            }}
                                        >Add</button>
                                    </div>
                                </div>
                            </div>
                        ))}
                    </div>
                </section>

                {/* Alert Settings */}
                <section>
                    <h3 className="text-md font-bold text-gray-800 border-b border-white/40 pb-2 mb-4 drop-shadow-sm">Alert Settings</h3>
                    <div className="bg-white/50 backdrop-blur-md p-5 rounded-2xl border border-white/60 shadow-sm">
                        <div className="grid grid-cols-2 gap-5 mb-5">
                            <div>
                                <label className="block text-sm font-semibold text-gray-700 mb-1">SMTP Host</label>
                                <input
                                    type="text"
                                    className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                    value={config.alerting.smtp_host}
                                    onChange={(e) => setConfig({ ...config, alerting: { ...config.alerting, smtp_host: e.target.value } })}
                                />
                            </div>
                            <div>
                                <label className="block text-sm font-semibold text-gray-700 mb-1">SMTP Port</label>
                                <input
                                    type="number"
                                    className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                    value={config.alerting.smtp_port}
                                    onChange={(e) => setConfig({ ...config, alerting: { ...config.alerting, smtp_port: parseInt(e.target.value) } })}
                                />
                            </div>
                        </div>
                        <div className="grid grid-cols-3 gap-5 mb-5">
                            <div>
                                <label className="block text-sm font-semibold text-gray-700 mb-1">Encryption</label>
                                <select
                                    className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                    value={config.alerting.smtp_security}
                                    onChange={(e) => setConfig({ ...config, alerting: { ...config.alerting, smtp_security: e.target.value } })}
                                >
                                    <option value="none">None (testing only)</option>
                                    <option value="starttls">STARTTLS</option>
                                    <option value="tls">TLS</option>
                                </select>
                            </div>
                            <div>
                                <label className="block text-sm font-semibold text-gray-700 mb-1">SMTP Username (Optional)</label>
                                <input
                                    type="text"
                                    className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                    value={config.alerting.smtp_username || ""}
                                    onChange={(e) => setConfig({ ...config, alerting: { ...config.alerting, smtp_username: e.target.value } })}
                                />
                            </div>
                            <div>
                                <label className="block text-sm font-semibold text-gray-700 mb-1">Password Variable (from .env)</label>
                                <input
                                    type="text"
                                    placeholder="SMTP_PASSWORD"
                                    className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                    value={config.alerting.smtp_password_env || ""}
                                    onChange={(e) => setConfig({ ...config, alerting: { ...config.alerting, smtp_password_env: e.target.value } })}
                                />
                            </div>
                        </div>
                        <div className="mb-5">
                            <label className="block text-sm font-semibold text-gray-700 mb-1">From Address</label>
                            <input
                                type="text"
                                className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                value={config.alerting.from_addr}
                                onChange={(e) => setConfig({ ...config, alerting: { ...config.alerting, from_addr: e.target.value } })}
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-semibold text-gray-700 mb-2">To Addresses (Recipients)</label>
                            <div className="flex flex-wrap gap-2 mb-3">
                                {config.alerting.to_addrs.map((addr: string, idx: number) => (
                                    <span key={idx} className="bg-indigo-100/80 border border-indigo-200 backdrop-blur-sm text-indigo-900 font-medium text-sm px-3 py-1 rounded-full flex items-center shadow-sm">
                                        {addr}
                                        <button
                                            className="ml-2 text-blue-600 hover:text-blue-900"
                                            onClick={() => {
                                                const newAddrs = [...config.alerting.to_addrs];
                                                newAddrs.splice(idx, 1);
                                                setConfig({ ...config, alerting: { ...config.alerting, to_addrs: newAddrs } });
                                            }}
                                        >×</button>
                                    </span>
                                ))}
                            </div>
                            <div className="flex mt-2 shadow-sm rounded-lg overflow-hidden border border-white/50 bg-white/40 focus-within:ring-2 focus-within:ring-indigo-300 focus-within:bg-white transition-all">
                                <input
                                    type="text"
                                    placeholder="Add recipient email..."
                                    className="bg-transparent p-2 text-sm flex-1 outline-none placeholder-gray-500 text-gray-800 font-medium"
                                    onKeyDown={(e) => {
                                        if (e.key === 'Enter' && e.currentTarget.value) {
                                            const newAddrs = [...config.alerting.to_addrs, e.currentTarget.value];
                                            setConfig({ ...config, alerting: { ...config.alerting, to_addrs: newAddrs } });
                                            e.currentTarget.value = "";
                                        }
                                    }}
                                />
                                <button
                                    className="bg-indigo-50/50 hover:bg-indigo-100 px-4 text-indigo-700 font-bold text-sm transition-colors border-l border-white/50"
                                    onClick={(e) => {
                                        const input = e.currentTarget.previousElementSibling as HTMLInputElement;
                                        if (input.value) {
                                            const newAddrs = [...config.alerting.to_addrs, input.value];
                                            setConfig({ ...config, alerting: { ...config.alerting, to_addrs: newAddrs } });
                                            input.value = "";
                                        }
                                    }}
                                >Add</button>
                            </div>
                        </div>
                    </div>
                </section>

                {/* Mailboxes */}
                <section>
                    <div className="flex justify-between items-center border-b border-white/40 pb-2 mb-4">
                        <h3 className="text-md font-bold text-gray-800 drop-shadow-sm">Mailbox Connectors</h3>
                        <button
                            onClick={() => {
                                const newMailboxes = [...config.mailboxes];
                                newMailboxes.push({
                                    id: "new_mailbox_" + Date.now(),
                                    host: "imap.example.com",
                                    port: 993,
                                    tls: true,
                                    username: "user@example.com",
                                    password_env: "IMAP_PASSWORD"
                                });
                                setConfig({ ...config, mailboxes: newMailboxes });
                            }}
                            className="bg-emerald-100/80 backdrop-blur-sm hover:bg-emerald-200/90 text-emerald-800 border border-emerald-200 px-4 py-1.5 rounded-lg text-xs font-bold transition-all shadow-sm hover:shadow"
                        >
                            + Add Mailbox
                        </button>
                    </div>
                    <div className="space-y-6">
                        {config.mailboxes.map((mb: any, i: number) => (
                            <div key={i} className="bg-white/50 backdrop-blur-md p-5 rounded-2xl border border-white/60 shadow-sm hover:shadow-md transition-shadow">
                                <div className="flex justify-between items-center mb-5">
                                    <h4 className="font-bold text-lg text-gray-800 flex items-center">
                                        ID: <input
                                            type="text"
                                            className="bg-transparent border-b-2 border-transparent hover:border-white/80 focus:border-indigo-500 focus:outline-none ml-3 w-40 transition-colors placeholder-gray-500"
                                            value={mb.id}
                                            onChange={(e) => {
                                                const newMbs = [...config.mailboxes];
                                                newMbs[i].id = e.target.value;
                                                setConfig({ ...config, mailboxes: newMbs });
                                            }}
                                        />
                                    </h4>
                                    <button
                                        onClick={() => {
                                            if (confirm(`Delete mailbox "${mb.id}"?`)) {
                                                const newMbs = [...config.mailboxes];
                                                newMbs.splice(i, 1);
                                                setConfig({ ...config, mailboxes: newMbs });
                                            }
                                        }}
                                        className="text-red-500 hover:text-red-700 text-sm font-bold bg-white/40 hover:bg-white/60 px-3 py-1 rounded-lg backdrop-blur-sm border border-red-100 transition-all shadow-sm"
                                    >
                                        Delete
                                    </button>
                                </div>

                                <div className="grid grid-cols-2 gap-5 mb-5">
                                    <div>
                                        <label className="block text-sm font-semibold text-gray-700 mb-1">Host</label>
                                        <input
                                            type="text"
                                            className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                            value={mb.host}
                                            onChange={(e) => {
                                                const newMbs = [...config.mailboxes];
                                                newMbs[i].host = e.target.value;
                                                setConfig({ ...config, mailboxes: newMbs });
                                            }}
                                        />
                                    </div>
                                    <div className="grid grid-cols-2 gap-3">
                                        <div>
                                            <label className="block text-sm font-semibold text-gray-700 mb-1">Port</label>
                                            <input
                                                type="number"
                                                className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                                value={mb.port}
                                                onChange={(e) => {
                                                    const newMbs = [...config.mailboxes];
                                                    newMbs[i].port = parseInt(e.target.value);
                                                    setConfig({ ...config, mailboxes: newMbs });
                                                }}
                                            />
                                        </div>
                                        <div className="flex items-center mt-6">
                                            <label className="flex items-center text-sm font-bold text-gray-700 cursor-pointer hover:text-indigo-700 transition-colors">
                                                <input
                                                    type="checkbox"
                                                    className="mr-3 w-4 h-4 rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                                                    checked={mb.tls}
                                                    onChange={(e) => {
                                                        const newMbs = [...config.mailboxes];
                                                        newMbs[i].tls = e.target.checked;
                                                        setConfig({ ...config, mailboxes: newMbs });
                                                    }}
                                                />
                                                Use TLS
                                            </label>
                                        </div>
                                    </div>
                                </div>

                                <div className="grid grid-cols-2 gap-5 mb-2">
                                    <div>
                                        <label className="block text-sm font-semibold text-gray-700 mb-1">Username</label>
                                        <input
                                            type="text"
                                            className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none"
                                            value={mb.username}
                                            onChange={(e) => {
                                                const newMbs = [...config.mailboxes];
                                                newMbs[i].username = e.target.value;
                                                setConfig({ ...config, mailboxes: newMbs });
                                            }}
                                        />
                                    </div>
                                    <div>
                                        <label className="block text-sm font-semibold text-gray-700 mb-1">Password Variable (from .env)</label>
                                        <input
                                            type="text"
                                            className="w-full bg-white/60 border-white/50 rounded-lg p-2 border shadow-sm backdrop-blur-sm focus:bg-white focus:border-indigo-400 focus:ring-2 focus:ring-indigo-300 transition-all outline-none font-mono"
                                            placeholder="IMAP_PASSWORD"
                                            value={mb.password_env || ""}
                                            onChange={(e) => {
                                                const newMbs = [...config.mailboxes];
                                                newMbs[i].password_env = e.target.value;
                                                setConfig({ ...config, mailboxes: newMbs });
                                            }}
                                        />
                                    </div>
                                </div>
                            </div>
                        ))}
                    </div>
                </section>
            </div>
        </div>
    );
}
