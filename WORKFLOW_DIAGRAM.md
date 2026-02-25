```mermaid
flowchart TD
    %% Phase 1: Trigger
    Timer((⏱️ Poll Timer)) --> Fetch[Fetch Unseen Emails\nimapclient · IMAP4_SSL · UID watermark]
    Fetch --> ConnOK{Connection OK?}
    ConnOK -- Fail --> Retry[Log Error\nExponential Backoff\nRetry]
    Retry --> Fetch
    ConnOK -- Success --> T1

    %% Phase 2: Filtering Pipeline
    subgraph PIPE["📬 Hybrid Filtering Pipeline"]
        T1["🔵 Tier 1 · Gatekeeper\nSender / Domain Filter"]
        T2["🔵 Tier 2 · Matcher\nRegex on Subject + Body"]
        T3["🟠 Tier 3 · Interpreter\nLLM semantic match\nGPT-4o-mini · 200 char snippet"]

        T1 -- No Match --> Ignore((Ignore))
        T1 -- Match --> T2
        T2 -- Match --> Update[✅ Update Last Seen\nTimestamp in SQLite]
        T2 -- No Match --> T3
        T3 -- Confidence High --> Update
        T3 -- Confidence Low --> Ignore
    end

    %% Phase 3: State & Alerting
    Update --> SLA{SLA Window\nExceeded?}
    SLA -- "No · < 75%" --> GREEN[🟢 Status: OK]
    SLA -- "Partial · 75–100%" --> YELLOW[🟡 Status: Warning]
    SLA -- "Yes · > 100%" --> Alerting{Already\nAlerting?}

    Alerting -- Yes\nCooldown Active --> Suppress[Suppress\nDuplicate Alert]
    Alerting -- No --> Alert[🔴 Send Alert Email\nsmtplib → Mailpit]
    Alert --> Flag[Set ALERTING State\n+ timestamp in SQLite]

    %% Phase 4: Dashboard
    GREEN --> API
    YELLOW --> API
    Flag --> API
    Suppress --> API
    Retry --> API

    API["🌐 FastAPI · SSE /api/stream\n/status · /health · /alerts · /metrics"]
    API --> DASH["💻 React Dashboard\nStatus Table · Alert History\nHealth Panel · Config Viewer"]
    DASH --> OPS["👤 Ops Team"]

    style T1 fill:#e1f5fe,stroke:#01579b,color:#000
    style T2 fill:#e1f5fe,stroke:#01579b,color:#000
    style T3 fill:#fff3e0,stroke:#e65100,color:#000
    style GREEN fill:#c8e6c9,stroke:#2e7d32,color:#000
    style YELLOW fill:#fff9c4,stroke:#f9a825,color:#000
    style Alert fill:#ffcdd2,stroke:#c62828,color:#000
    style Flag fill:#ffcdd2,stroke:#c62828,color:#000
    style Update fill:#c8e6c9,stroke:#2e7d32,color:#000
```
