<!-- markdownlint-disable MD013 -->
# 🗂️ Mailbox Watch — Complete Project Plan

> **Challenge:** Build a configurable mailbox-monitoring service that ensures critical emails arrive within expected time windows, with real-time dashboard and alerting.
> **Solo developer · Beginner-friendly · Estimated total time: ~18 hours**

---

## 📌 Table of Contents

1. [Project Overview](#1-project-overview)
2. [Technical Stack](#2-technical-stack)
3. [High-Level Architecture](#3-high-level-architecture)
4. [System Architecture Diagram](#4-system-architecture-diagram)
5. [Project File Structure](#5-project-file-structure)
6. [Project Roadmap](#6-project-roadmap)
7. [Milestone 0 — Environment Setup](#milestone-0--environment-setup-1-hour)
8. [Milestone 1 — Config & Database Layer](#milestone-1--config--database-layer-2-hours)
9. [Milestone 2 — IMAP Poller](#milestone-2--imap-poller-3-hours)
10. [Milestone 3 — Matching Pipeline](#milestone-3--matching-pipeline-2-hours)
11. [Milestone 4 — Alerter & State Machine](#milestone-4--alerter--state-machine-2-hours)
12. [Milestone 5 — FastAPI Backend & API](#milestone-5--fastapi-backend--api-2-hours)
13. [Milestone 6 — React Frontend](#milestone-6--react-frontend-4-hours)
14. [Milestone 7 — Docker Integration](#milestone-7--docker-integration-2-hours)
15. [Milestone 8 — Testing & Demo Polish](#milestone-8--testing--demo-polish-2-hours)
16. [Common Pitfalls & Tips](#common-pitfalls--tips)
17. [Demo Script](#demo-script)

---

## 1. Project Overview

**Mailbox Watch** is a monitoring service that watches one or more email inboxes and checks that expected emails (e.g., scheduled reports, system outputs) arrive within configured time windows.

### What It Does

 | Feature | Description |  
| --- | --- |
 | Inbox monitoring | Connects to mailboxes via IMAP and polls for new messages |
 | Keyword matching | Three-tier pipeline: Sender filter → Regex → LLM |
 | SLA tracking | Tracks last-seen timestamp per keyword group; raises alert if overdue |
 | Alert dispatch | Sends HTML email via SMTP when SLA window is exceeded |
 | Dashboard | Real-time React UI showing OK / Warning / Alert for each group |
 | Config management | YAML + `.env` driven; editable via the UI with hot reload |

### Core Requirements Checklist

- [ ] Monitor one or more mailboxes
- [ ] Detect emails matching required keywords or patterns
- [ ] Validate delivery timing against a configured interval
- [ ] Trigger alerts when expected emails are missing
- [ ] Avoid duplicate alerts (cooldown logic)
- [ ] Survive restarts (persist state in SQLite)
- [ ] Web-based real-time dashboard
- [ ] Configurable without code changes

---

## 2. Technical Stack

``` bash
Backend        Python 3.11+
Web framework  FastAPI (async)
IMAP client    imapclient
Config         Pydantic v2 + PyYAML + python-dotenv
Database       SQLite (WAL mode via aiosqlite)
Alerting       smtplib (standard library)
LLM (opt.)     OpenAI GPT-4o-mini (openai SDK)
Frontend       React 18 + TypeScript + Vite
Styling        Tailwind CSS
Test mail      Mailpit (SMTP catch-all + UI)
IMAP sandbox   Greenmail (Docker)
Containers     Docker + Docker Compose
```

### Dependency Versions

 | Package | Version | Purpose |
| --- | --- | --- |
 | `fastapi` | `^0.111` | REST + SSE API |
 | `uvicorn[standard]` | `^0.29` | ASGI server |
 | `imapclient` | `^3.0` | IMAP connection + UID tracking |
 | `pydantic` | `^2.7` | Config validation |
 | `pyyaml` | `^6.0` | YAML config loading |
 | `python-dotenv` | `^1.0` | .env secret injection |
 | `aiosqlite` | `^0.20` | Async SQLite wrapper |
 | `openai` | `^1.30` | GPT-4o-mini calls (optional) |
 | `react` | `^18` | Frontend framework |
 | `typescript` | `^5` | Type safety |
 | `tailwindcss` | `^3` | Utility CSS styling |

---

## 3. High-Level Architecture

```bash
┌─────────────────────────────────────────────────────────────────────┐
│                        Docker Compose Network                        │
│                                                                      │
│  ┌──────────────┐    IMAP4    ┌─────────────────────────────────┐  │
│  │  Greenmail   │◄────────────│          App Container          │  │
│  │  :3143 IMAP  │             │                                 │  │
│  │  :3025 SMTP  │             │  ┌──────────┐  ┌─────────────┐ │  │
│  └──────────────┘             │  │  Poller  │  │  FastAPI    │ │  │
│                               │  │ Matcher  │  │  REST + SSE │ │  │
│  ┌──────────────┐    SMTP     │  │ Alerter  │  └──────┬──────┘ │  │
│  │   Mailpit    │◄────────────│  └────┬─────┘         │        │  │
│  │  :1025 SMTP  │             │       │       ┌────────▼──────┐ │  │
│  │  :8025 UI    │             │  ┌────▼─────┐ │ React Static  │ │  │
│  └──────────────┘             │  │  SQLite  │ │  Dashboard    │ │  │
│                               │  └──────────┘ └───────────────┘ │  │
│                               └─────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
                                         │
                               ┌─────────▼─────────┐
                               │  Ops Team Browser  │
                               │  localhost:8000    │
                               └───────────────────┘
```

**Data flows:**

1. **Greenmail → Poller:** IMAP4 connection; poller fetches unseen messages every N seconds
2. **Poller → Matcher:** Each message goes through the 3-tier matching pipeline
3. **Matcher → SQLite:** Matched emails update `last_seen_at` in `keyword_state` table
4. **SQLite → Alerter:** On each poll, alerter checks if any group exceeded its interval
5. **Alerter → Mailpit:** Sends HTML alert email; Mailpit catches it and shows it in its UI
6. **SQLite → FastAPI:** REST endpoints read state; SSE stream pushes updates every 5s
7. **FastAPI → React:** Dashboard rendered from REST data; live updates via `EventSource`

---

## 4. System Architecture Diagram

```mermaid
flowchart TD
    Timer((Poll Timer\n30s default)) --> Fetch[Fetch Unseen Emails\nimapclient · UID watermark]
    Fetch --> ConnOK{IMAP OK?}
    ConnOK -- Fail --> Retry[Log error\nExponential backoff]
    Retry --> Fetch
    ConnOK -- OK --> T1

    subgraph PIPE["Hybrid Matching Pipeline"]
        T1["Tier 1 — Sender Filter\nIMAP SEARCH FROM"]
        T2["Tier 2 — Regex Matcher\ndecode_header · subject + body"]
        T3["Tier 3 — LLM Semantic\nGPT-4o-mini · 200 char snippet\n(optional, flag-gated)"]

        T1 -- No match --> Ignore1((Ignore))
        T1 -- Match --> T2
        T2 -- Match --> Update
        T2 -- No match --> T3
        T3 -- Confidence high --> Update
        T3 -- Confidence low --> Ignore2((Ignore))
    end

    Update[Update last_seen_at\nin SQLite keyword_state] --> SLA

    SLA{Overdue?}
    SLA -- "< 75% of window" --> GREEN[Status: OK]
    SLA -- "75–100% of window" --> YELLOW[Status: Warning]
    SLA -- "> 100% of window" --> Already{Already alerting?}

    Already -- "Yes + cooldown" --> Suppress[Suppress duplicate]
    Already -- No --> SendAlert[Send HTML email\nsmtplib → Mailpit]
    SendAlert --> SetFlag[Write ALERTING state\n+ timestamp to SQLite]

    GREEN --> API
    YELLOW --> API
    SetFlag --> API
    Suppress --> API
    Retry --> API

    API["FastAPI\nGET /api/status\nGET /api/health\nGET /api/alerts\nSSE /api/stream"]

    API --> DASH["React Dashboard\nStatus Table · Health Panel\nAlert History · Config Editor"]
    DASH --> OPS[Ops Team]
```

### Alert State Machine

```mermaid
stateDiagram-v2
    [*] --> CLEAR : App starts
    CLEAR --> WARNING : last_seen_at > 75% of interval
    WARNING --> ALERTING : last_seen_at > 100% of interval
    ALERTING --> ALERTING : Still overdue + cooldown active (suppress)
    ALERTING --> CLEAR : Matching email arrives
    WARNING --> CLEAR : Matching email arrives
    CLEAR --> CLEAR : Email arrives within window
```

### Database Schema

```mermaid
erDiagram
    keyword_state {
        TEXT group_name PK
        TEXT mailbox_id
        TEXT status
        DATETIME last_seen_at
        DATETIME last_checked_at
        DATETIME last_alert_sent_at
        INTEGER alert_count
    }
    alert_history {
        INTEGER id PK
        TEXT group_name FK
        TEXT status
        TEXT message
        DATETIME triggered_at
    }
    system_health {
        TEXT key PK
        TEXT value
        DATETIME updated_at
    }
    keyword_state ||--o{ alert_history : "generates"
```

---

## 5. Project File Structure

```bash
mailbox-watch/
│
├── 📄 config.yaml              ← Main config: mailboxes, keyword groups, alerting
├── 📄 .env.example             ← Template for secrets (passwords, API keys)
├── 📄 .env                     ← Your actual secrets — DO NOT commit
├── 📄 Dockerfile               ← Multi-stage: build React → serve with Python
├── 📄 docker-compose.yml       ← Compose: app + mailpit + greenmail
├── 📄 requirements.txt         ← Python dependencies
│
├── backend/
│   ├── 📄 main.py              ← FastAPI app entry point, lifespan startup/shutdown
│   ├── 📄 config.py            ← Pydantic v2 models; loads config.yaml + .env
│   ├── 📄 state.py             ← SQLiteStateStore: all DB reads/writes
│   ├── 📄 poller.py            ← asyncio task per mailbox; IMAP connection loop
│   ├── 📄 matcher.py           ← 3-tier pipeline: T1 sender, T2 regex, T3 LLM
│   ├── 📄 alerter.py           ← State machine; computes status; sends alert emails
│   └── api/
│       ├── 📄 __init__.py
│       ├── 📄 status.py        ← GET /api/status, GET /api/health, SSE /api/stream
│       ├── 📄 alerts.py        ← GET /api/alerts
│       └── 📄 config_api.py    ← GET /api/config, PUT /api/config (hot reload)
│
├── frontend/
│   ├── 📄 package.json
│   ├── 📄 vite.config.ts
│   ├── 📄 tailwind.config.js
│   ├── 📄 tsconfig.json
│   ├── 📄 index.html
│   └── src/
│       ├── 📄 main.tsx         ← React entry point
│       ├── 📄 App.tsx          ← Root component; layout shell
│       ├── components/
│       │   ├── 📄 StatusTable.tsx    ← Table of keyword groups with status badges
│       │   ├── 📄 HealthPanel.tsx    ← Last check time + active alert count
│       │   ├── 📄 AlertHistory.tsx   ← Scrollable log of past alerts
│       │   └── 📄 ConfigEditor.tsx   ← Form to view/edit config via API
│       └── hooks/
│           └── 📄 useStatusStream.ts ← EventSource hook for SSE /api/stream
│
└── data/                       ← Created at runtime; holds mailbox.db (SQLite)
```

### File Responsibilities (Quick Reference)

 | File | What you build here | When you touch it |
| --- | --- | --- |
 | `config.yaml` | All operator settings | M1, then whenever adding groups |
 | `backend/config.py` | Pydantic models that validate YAML | M1 |
 | `backend/state.py` | DB init, read/write helpers | M1 |
 | `backend/poller.py` | IMAP loop, UID watermark | M2 |
 | `backend/matcher.py` | T1/T2/T3 pipeline | M3 |
 | `backend/alerter.py` | Status calc, alert send | M4 |
 | `backend/main.py` | Wire everything together | M5 |
 | `backend/api/*.py` | REST endpoints, SSE | M5 |
 | `frontend/src/...` | React UI components | M6 |
 | `Dockerfile` | Build/serve container | M7 |
 | `docker-compose.yml` | Service orchestration | M7 |

---

## 6. Project Roadmap

```mermaid
gantt
    title Mailbox Watch — Solo Developer Roadmap
    dateFormat  HH:mm
    axisFormat %H:%M

    section Foundation
    M0 Environment Setup         :m0, 00:00, 1h
    M1 Config & Database         :m1, after m0, 2h

    section Core Backend
    M2 IMAP Poller               :m2, after m1, 3h
    M3 Matching Pipeline         :m3, after m2, 2h
    M4 Alerter & State Machine   :m4, after m3, 2h

    section API & Frontend
    M5 FastAPI API               :m5, after m4, 2h
    M6 React Frontend            :m6, after m5, 4h

    section Integration
    M7 Docker Integration        :m7, after m6, 2h
    M8 Testing & Demo Polish     :m8, after m7, 2h
```

### Milestone Summary

 | # | Milestone | Est. Time | Key Output |
| --- | --- | --- | --- |
 | 0 | Environment Setup | 1h | Working Python env + repo |
 | 1 | Config & Database | 2h | `config.py` + `state.py` |
 | 2 | IMAP Poller | 3h | `poller.py` fetching emails |
 | 3 | Matching Pipeline | 2h | `matcher.py` T1/T2/T3 |
 | 4 | Alerter & State Machine | 2h | `alerter.py` + alert emails |
 | 5 | FastAPI Backend & API | 2h | All REST + SSE endpoints |
 | 6 | React Frontend | 4h | Full live dashboard |
 | 7 | Docker Integration | 2h | `docker-compose up` works |
 | 8 | Testing & Demo Polish | 2h | End-to-end demo ready |
 | | **Total** | **~18h** | |

---

## Milestone 0 — Environment Setup (1 hour)

### Milestone 0 Goal

Have a working project skeleton: folder structure, Python virtual environment, Node.js, and all dependencies installable.

### Prerequisites

- Python 3.11+ installed (`python3 --version`)
- Node.js 20+ installed (`node --version`)
- Docker + Docker Compose installed (`docker --version`)
- A code editor (VS Code recommended)

### Milestone 0 Todo List

- [ ] Create the project root directory
- [ ] Initialize a git repository
- [ ] Create the folder structure (see Section 5)
- [ ] Create and activate a Python virtual environment
- [ ] Create `requirements.txt`
- [ ] Install Python dependencies
- [ ] Scaffold the React/Vite project inside `frontend/`
- [ ] Install Node dependencies
- [ ] Create `.env.example` and `.gitignore`
- [ ] Verify everything runs (hello world)

### Milestone 0 Step-by-Step Instructions

**1. Create folder structure:**

```bash
mkdir -p mailbox-watch/backend/api
mkdir -p mailbox-watch/frontend
mkdir -p mailbox-watch/data
cd mailbox-watch
git init
```

**2. Create Python virtual environment:**

```bash
python3 -m venv venv
source venv/bin/activate        # Linux/Mac
# On Windows: venv\Scripts\activate
```

**3. Create `requirements.txt`:**

```bash
fastapi==0.111.0
uvicorn[standard]==0.29.0
imapclient==3.0.1
pydantic==2.7.1
pyyaml==6.0.1
python-dotenv==1.0.1
aiosqlite==0.20.0
openai==1.30.0
```

**4. Install Python dependencies:**

```bash
pip install -r requirements.txt
```

**5. Scaffold the React frontend:**

```bash
cd frontend
npm create vite@latest . -- --template react-ts
npm install
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init -p
cd ..
```

**6. Create `.env.example`:**

```bash
IMAP_PASSWORD=secret
OPENAI_API_KEY=sk-...
LLM_ENABLED=false
```

**7. Create `.gitignore`:**

```bash
venv/
__pycache__/
*.pyc
.env
data/
frontend/node_modules/
frontend/dist/
```

### Milestone 0 💡 Tips
>
> **Tip:** Always activate your virtual environment before working on Python files. You'll know it's active when you see `(venv)` at the start of your terminal prompt.
> **Tip:** After running `npm create vite`, the frontend scaffold will have example files. You don't need to delete them yet — just focus on the structure.

---

## Milestone 1 — Config & Database Layer (2 hours)

### Milestone 1 Goal

Build the foundation that every other module depends on: typed configuration loading from `config.yaml` and a SQLite database store.

### Milestone 1 Todo List

- [ ] Write `config.yaml` with at least one mailbox and one keyword group
- [ ] Build Pydantic models in `backend/config.py`
- [ ] Write YAML + `.env` loader function
- [ ] Create `backend/state.py` with database init and CRUD helpers
- [ ] Test loading config and creating/reading from DB manually

### `config.yaml` Shape

```yaml
mailboxes:
  - id: main
    host: greenmail     # Docker service name
    port: 3143
    tls: false
    username: monitor@localhost
    password_env: IMAP_PASSWORD   # reads from .env

keyword_groups:
  - name: "Monthly Sales Report"
    mailbox_id: main
    sender_filter: "reports@erp.internal"
    keywords:
      - "sales report"
      - "monthly revenue"
    matching_mode: hybrid     # keyword | hybrid (keyword+LLM)
    interval_minutes: 5       # use small values for demo!
    alert_cooldown_minutes: 3

alerting:
  smtp_host: mailpit           # Docker service name
  smtp_port: 1025
  from_addr: alerts@mailbox-watch
  to_addrs:
    - ops@company.com

polling_interval_seconds: 30
```

### `backend/config.py` — Pydantic Models

The file should define these classes (model names are important — they match YAML keys):

```text
AppConfig
  └── mailboxes: list[MailboxConfig]
  └── keyword_groups: list[KeywordGroupConfig]
  └── alerting: AlertingConfig
  └── polling_interval_seconds: int = 30

MailboxConfig
  └── id, host, port, tls, username, password_env

KeywordGroupConfig
  └── name, mailbox_id, sender_filter, keywords, matching_mode
  └── interval_minutes, alert_cooldown_minutes

AlertingConfig
  └── smtp_host, smtp_port, from_addr, to_addrs
```

**Key function to implement:**

```python
def load_config(path="config.yaml") -> AppConfig:
    # 1. Load .env with python-dotenv
    # 2. Read YAML file
    # 3. Resolve password_env fields → actual password strings
    # 4. Parse into AppConfig Pydantic model
    # 5. Return validated config
```

### `backend/state.py` — SQLite Store

**Three tables to create:**

```sql
-- Tracks the last seen email and alert status per keyword group
CREATE TABLE IF NOT EXISTS keyword_state (
    group_name TEXT PRIMARY KEY,
    mailbox_id TEXT,
    status TEXT DEFAULT 'OK',           -- OK | WARNING | ALERTING
    last_seen_at DATETIME,              -- when last matching email arrived
    last_checked_at DATETIME,
    last_alert_sent_at DATETIME,
    alert_count INTEGER DEFAULT 0
);

-- Immutable log of every alert event
CREATE TABLE IF NOT EXISTS alert_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_name TEXT,
    status TEXT,
    message TEXT,
    triggered_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Key/value store for system health info
CREATE TABLE IF NOT EXISTS system_health (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

**Key functions to implement in `StateStore` class:**

- `async def init_db()` — create tables, enable WAL mode
- `async def get_keyword_state(group_name)` → dict
- `async def upsert_keyword_state(group_name, **fields)` — insert or update
- `async def append_alert_history(group_name, status, message)`
- `async def get_all_status()` → list of all groups
- `async def get_recent_alerts(limit=50)` → list
- `async def set_health(key, value)`
- `async def get_health(key)` → str

### Milestone 1 💡 Tips

> **Tip (Pydantic):** Use `model_validator` to resolve `password_env`. Inside the validator, call `os.getenv(self.password_env)` to turn the env var name into the actual password, and store it as a new field called `password`.
>
> **Tip (SQLite WAL):** After opening the DB connection, run `PRAGMA journal_mode=WAL` and `PRAGMA synchronous=NORMAL`. This makes reads and writes not block each other, which matters when the poller writes while the API reads.
>
> **Tip (aiosqlite):** Use `async with aiosqlite.connect(DB_PATH) as db:` for each operation. Set `db.row_factory = aiosqlite.Row` to get dictionary-style access to row columns.

---

## Milestone 2 — IMAP Poller (3 hours)

### Milestone 2 Goal

Connect to a Greenmail IMAP server and continuously poll for new messages, tracking which UIDs have already been processed.

### How IMAP + UID Watermarking Works

```text
First poll:  SEARCH UNSEEN → [101, 102, 103]  → process all → store max_uid = 103
Second poll: SEARCH UID 104:* → [104, 105]    → process new → store max_uid = 105
```

This way you never re-process the same email, even after a restart.

### Milestone 2 Todo List

- [ ] Start Greenmail via `docker-compose up greenmail` and verify it's reachable
- [ ] Read IMAP basics: connect, login, select folder, search, fetch
- [ ] Build `IMAPPoller` class with connect/reconnect logic
- [ ] Implement `fetch_new_messages()` with UID watermarking
- [ ] Implement `asyncio` task loop with error handling + backoff
- [ ] Test by manually sending an email to Greenmail and seeing it logged

### Starting Greenmail for Testing

Add this to `docker-compose.yml` first (see Milestone 7 for the full file):

```yaml
greenmail:
  image: greenmail/standalone:2.0.1
  ports:
    - "3143:3143"
    - "3025:3025"
  environment:
    - GREENMAIL_OPTS=-Dgreenmail.setup.test.imap -Dgreenmail.users=monitor:secret@localhost
```

Then run:

```bash
docker-compose up greenmail
```

### `backend/poller.py` — Key Class Structure

```python
class IMAPPoller:
    def __init__(self, mailbox_cfg, app_config, state_store, matcher, alerter):
        ...

    async def start(self):
        """Main loop — call this as an asyncio task"""
        while True:
            try:
                await self._connect()
                await self._poll_once()
            except Exception as e:
                logger.error(f"Poll error: {e}")
                await self._backoff()
            finally:
                await asyncio.sleep(app_config.polling_interval_seconds)

    def _connect(self):
        """Use imapclient.IMAPClient to connect and login"""

    def _poll_once(self):
        """Fetch new msgs since last UID → pass each to matcher"""
```

**IMAP connection snippet (imapclient):**

```python
from imapclient import IMAPClient

client = IMAPClient(host, port=port, ssl=tls)
client.login(username, password)
client.select_folder("INBOX")

# First run: get all unseen
uids = client.search(["UNSEEN"])

# Subsequent runs: only get UIDs after the watermark
uids = client.search(["UID", f"{last_uid + 1}:*"])

# Fetch headers + body
messages = client.fetch(uids, ["RFC822"])
```

**Exponential backoff implementation:**

```python
async def _backoff(self):
    wait = min(2 ** self._fail_count, 300)  # max 5 minutes
    self._fail_count += 1
    logger.info(f"Retrying in {wait}s...")
    await asyncio.sleep(wait)
```

### Milestone 2 💡 Tips

> **Tip:** `imapclient` is synchronous. Wrap blocking calls with `asyncio.get_event_loop().run_in_executor(None, blocking_fn)` so they don't freeze the entire async event loop.
>
> **Tip:** The UID watermark (`last_uid`) must be stored in SQLite. Read it from `system_health` table with key `"last_uid_{mailbox_id}"` at startup. Update it after each successful poll.
>
> **Tip:** When searching with `UID 104:*`, if there are no messages ≥ 104, imapclient returns an empty list — not an error. Always handle the empty case.
>
> **Tip:** Greenmail's username format is `monitor@localhost`. The password is whatever you set in `GREENMAIL_OPTS`.

---

## Milestone 3 — Matching Pipeline (2 hours)

### Milestone 3 Goal

Process each fetched email through the three-tier matching pipeline.

### Pipeline Flow

```text
Email arrives
    │
    ▼
[Tier 1] Does sender/domain match sender_filter?
    │ No → Discard (log "filtered out")
    │ Yes ↓
[Tier 2] Does subject or body match any keyword regex?
    │ Yes → MATCH (update last_seen_at)
    │ No ↓
[Tier 3] (if LLM_ENABLED) Ask GPT-4o-mini: "Does this email relate to {group.name}?"
    │ High confidence → MATCH
    │ Low confidence → Discard
```

### Milestone 3 Todo List

- [ ] Build `EmailMessage` dataclass to hold parsed email data
- [ ] Implement Tier 1: sender domain comparison
- [ ] Implement Tier 2: regex match on subject + body
- [ ] Implement Tier 3: GPT-4o-mini call (behind `LLM_ENABLED` flag)
- [ ] Write `match(email, group)` function that runs T1→T2→T3
- [ ] Handle multi-part emails and encoded headers correctly

### `backend/matcher.py` — Milestone 3 Key Logic

**Parsing an RFC822 email message:**

```python
import email
from email.header import decode_header

def parse_message(raw_bytes) -> dict:
    msg = email.message_from_bytes(raw_bytes)

    # Decode subject (may be encoded as =?UTF-8?...)
    subject_parts = decode_header(msg.get("Subject", ""))
    subject = " ".join(
        part.decode(enc or "utf-8") if isinstance(part, bytes) else part
        for part, enc in subject_parts
    )

    # Get sender
    sender = msg.get("From", "")

    # Extract body (handle multipart)
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                body += part.get_payload(decode=True).decode("utf-8", errors="ignore")
    else:
        body = msg.get_payload(decode=True).decode("utf-8", errors="ignore")

    return {"subject": subject, "sender": sender, "body": body}
```

**Tier 1 — Sender Filter:**

```python
def tier1_sender_match(sender: str, sender_filter: str) -> bool:
    return sender_filter.lower() in sender.lower()
```

**Tier 2 — Regex Match:**

```python
import re

def tier2_regex_match(text: str, keywords: list[str]) -> bool:
    combined = "|".join(re.escape(kw) for kw in keywords)
    return bool(re.search(combined, text, re.IGNORECASE))
```

**Tier 3 — LLM Match:**

```python
from openai import AsyncOpenAI

async def tier3_llm_match(subject: str, body: str, group_name: str) -> bool:
    client = AsyncOpenAI()  # uses OPENAI_API_KEY from env
    snippet = (subject + " " + body)[:200]
    prompt = f'Does this email relate to "{group_name}"? Reply with just YES or NO.\n\n{snippet}'
    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=5,
    )
    return "YES" in response.choices[0].message.content.upper()
```

### Milestone 3 💡 Tips

> **Tip:** For the demo, set `matching_mode: keyword` (Tier 2 only) — it's faster and has no API cost. Only enable LLM mode if you want to show the Tier 3 feature explicitly.
>
> **Tip:** Email subjects are often encoded (e.g., `=?UTF-8?B?U2FsZXM=?=`). Always use `decode_header` and then decode bytes. Failing to do this will make all regex matches fail on non-ASCII characters.
>
> **Tip:** Test Tier 2 in isolation with Python's `re` module in a REPL before plugging it into the poller. It's much faster to iterate.

---

## Milestone 4 — Alerter & State Machine (2 hours)

### Milestone 4 Goal

After each matching check, compute the current status (OK / Warning / Alerting) for each keyword group and send alert emails when needed.

### Status Computation Rules

```text
elapsed = now - last_seen_at
ratio   = elapsed / interval_minutes

ratio < 0.75  →  Status: OK      (green)
ratio < 1.00  →  Status: WARNING  (yellow)
ratio >= 1.00  →  Status: ALERTING (red)
  + cooldown check before sending email
```

### Milestone 4 Todo List

- [ ] Write `compute_status(group, last_seen_at)` function
- [ ] Implement cooldown check using `last_alert_sent_at`
- [ ] Build `send_alert_email(group, state_data)` using `smtplib`
- [ ] Create HTML email template (inline styles, no external CSS)
- [ ] Wire alerter into the poller's main loop — called after every poll
- [ ] Test by setting `interval_minutes: 1` and waiting

### `backend/alerter.py` — Milestone 4 Key Logic

**Status computation:**

```python
from datetime import datetime, timedelta

def compute_status(interval_minutes: int, last_seen_at: datetime | None) -> str:
    if last_seen_at is None:
        return "ALERTING"   # Never seen — immediately alert
    elapsed = datetime.utcnow() - last_seen_at
    ratio = elapsed.total_seconds() / (interval_minutes * 60)
    if ratio < 0.75:
        return "OK"
    elif ratio < 1.0:
        return "WARNING"
    else:
        return "ALERTING"
```

**Cooldown check:**

```python
def should_send_alert(last_alert_sent_at: datetime | None, cooldown_minutes: int) -> bool:
    if last_alert_sent_at is None:
        return True
    elapsed = datetime.utcnow() - last_alert_sent_at
    return elapsed > timedelta(minutes=cooldown_minutes)
```

**Sending an alert email:**

```python
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

def send_alert_email(cfg, group_name: str, elapsed_str: str):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[ALERT] Missing email: {group_name}"
    msg["From"] = cfg.alerting.from_addr
    msg["To"] = ", ".join(cfg.alerting.to_addrs)

    html = f"""
    <html><body>
    <h2 style="color:red">⚠ Missing Email Alert</h2>
    <p><strong>Keyword Group:</strong> {group_name}</p>
    <p><strong>Last seen:</strong> {elapsed_str} ago</p>
    <p>No matching email has arrived within the configured window.</p>
    </body></html>
    """
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(cfg.alerting.smtp_host, cfg.alerting.smtp_port) as server:
        server.sendmail(cfg.alerting.from_addr, cfg.alerting.to_addrs, msg.as_string())
```

### Milestone 4 💡 Tips

> **Tip:** Use `datetime.utcnow()` consistently everywhere. Mixing UTC and local time will cause timing bugs that are very hard to debug.
>
> **Tip:** For the initial state (first run, no email ever seen): decide upfront whether to start the timer from "first poll time" or to immediately alert. The safest default is to treat `last_seen_at = None` as "never received" and alert after one full interval.
>
> **Tip:** Mailpit catches all outgoing SMTP without any configuration on your side — just point `smtp_host` to the Mailpit container name and `smtp_port` to 1025. Open `localhost:8025` to see caught emails.

---

## Milestone 5 — FastAPI Backend & API (2 hours)

### Milestone 5 Goal

Expose all backend functionality through a clean REST API, plus a Server-Sent Events stream for real-time dashboard updates.

### API Endpoints

 | Method | Path | Description |
| --- | --- | --- |
 | GET | `/api/status` | All keyword groups with current status |
 | GET | `/api/health` | System health: last check time, active alerts |
 | GET | `/api/alerts` | Recent alert history (last 50) |
 | GET | `/api/config` | Current config (redacted passwords) |
 | PUT | `/api/config` | Update config + trigger hot reload |
 | GET | `/api/stream` | SSE stream — pushes status JSON every 5s |

### Milestone 5 Todo List

- [ ] Create `backend/main.py` with FastAPI app and lifespan
- [ ] Write startup logic: init DB, start poller tasks
- [ ] Write shutdown logic: cancel poller tasks cleanly
- [ ] Implement all REST endpoints in `backend/api/`
- [ ] Implement SSE endpoint `/api/stream`
- [ ] Add CORS middleware (needed for local React dev)
- [ ] Mount React build as static files
- [ ] Test all endpoints with `curl` or Postman

### `backend/main.py` — App Structure

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

poller_tasks = []

@asynccontextmanager
async def lifespan(app: FastAPI):
    # STARTUP
    config = load_config()
    await state_store.init_db()
    for mailbox in config.mailboxes:
        task = asyncio.create_task(IMAPPoller(mailbox, ...).start())
        poller_tasks.append(task)
    yield
    # SHUTDOWN
    for task in poller_tasks:
        task.cancel()

app = FastAPI(lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], ...)

# Mount React build
app.mount("/", StaticFiles(directory="frontend/dist", html=True), name="static")
```

### SSE Endpoint

```python
from fastapi.responses import StreamingResponse
import asyncio, json

@router.get("/api/stream")
async def status_stream():
    async def event_generator():
        while True:
            data = await state_store.get_all_status()
            yield f"data: {json.dumps(data)}\n\n"
            await asyncio.sleep(5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
```

### `GET /api/status` Response Shape

```json
[
  {
    "group_name": "Monthly Sales Report",
    "status": "OK",
    "last_seen_at": "2025-02-24T10:30:00Z",
    "last_checked_at": "2025-02-24T10:31:00Z",
    "interval_minutes": 60,
    "elapsed_minutes": 1
  }
]
```

### Milestone 5 💡 Tips

> **Tip:** During development, run the backend directly (not in Docker) with `uvicorn backend.main:app --reload`. The `--reload` flag auto-restarts on code changes.
>
> **Tip:** Add CORS middleware with `allow_origins=["http://localhost:5173"]` (Vite's default port) so the React dev server can call the API.
>
> **Tip:** SSE requires the response headers `Content-Type: text/event-stream` and `Cache-Control: no-cache`. FastAPI's `StreamingResponse` handles this when you set `media_type="text/event-stream"`.
>
> **Tip:** For config hot reload, store the config in a module-level variable. The hot reload endpoint replaces it and calls `poller.reload_config(new_config)`.

---

## Milestone 6 — React Frontend (4 hours)

### Milestone 6 Goal

Build the real-time dashboard: a table of keyword group statuses, a health panel, alert history log, and an optional config editor.

### Component Map

```text
App.tsx
├── HealthPanel.tsx          ← top bar: "Last check 10s ago · 2 active alerts"
├── StatusTable.tsx          ← main table of all keyword groups
│   └── StatusBadge          ← inline: green/yellow/red pill
├── AlertHistory.tsx         ← scrollable list of past alerts
└── ConfigEditor.tsx         ← accordion/modal with editable config form
```

### Milestone 6 Todo List

- [ ] Configure Tailwind CSS (edit `tailwind.config.js`)
- [ ] Build `useStatusStream` hook (SSE connection)
- [ ] Build `HealthPanel` component
- [ ] Build `StatusTable` component with color-coded status badges
- [ ] Build `AlertHistory` component
- [ ] Build `ConfigEditor` component (read-only first, then editable)
- [ ] Wire everything together in `App.tsx`
- [ ] Test with live backend data

### `hooks/useStatusStream.ts`

```typescript
import { useState, useEffect } from "react";

export interface GroupStatus {
  group_name: string;
  status: "OK" | "WARNING" | "ALERTING";
  last_seen_at: string | null;
  last_checked_at: string;
  interval_minutes: number;
  elapsed_minutes: number;
}

export function useStatusStream() {
  const [groups, setGroups] = useState<GroupStatus[]>([]);

  useEffect(() => {
    const es = new EventSource("/api/stream");
    es.onmessage = (event) => {
      setGroups(JSON.parse(event.data));
    };
    es.onerror = () => console.error("SSE connection lost");
    return () => es.close();   // cleanup on unmount
  }, []);

  return groups;
}
```

### `StatusTable.tsx` — Status Badge Colors

```typescript
const badgeColor = {
  OK:       "bg-green-100 text-green-800",
  WARNING:  "bg-yellow-100 text-yellow-800",
  ALERTING: "bg-red-100 text-red-800",
};
```

### `StatusTable.tsx` — Column Structure

 | Column | Content |
| --- | --- |
 | Keyword Group | `group.group_name` |
 | Status | Colored badge: OK / Warning / Alert |
 | Last Email | Formatted `last_seen_at` or "Never" |
 | Expected Every | `interval_minutes` min |
 | Elapsed | `elapsed_minutes` min |
 | Last Checked | Formatted `last_checked_at` |

### `HealthPanel.tsx` — Display Logic

```typescript
const activeAlerts = groups.filter(g => g.status === "ALERTING").length;
const lastCheck = groups[0]?.last_checked_at;
// Show: "Last check: 5s ago · Active alerts: 2"
```

### Vite Proxy (for local dev — avoids CORS issues)

In `vite.config.ts`, add a dev proxy so `fetch("/api/...")` from the browser is forwarded to your local FastAPI server:

```typescript
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": "http://localhost:8000",
    },
  },
});
```

### Milestone 6 💡 Tips

> **Tip:** Start with a hardcoded mock data array before connecting SSE. Verify the UI looks right first, then plug in real data.
>
> **Tip:** Use `new Date(dateString).toLocaleString()` to format ISO timestamps into readable local time without any date library.
>
> **Tip:** If Tailwind classes aren't applying, ensure your `tailwind.config.js` has `content: ["./src/**/*.{ts,tsx}"]` so Tailwind scans your React files.
>
> **Tip:** The `ConfigEditor` component is the hardest. Build it last. Start with it being read-only (`GET /api/config`), then add save functionality (`PUT /api/config`).

---

## Milestone 7 — Docker Integration (2 hours)

### Milestone 7 Goal

Package everything into a single `docker-compose up` command that starts the app, Mailpit, and Greenmail.

### Milestone 7 Todo List

- [ ] Write multi-stage `Dockerfile`
- [ ] Write `docker-compose.yml` with three services
- [ ] Add named volume for SQLite persistence
- [ ] Test `docker-compose up --build` and verify all services start
- [ ] Verify `localhost:8000` serves the React dashboard
- [ ] Verify `localhost:8025` shows Mailpit UI
- [ ] Test end-to-end: send email → see status change in dashboard

### `Dockerfile` — Multi-Stage Build

```dockerfile
# Stage 1: Build React frontend
FROM node:20-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python backend
FROM python:3.11-slim
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY config.yaml .
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN mkdir -p /app/data

EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### `docker-compose.yml`

```yaml
version: "3.9"

services:
  app:
    build: .
    ports:
      - "8000:8000"
    env_file:
      - .env
    volumes:
      - mailbox_data:/app/data
    depends_on:
      - mailpit
      - greenmail
    restart: unless-stopped

  mailpit:
    image: axllent/mailpit:v1.18
    ports:
      - "8025:8025"   # Web UI
      - "1025:1025"   # SMTP
    restart: unless-stopped

  greenmail:
    image: greenmail/standalone:2.0.1
    ports:
      - "3143:3143"   # IMAP
      - "3025:3025"   # SMTP
    environment:
      - GREENMAIL_OPTS=-Dgreenmail.setup.test.imap -Dgreenmail.users=monitor:secret@localhost
    restart: unless-stopped

volumes:
  mailbox_data:
```

### Milestone 7 💡 Tips

> **Tip:** In `config.yaml`, use Docker service names (`greenmail`, `mailpit`) as hostnames — not `localhost`. Docker Compose puts all services on the same network.
>
> **Tip:** Run `docker-compose logs -f app` to see backend logs in real time while troubleshooting.
>
> **Tip:** If you change Python code, you need to rebuild: `docker-compose up --build app`. If you only change `config.yaml`, you can restart: `docker-compose restart app`.
>
> **Tip:** To send a test email to Greenmail, use any SMTP client or Python:
>
> ```python
> import smtplib
> from email.mime.text import MIMEText
> msg = MIMEText("monthly revenue report attached")
> msg["Subject"] = "Sales Report Q1"
> msg["From"] = "reports@erp.internal"
> msg["To"] = "monitor@localhost"
> with smtplib.SMTP("localhost", 3025) as s:
>     s.sendmail(msg["From"], [msg["To"]], msg.as_string())
> ```

---

## Milestone 8 — Testing & Demo Polish (2 hours)

### Milestone 8 Goal

Verify all core scenarios work end-to-end and prepare the demo script.

### Testing Checklist

#### Backend Unit Tests (manual, in Python REPL)

- [ ] `load_config()` validates a correct `config.yaml` without error
- [ ] `load_config()` raises `ValidationError` when a required field is missing
- [ ] `compute_status()` returns `OK` when elapsed < 75% of interval
- [ ] `compute_status()` returns `WARNING` when elapsed is between 75-100%
- [ ] `compute_status()` returns `ALERTING` when elapsed > 100%
- [ ] `should_send_alert()` returns `False` when within cooldown window
- [ ] `tier1_sender_match()` correctly filters by domain
- [ ] `tier2_regex_match()` matches case-insensitively
- [ ] SQLite state survives a process restart

#### Integration Tests (manual, with Docker running)

- [ ] `curl http://localhost:8000/api/status` returns a JSON array
- [ ] `curl http://localhost:8000/api/health` returns health data
- [ ] `curl http://localhost:8000/api/alerts` returns alert history
- [ ] SSE stream at `http://localhost:8000/api/stream` sends events every 5s
- [ ] After sending a matching email → status changes to OK in dashboard
- [ ] After waiting past interval → status changes to WARNING then ALERTING
- [ ] Alert email appears in Mailpit UI at `localhost:8025`
- [ ] Cooldown prevents duplicate alerts within configured window
- [ ] `docker-compose down && docker-compose up` → state persists

#### UI Checks

- [ ] Dashboard loads without errors at `localhost:8000`
- [ ] Status badge colors update in real time (no page refresh needed)
- [ ] Alert History shows new entries after an alert fires
- [ ] HealthPanel shows correct last-check time and alert count

### Demo Run-Through

```text
Step 1: docker-compose up --build
         → Open localhost:8000 → All rows green ✓

Step 2: Set interval_minutes: 2 in config.yaml, rebuild
         → Wait 90s → Row turns YELLOW (Warning) ✓
         → Wait 30s more → Row turns RED (Alert) ✓

Step 3: Open localhost:8025 (Mailpit)
         → Show the HTML alert email that arrived ✓

Step 4: Run the send_test_email.py script
         → Within 30s, row flips back to GREEN ✓

Step 5: Open Config Editor in the UI
         → Change interval_minutes → Save → Show live reload ✓

Step 6: docker-compose down && docker-compose up
         → Show that alert history and last_seen_at survived ✓
```

---

## Common Pitfalls & Tips

### Python Async Pitfalls

 | Problem | Solution |
| --- | --- |
 | `imapclient` blocks event loop | Wrap in `run_in_executor(None, fn)` |
 | SQLite "database is locked" error | Use WAL mode; open short-lived connections |
 | Tasks silently crash | Always `await task` or check `task.exception()` |
 | Config reload causes race condition | Use `asyncio.Lock()` when replacing config |

### IMAP / Email Pitfalls

 | Problem | Solution |
| --- | --- |
 | Encoded subject not matching regex | Always `decode_header()` before regex |
 | UID search returns empty on first run | Fallback to `SEARCH UNSEEN` if no watermark |
 | Connection drops after idle timeout | Catch `IMAPClientAbortError` and reconnect |
 | Multi-part email body is None | Check `get_content_type() == "text/plain"` |

### Docker Pitfalls

 | Problem | Solution |
| --- | --- |
 | App starts before Greenmail | Add `restart: unless-stopped` and let poller retry |
 | Config file not found in container | Check `COPY config.yaml .` exists in Dockerfile |
 | SQLite file lost on restart | Use named volume, not bind mount |
 | Frontend not updating | Run `npm run build` before `docker-compose up --build` |

### General Tips for a Beginner

> **Start small:** Get one keyword group working end-to-end before adding more. It's easier to debug a simple case.
>
> **Log everything:** Add `print()` or `logger.info()` statements liberally during development. Remove noisy ones before the demo.
>
> **Use small intervals:** Set `interval_minutes: 1` during development so you don't have to wait hours to see alerts.
>
> **Commit often:** Run `git commit -m "working message"` after each milestone. You can always revert if something breaks.
>
> **Read error messages:** Python error messages tell you exactly which file and line failed. Always start debugging from the bottom of the traceback (that's where the actual error is).

---

## Demo Script

### Setup (5 minutes before presenting)

```bash
docker-compose up --build -d
# wait ~20s for services to start
open http://localhost:8000     # dashboard
open http://localhost:8025     # mailpit
```

### Live Demo Flow (10 minutes)

 | Step | Action | Expected Result |
| --- | --- | --- |
 | 1 | Show `localhost:8000` | All keyword groups show green OK badges |
 | 2 | Mention config: `interval_minutes: 2` | Explain the SLA window concept |
 | 3 | Wait ~90 seconds | Row changes to yellow WARNING badge live |
 | 4 | Wait ~30 more seconds | Row changes to red ALERTING badge |
 | 5 | Switch to `localhost:8025` | Show HTML alert email in Mailpit inbox |
 | 6 | Run `python send_test_email.py` | Explain: simulates expected email arriving |
 | 7 | Switch back to dashboard | Row flips to green OK badge within 30s |
 | 8 | Click Config Editor | Show `interval_minutes` field, change it, save |
 | 9 | Show hot reload log | Explain: no restart needed |
 | 10 | `docker-compose down && up` | Show state persists — last_seen_at still there |

### `send_test_email.py` (put in project root)

```python
import smtplib, sys
from email.mime.text import MIMEText

group = sys.argv[1] if len(sys.argv) > 1 else "Monthly Sales Report"

msg = MIMEText(f"Here is the {group.lower()} data for this period.")
msg["Subject"] = group
msg["From"] = "reports@erp.internal"
msg["To"] = "monitor@localhost"

with smtplib.SMTP("localhost", 3025) as s:
    s.sendmail(msg["From"], [msg["To"]], msg.as_string())

print(f"Test email sent for group: {group}")
```

Usage:

```bash
python send_test_email.py "Monthly Sales Report"
```

---

## Key Technical Decisions Summary

 | Concern | Choice | Reason |
| --- | --- | --- |
 | IMAP library | `imapclient` | Clean API, UID tracking, battle-tested |
 | Persistence | SQLite WAL | Zero extra infrastructure; survives restarts |
 | Async runtime | `asyncio` | Non-blocking I/O; one task per mailbox |
 | Matching | 3-tier pipeline | Fast deterministic path + optional LLM fallback |
 | Alert delivery | `smtplib` + Mailpit | 100% offline demo; visual proof in browser |
 | Real-time UI | SSE + EventSource | Simpler than WebSocket; no extra library |
 | Config | YAML + `.env` | Operator-friendly; secrets not in version control |
 | Deployment | Docker Compose | One command; portable; reproducible |

---
