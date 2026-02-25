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
            if (!res.ok) throw new Error("Invalid password");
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
                throw new Error("Failed to save");
            }
            setMsg("Configuration saved! Backend is reloading.");
            setTimeout(() => setMsg(""), 3000);
        } catch (e: any) {
            setMsg(e.message || "Error saving config");
        } finally {
            setSaving(false);
        }
    };

    if (!token) {
        return (
            <div className="bg-white rounded border border-gray-200 shadow-sm flex flex-col mt-6 mb-8 max-w-md mx-auto p-6">
                <h2 className="text-xl font-bold text-gray-800 mb-4">Admin Login Required</h2>
                <p className="text-sm text-gray-600 mb-6">Editing the configuration requires an administrator password.</p>
                <form onSubmit={handleLogin} className="space-y-4">
                    <div>
                        <input
                            type="password"
                            placeholder="Enter Admin Password"
                            className="w-full border-gray-300 rounded p-2 border focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                        />
                    </div>
                    {msg && <p className="text-red-500 text-sm">{msg}</p>}
                    <button
                        type="submit"
                        disabled={loading || !password}
                        className="w-full bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded font-medium transition-colors disabled:opacity-50"
                    >
                        {loading ? "Verifying..." : "Login"}
                    </button>
                </form>
            </div>
        );
    }

    if (loading || !config) return <div className="p-4 border rounded shadow-sm bg-white mt-6 mb-8">Loading config...</div>;

    return (
        <div className="bg-white rounded border border-gray-200 shadow-sm flex flex-col mt-6 mb-8">
            <div className="px-6 py-4 border-b border-gray-200 bg-gray-50 flex justify-between items-center">
                <h2 className="text-lg font-semibold text-gray-800">Configuration Editor</h2>
                <div className="flex items-center space-x-4">
                    {msg && <span className={`text-sm font-medium px-2 py-1 rounded ${msg.includes("Error") ? "text-red-600 bg-red-50" : "text-green-600 bg-green-50"}`}>{msg}</span>}
                    <button
                        onClick={() => {
                            sessionStorage.removeItem("admin_token");
                            setToken("");
                        }}
                        className="text-gray-500 hover:text-gray-700 text-sm font-medium px-2"
                    >
                        Logout
                    </button>
                    <button
                        onClick={handleSave}
                        disabled={saving}
                        className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded font-medium text-sm transition-colors shadow-sm disabled:opacity-50"
                    >
                        {saving ? "Saving..." : "Save Config & Reload"}
                    </button>
                </div>
            </div>

            <div className="p-6 space-y-8 overflow-auto max-h-[800px]">
                {/* Guidelines Banner */}
                <div className="bg-blue-50 border-l-4 border-blue-500 p-4 rounded-md shadow-sm">
                    <h3 className="text-md font-bold text-blue-800 mb-2">How to use the Configuration Editor</h3>
                    <ul className="list-disc list-inside text-sm text-blue-900 space-y-1">
                        <li><strong>Global Constants:</strong> Sets the base frequency at which monitored mailboxes are actively checked.</li>
                        <li><strong>Keyword Groups:</strong> Define what emails to look for. Set a target <em>Interval (Deadline)</em> date and time; if the email isn't seen by that deadline, an alert is triggered.</li>
                        <li><strong>Alert Settings:</strong> Configure the SMTP server used to send out notification warnings, and who they go to.</li>
                        <li><strong>Mailboxes:</strong> Add IMAP credentials to connect to external inboxes. Passwords left as <code>***</code> will remain unchanged.</li>
                    </ul>
                </div>

                {/* Global Settings */}
                <section>
                    <h3 className="text-md font-bold text-gray-700 border-b pb-2 mb-4">Global Constants</h3>
                    <div className="grid grid-cols-2 gap-4">
                        <div>
                            <label className="block text-sm font-medium text-gray-600 mb-1">Polling Interval (Seconds)</label>
                            <input
                                type="number"
                                className="w-full border-gray-300 rounded p-2 border focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                                value={config.polling_interval_seconds}
                                onChange={(e) => setConfig({ ...config, polling_interval_seconds: parseInt(e.target.value) })}
                            />
                        </div>
                    </div>
                </section>

                {/* Keyword Groups */}
                <section>
                    <div className="flex justify-between items-center border-b pb-2 mb-4">
                        <h3 className="text-md font-bold text-gray-700">Keyword Groups</h3>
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
                            className="bg-green-100 hover:bg-green-200 text-green-700 px-3 py-1 rounded text-xs font-semibold transition-colors"
                        >
                            + Add Group
                        </button>
                    </div>
                    <div className="space-y-6">
                        {config.keyword_groups.map((group: any, i: number) => (
                            <div key={i} className="bg-gray-50 p-4 rounded border border-gray-200">
                                <div className="flex justify-between items-center mb-4">
                                    <input
                                        type="text"
                                        className="font-semibold text-gray-800 bg-transparent border-b-2 border-transparent hover:border-gray-300 focus:border-blue-500 focus:outline-none px-1 w-2/3"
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
                                        className="text-red-500 hover:text-red-700 text-sm font-semibold p-1"
                                    >
                                        Delete
                                    </button>
                                </div>

                                <div className="grid grid-cols-2 gap-4 mb-4">
                                    <div>
                                        <label className="block text-sm font-medium text-gray-600 mb-1">Sender Filter (Optional)</label>
                                        <input
                                            type="text"
                                            className="w-full border-gray-300 rounded p-2 border focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                                            value={group.sender_filter || ""}
                                            onChange={(e) => {
                                                const newGroups = [...config.keyword_groups];
                                                newGroups[i].sender_filter = e.target.value;
                                                setConfig({ ...config, keyword_groups: newGroups });
                                            }}
                                        />
                                    </div>
                                    <div>
                                        <label className="block text-sm font-medium text-gray-600 mb-1">Interval (Deadline)</label>
                                        <input
                                            type="datetime-local"
                                            className="w-full border-gray-300 rounded p-2 border focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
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
                                </div>

                                <div>
                                    <label className="block text-sm font-medium text-gray-600 mb-2">Match Keywords (Tier 2)</label>
                                    <div className="flex flex-wrap gap-2 mb-2">
                                        {group.keywords.map((kw: string, kwIdx: number) => (
                                            <span key={kwIdx} className="bg-blue-100 text-blue-800 text-xs px-2 py-1 rounded-full flex items-center">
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
                                    <div className="flex mt-2">
                                        <input
                                            type="text"
                                            placeholder="Add new keyword..."
                                            className="border-gray-300 rounded-l p-1 border text-sm flex-1 focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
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
                                            className="bg-gray-200 px-3 rounded-r text-gray-700 text-sm hover:bg-gray-300 border border-gray-300 border-l-0"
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
                    <h3 className="text-md font-bold text-gray-700 border-b pb-2 mb-4">Alert Settings</h3>
                    <div className="bg-gray-50 p-4 rounded border border-gray-200">
                        <div className="grid grid-cols-2 gap-4 mb-4">
                            <div>
                                <label className="block text-sm font-medium text-gray-600 mb-1">SMTP Host</label>
                                <input
                                    type="text"
                                    className="w-full border-gray-300 rounded p-2 border focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                                    value={config.alerting.smtp_host}
                                    onChange={(e) => setConfig({ ...config, alerting: { ...config.alerting, smtp_host: e.target.value } })}
                                />
                            </div>
                            <div>
                                <label className="block text-sm font-medium text-gray-600 mb-1">SMTP Port</label>
                                <input
                                    type="number"
                                    className="w-full border-gray-300 rounded p-2 border focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                                    value={config.alerting.smtp_port}
                                    onChange={(e) => setConfig({ ...config, alerting: { ...config.alerting, smtp_port: parseInt(e.target.value) } })}
                                />
                            </div>
                        </div>
                        <div className="mb-4">
                            <label className="block text-sm font-medium text-gray-600 mb-1">From Address</label>
                            <input
                                type="text"
                                className="w-full border-gray-300 rounded p-2 border focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                                value={config.alerting.from_addr}
                                onChange={(e) => setConfig({ ...config, alerting: { ...config.alerting, from_addr: e.target.value } })}
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-gray-600 mb-2">To Addresses (Recipients)</label>
                            <div className="flex flex-wrap gap-2 mb-2">
                                {config.alerting.to_addrs.map((addr: string, idx: number) => (
                                    <span key={idx} className="bg-blue-100 text-blue-800 text-xs px-2 py-1 rounded-full flex items-center">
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
                            <div className="flex mt-2">
                                <input
                                    type="text"
                                    placeholder="Add recipient email..."
                                    className="border-gray-300 rounded-l p-1 border text-sm flex-1 focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                                    onKeyDown={(e) => {
                                        if (e.key === 'Enter' && e.currentTarget.value) {
                                            const newAddrs = [...config.alerting.to_addrs, e.currentTarget.value];
                                            setConfig({ ...config, alerting: { ...config.alerting, to_addrs: newAddrs } });
                                            e.currentTarget.value = "";
                                        }
                                    }}
                                />
                                <button
                                    className="bg-gray-200 px-3 rounded-r text-gray-700 text-sm hover:bg-gray-300 border border-gray-300 border-l-0"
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
                    <div className="flex justify-between items-center border-b pb-2 mb-4">
                        <h3 className="text-md font-bold text-gray-700">Mailbox Connectors</h3>
                        <button
                            onClick={() => {
                                const newMailboxes = [...config.mailboxes];
                                newMailboxes.push({
                                    id: "new_mailbox_" + Date.now(),
                                    host: "imap.example.com",
                                    port: 993,
                                    tls: true,
                                    username: "user@example.com",
                                    password_env: "IMAP_PASSWORD",
                                    password: ""
                                });
                                setConfig({ ...config, mailboxes: newMailboxes });
                            }}
                            className="bg-green-100 hover:bg-green-200 text-green-700 px-3 py-1 rounded text-xs font-semibold transition-colors"
                        >
                            + Add Mailbox
                        </button>
                    </div>
                    <div className="space-y-6">
                        {config.mailboxes.map((mb: any, i: number) => (
                            <div key={i} className="bg-gray-50 p-4 rounded border border-gray-200">
                                <div className="flex justify-between items-center mb-4">
                                    <h4 className="font-semibold text-gray-800">
                                        ID: <input
                                            type="text"
                                            className="bg-transparent border-b-2 border-transparent hover:border-gray-300 focus:border-blue-500 focus:outline-none ml-2 w-32"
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
                                                newMbs[i].password = ""; // clear pass just in case
                                                newMbs.splice(i, 1);
                                                setConfig({ ...config, mailboxes: newMbs });
                                            }
                                        }}
                                        className="text-red-500 hover:text-red-700 text-sm font-semibold p-1"
                                    >
                                        Delete
                                    </button>
                                </div>

                                <div className="grid grid-cols-2 gap-4 mb-4">
                                    <div>
                                        <label className="block text-sm font-medium text-gray-600 mb-1">Host</label>
                                        <input
                                            type="text"
                                            className="w-full border-gray-300 rounded p-2 border focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                                            value={mb.host}
                                            onChange={(e) => {
                                                const newMbs = [...config.mailboxes];
                                                newMbs[i].host = e.target.value;
                                                setConfig({ ...config, mailboxes: newMbs });
                                            }}
                                        />
                                    </div>
                                    <div className="grid grid-cols-2 gap-2">
                                        <div>
                                            <label className="block text-sm font-medium text-gray-600 mb-1">Port</label>
                                            <input
                                                type="number"
                                                className="w-full border-gray-300 rounded p-2 border focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                                                value={mb.port}
                                                onChange={(e) => {
                                                    const newMbs = [...config.mailboxes];
                                                    newMbs[i].port = parseInt(e.target.value);
                                                    setConfig({ ...config, mailboxes: newMbs });
                                                }}
                                            />
                                        </div>
                                        <div className="flex items-center mt-6">
                                            <label className="flex items-center text-sm font-medium text-gray-600 cursor-pointer">
                                                <input
                                                    type="checkbox"
                                                    className="mr-2"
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

                                <div className="grid grid-cols-2 gap-4 mb-2">
                                    <div>
                                        <label className="block text-sm font-medium text-gray-600 mb-1">Username</label>
                                        <input
                                            type="text"
                                            className="w-full border-gray-300 rounded p-2 border focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                                            value={mb.username}
                                            onChange={(e) => {
                                                const newMbs = [...config.mailboxes];
                                                newMbs[i].username = e.target.value;
                                                setConfig({ ...config, mailboxes: newMbs });
                                            }}
                                        />
                                    </div>
                                    <div>
                                        <label className="block text-sm font-medium text-gray-600 mb-1">Password</label>
                                        <input
                                            type="password"
                                            className="w-full border-gray-300 rounded p-2 border focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                                            placeholder="Leave as *** to keep unchanged"
                                            value={mb.password || ""}
                                            onChange={(e) => {
                                                const newMbs = [...config.mailboxes];
                                                newMbs[i].password = e.target.value;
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
