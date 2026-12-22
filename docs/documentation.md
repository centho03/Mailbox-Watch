# Mailbox Watch - Comprehensive Documentation

## 1. Introduction
**Mailbox Watch** is a robust and reliable monitoring service engineered to connect to email inboxes, detect expected messages (such as automated reports, system outputs, or scheduled exports), and validate their delivery timing against configured Service Level Agreements (SLAs). If an expected email fails to arrive within its designated time window, the system triggers alerts to notify operations teams.

---

## 2. System Architecture

Mailbox Watch operates as a containerized application, orchestrating a Python FastAPI backend, a React/Vite frontend, and sandbox mail services for contained testing and operations.

### High-Level Architecture Diagram

```mermaid
graph TD
    subgraph Docker Compose Network
        GM[Greenmail Sandbox\nIMAP :3143 / SMTP :3025]
        MP[Mailpit\nSMTP :1025 / UI :8025]

        subgraph "App Container (:8000)"
            subgraph "Python Backend"
                CFG[Config Loader\nconfig.yaml + .env]
                POL[IMAP Poller\nasyncio loop per mailbox]
                PIPE["Matching Pipeline\n(T1: Sender, T2: Regex, T3: LLM)"]
                ALT[Alerter\nState Machine Processor]
                API[FastAPI\nREST + SSE endpoints]
                DB[(SQLite WAL\nkeyword_state & alert_history)]
            end

            subgraph "React Frontend"
                ST[Status Table\nLive SLAs]
                HP[Health Panel\nSystem Stats]
                CE[Config Editor\nLive reload]
                SSE[useStatusStream\nServer-Sent Events]
            end
        end
    end

    OPS[Ops Team]

    GM -->|IMAP4 Unseen Emails| POL
    CFG -.-> POL
    POL --> PIPE
    PIPE -->|Update match timestamp| DB
    ALT -->|Check elapsed SLA & Write state| DB
    ALT -->|smtplib HTML alert| MP
    MP -->|Deliver Alert| OPS
    DB -->|Read Current State| API
    API -->|SSE JSON Stream| SSE
    SSE --> ST & HP
    CE -->|PUT config changes| API
    API -.->|Hot Reload| POL
```

### Core Components
- **Greenmail**: Acts as a sandbox IMAP server where test emails arrive. In production, this can be swapped with real Google/Exchange servers.
- **Mailpit**: Acts as a catch-all SMTP server for outbound alerts. Operations teams can view delivered alerts through Mailpit's UI.
- **App Container**: Houses both the Python backend and the built static files of the React frontend.
- **SQLite Database**: Operates in WAL (Write-Ahead Logging) mode to safely handle concurrent reads from the API and writes from the polling worker. 

---

## 3. Workflow Deep Dive

### The Matching Pipeline

The heart of the system is the 3-tier matching pipeline, designed to process high volumes of emails efficiently while offering semantic flexibility.

```mermaid
flowchart TD
    Email([New Email Arrives]) --> T1

    subgraph "Hybrid Matching Pipeline"
        T1["Tier 1 — Sender Filter\n(IMAP SEARCH FROM)"]
        T2["Tier 2 — Regex Matcher\n(Subject + Body decode)"]
        T3["Tier 3 — LLM Semantic\n(GPT-4o-mini, Optional)"]

        T1 -- "No Match" --> Ignore1((Discard))
        T1 -- "Match" --> T2
        
        T2 -- "Match" --> Success([Update last_seen_at])
        T2 -- "No Match" --> T3
        
        T3 -- "High Confidence" --> Success
        T3 -- "Low Confidence" --> Ignore2((Discard))
    end
```

1. **Tier 1 (Sender Filter)**: Validates if the email originated from the required sender domain. 
2. **Tier 2 (Regex Matching)**: Decodes the subject and body, applying deterministic regex patterns. If it passes, the process succeeds instantly without network overhead.
3. **Tier 3 (Semantic LLM Fallback)**: If regex fails but the feature is enabled (`LLM_ENABLED=true`), the email snippet is sent to OpenAI to semantically determine if the email relates to the monitored keyword group.

### Alert State Machine

For every configured "Keyword Group", the Alerter periodically checks the time elapsed since the last matched email. 

```mermaid
stateDiagram-v2
    [*] --> CLEAR : System Starts
    
    CLEAR --> WARNING : Time > 75% of interval
    WARNING --> ALERTING : Time > 100% of interval
    
    ALERTING --> ALERTING : Time > 100% (Alert suppressed by Cooldown)
    WARNING --> CLEAR : Matching Email Arrives
    ALERTING --> CLEAR : Matching Email Arrives
    CLEAR --> CLEAR : Matching Email Arrives within window
```

- **OK (Green)**: The SLA is secure.
- **Warning (Yellow)**: The SLA window is 75% exhausted, signaling an approaching deadline.
- **Alerting (Red)**: The SLA window has lapsed. The system dispatches an alert email, flags the state in the database, and enforces an `alert_cooldown_minutes` period to prevent spamming the operations team.

---

## 4. How to Use & Getting Started

### Prerequisites
- Docker and Docker Compose installed.
- An environment file (`.env`). Copy `.env.example` to `.env` and fill the variables (e.g., IMAP passwords).

### Running the Application
From the project root:
```bash
docker-compose up --build -d
```

### Accessing the Interfaces
- **The Dashboard**: `http://localhost:8000`
  - *Health Panel*: Summarized system statistics.
  - *Status Table*: Live view of every keyword group's SLA status.
  - *Alert History*: Chronological log of SLA breaches.
  - *Config Editor*: Secure (RBAC-protected) interface for on-the-fly config changes.
- **Alert Viewer (Mailpit)**: `http://localhost:8025`

---

## 5. Configuration Strategy

Configurations live in `config.yaml` for initial bootstrapping, but can be securely modified via the **Config Editor** UI without requiring downtime.

### Key Config Concepts
1. **Mailboxes**: Defines connection strings to the IMAP servers. Passwords are never hard-coded; they reference variable names inside the `.env` file (`password_env`).
2. **Keyword Groups**: Defines the SLA monitors.
   - `name`: Human-readable identifier (e.g., "Monthly Sales Report").
   - `interval_minutes`: Time limit before it goes into ALERTING mode.
   - `keywords` / `patterns`: Exact phrases, and optional regular expressions, to look for.
   - `alert_cooldown_minutes`: Wait time after an alert before sending another reminder.
3. **Alerting Settings**: Outbound SMTP gateways and recipient mailing lists.
