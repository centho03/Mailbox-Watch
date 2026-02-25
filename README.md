# Mailbox-Watch
Reliable Email Monitoring & Alerting

Mailbox-Watch polls one or more IMAP inboxes on a configurable schedule, matches incoming emails against keyword groups, and sends HTML alert emails when an expected email hasn't arrived within its SLA window.

---

## Quick Start (Docker)

```bash
# 1. Clone and enter the project
git clone <repo-url> && cd Mailbox-Watch

# 2. Create .env with your IMAP password
echo "IMAP_PASSWORD=secret" > .env

# 3. Start the full stack (app + Mailpit + Greenmail)
docker compose up --build -d

# 4. Open the dashboard
xdg-open http://localhost:8000   # or visit manually
```

Services:

| Service  | URL                        | Purpose                        |
|----------|----------------------------|--------------------------------|
| Dashboard | http://localhost:8000     | React monitoring UI            |
| Mailpit   | http://localhost:8025     | Catch-all SMTP (view alerts)  |
| Greenmail | localhost:3143 (IMAP)     | Test IMAP server               |

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│  Docker Compose                                 │
│                                                 │
│  ┌──────────────────────────────────────────┐  │
│  │  app (FastAPI + React)  :8000            │  │
│  │   ├── IMAPPoller (per mailbox)           │  │
│  │   ├── Alerter loop (30s)                 │  │
│  │   └── API: /api/status /api/health       │  │
│  │           /api/alerts  /api/stream (SSE) │  │
│  └──────────────────────────────────────────┘  │
│                                                 │
│  ┌─────────────┐    ┌─────────────────────┐    │
│  │  Greenmail  │    │  Mailpit            │    │
│  │  :3143 IMAP │    │  :8025 UI / :1025   │    │
│  │  :3025 SMTP │    │  SMTP (alert sink)  │    │
│  └─────────────┘    └─────────────────────┘    │
│                                                 │
│  Volume: mailbox_data → /app/data/mailbox.db   │
└─────────────────────────────────────────────────┘
```

---

## Demo Script

### Step 1: Show the dashboard (all groups alerting on first run)
```
http://localhost:8000
```

### Step 2: Inject a matching email → watch row turn green
```bash
python send_test_email.py "Daily Backup Confirmation"
python send_test_email.py "Monthly Sales Report"
# Wait ~30s — both rows flip to OK
```

### Step 3: Check alert emails in Mailpit
```
http://localhost:8025
```

### Step 4: Demonstrate live config reload (UI)
- Go to **Config** tab in the dashboard
- Click **Edit**, change `interval_minutes`, click **Save & Reload**
- No container restart needed

### Step 5: Show state persistence
```bash
docker compose restart app
# Refresh dashboard — last_seen_at and alert history survive
```

---

## Configuration (`config.yaml`)

```yaml
mailboxes:
  - id: main
    host: greenmail          # Docker service name
    port: 3143
    tls: false
    username: monitor
    password_env: IMAP_PASSWORD

keyword_groups:
  - name: "Daily Backup Confirmation"
    mailbox_id: main
    sender_filter: "backup@systems.internal"
    keywords: ["backup completed", "backup successful"]
    matching_mode: keyword
    interval_minutes: 3
    alert_cooldown_minutes: 2

alerting:
  smtp_host: mailpit
  smtp_port: 1025
  from_addr: "mailbox-watch@monitor.internal"
  to_addrs: ["oncall@example.com"]

polling_interval_seconds: 30
```

---

## Running Tests

```bash
source venv/bin/activate

# Unit + integration tests (no live services needed)
python -m pytest test_milestone1.py test_milestone3.py test_milestone4.py test_milestone5.py -v -k "not live"

# Live tests (requires Docker stack running + IMAP_PASSWORD set)
IMAP_PASSWORD=secret python -m pytest test_milestone4.py::test_live_alert_email_reaches_mailpit test_milestone5.py::test_status_computes_status_live -v

# All M2 live IMAP tests
IMAP_PASSWORD=secret python -m pytest test_milestone2.py -v
```

**Test coverage:** 71 tests across M1–M5 (config, state, poller, matcher, alerter, API).

---

## Project Structure

```
Mailbox-Watch/
├── backend/
│   ├── main.py          # FastAPI app + lifespan (poller tasks, alerter loop)
│   ├── config.py        # Pydantic v2 config models
│   ├── state.py         # SQLite WAL state store (aiosqlite)
│   ├── poller.py        # IMAP polling loop (per mailbox)
│   ├── matcher.py       # 3-tier email matcher (sender → keywords → LLM)
│   ├── alerter.py       # State machine + HTML alert emails
│   └── api/
│       ├── status.py    # GET /api/status, /api/health, /api/stream (SSE)
│       ├── alerts.py    # GET /api/alerts
│       └── config_api.py # GET/PUT /api/config (hot reload)
├── frontend/            # React 18 + TypeScript + Vite + Tailwind CSS
├── Dockerfile           # Multi-stage: node:20-alpine → python:3.11-slim
├── docker-compose.yml   # app + mailpit + greenmail
├── config.yaml          # Monitoring rules (edit without rebuild)
├── send_test_email.py   # Injects a test email via SMTP for demo/testing
└── pytest.ini           # asyncio_mode = auto
```

---

## Key Design Decisions

| Decision | Rationale |
|---|---|
| Fresh IMAP connection per poll | Avoids stale-connection errors with servers that drop idle TCP (e.g. Greenmail) |
| SQLite + WAL | Lightweight, zero-dependencies, survives restarts |
| UID watermark | Never re-processes old emails after restart |
| SSE for dashboard | No WebSocket complexity; native browser support |
| Hot config reload | Change `interval_minutes` without restarting containers |
| Named Docker volume | SQLite DB survives `docker compose down` |
