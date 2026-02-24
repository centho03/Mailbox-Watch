# Mailbox Watch — Implementation Plan

**Stack:** FastAPI · React/Vite · SQLite · imapclient · Docker Compose · Mailpit · Greenmail

---

## System Architecture

```mermaid
graph TD
    subgraph Docker Compose
        GM[Greenmail\nIMAP :3143 / SMTP :3025]
        MP[Mailpit\nSMTP :1025 / UI :8025]

        subgraph app container :8000
            subgraph Python Backend
                CFG[config.yaml + .env\nPydantic Validator]
                POL[Poller\nasyncio task per mailbox]
                T1[Tier 1\nSender Filter\nIMAP SEARCH FROM]
                T2[Tier 2\nRegex Matcher\ndecode_header]
                T3[Tier 3 optional\nLLM GPT-4o-mini\nif no regex match]
                ALT[Alerter\nState Machine\nCLEAR / ALERTING]
                API[FastAPI\nREST + SSE /api/stream]
                DB[(SQLite WAL\nkeyword_state\nalert_history\nsystem_health)]
            end

            subgraph React Frontend
                ST[StatusTable\nOK / Warning / Alert]
                HP[HealthPanel\nlast check · active alerts]
                AH[AlertHistory\nscrollable log]
                CE[ConfigEditor\nlive config reload]
                SSE[useStatusStream\nEventSource hook]
            end
        end
    end

    OPS[Ops Team\nEmail Client]

    GM -->|IMAP4 SSL| POL
    CFG --> POL
    POL --> T1 --> T2 --> T3
    T2 -->|match| ALT
    T3 -->|match| ALT
    ALT -->|write state| DB
    ALT -->|smtplib HTML email| MP
    MP -->|delivers| OPS
    DB -->|read| API
    API -->|SSE JSON stream| SSE
    SSE --> ST
    SSE --> HP
    SSE --> AH
    CE -->|PUT /api/config| API
    API -->|hot reload| POL
```

---

## Architecture Summary

```
[Greenmail IMAP]  ←──  [Poller + Matcher]  ──→  [SQLite WAL]  ──→  [FastAPI REST/SSE]  ──→  [React Dashboard]
                              ↓                                              ↓
                    Tier 1: Sender filter                         [Mailpit SMTP catch-all]
                    Tier 2: Regex match
                    Tier 3: LLM (GPT-4o-mini, optional)
```

Single Docker Compose: `app` + `mailpit` + `greenmail`. One Python process (monolith). React built into FastAPI static files.

---

## Work Breakdown — 4 Parallel Tracks

**Track 1 — Config + State (Python Dev 1) | ~2h**
- Pydantic v2 config models loaded from `config.yaml` + `.env` secrets
- SQLite `StateStore` with WAL mode: tables for `keyword_state`, `alert_history`, `system_health`
- Config hot-reload endpoint (`PUT /api/config`)

**Track 2 — Poller + Matcher (Python Dev 1+2) | ~3h**
- One `asyncio` task per mailbox, `while True` loop with `asyncio.sleep`
- `imapclient` IMAP4_SSL, UID watermarking (store last processed UID per mailbox)
- Reconnect with exponential backoff on disconnect
- **Tier 1:** IMAP `SEARCH FROM` sender filter
- **Tier 2:** Regex match on decoded subject + body (`email.header.decode_header`)
- **Tier 3:** GPT-4o-mini call if `LLM_ENABLED=true` and Tier 2 has no match

**Track 3 — Alerter + API (Python Dev 2) | ~2h**
- Alert state machine: `CLEAR → ALERTING` on window exceeded, back to `CLEAR` on match
- Dedup via `last_alert_sent_at` + `alert_cooldown_minutes`
- `smtplib` HTML alert email → Mailpit
- REST endpoints: `GET /api/status`, `GET /api/health`, `GET /api/alerts`, SSE `/api/stream`

**Track 4 — React UI (Frontend Dev) | ~4h**
- `StatusTable` — keyword group rows, color-coded OK / Warning / Alert badges
- `HealthPanel` — last check time, active alert count
- `AlertHistory` — scrollable log with timestamps
- `ConfigEditor` — form driven by `GET /api/config`, saved via `PUT /api/config`
- `useStatusStream` hook — `EventSource` on `/api/stream` for real-time updates

**Track 5 — Docker + Integration (any) | ~2h**
- Multi-stage `Dockerfile`: stage 1 builds React → stage 2 Python serves static build
- `docker-compose.yml`: `app` (8000), `mailpit` (8025/1025), `greenmail` (3143/3025)
- Named volume `mailbox_data:/app/data` for SQLite persistence
- `.env.example` and documented `config.yaml`

---

## Project Structure

```
mailbox-watch/
├── backend/
│   ├── main.py          ← FastAPI app + lifespan startup/shutdown
│   ├── poller.py        ← asyncio polling loop per mailbox
│   ├── matcher.py       ← Tier 1/2/3 matching pipeline
│   ├── alerter.py       ← state machine + smtplib dispatch
│   ├── state.py         ← SQLiteStateStore (WAL mode)
│   ├── config.py        ← Pydantic models + YAML/env loader
│   └── api/
│       ├── status.py    ← GET /api/status, GET /api/health, SSE /api/stream
│       ├── alerts.py    ← GET /api/alerts
│       └── config.py    ← GET /api/config, PUT /api/config
├── frontend/
│   └── src/
│       ├── components/
│       │   ├── StatusTable.tsx
│       │   ├── HealthPanel.tsx
│       │   ├── AlertHistory.tsx
│       │   └── ConfigEditor.tsx
│       └── hooks/useStatusStream.ts
├── config.yaml
├── .env.example
├── Dockerfile           ← multi-stage
└── docker-compose.yml
```

---

## config.yaml Shape

```yaml
mailboxes:
  - host: localhost
    port: 3143
    tls: false
    username: monitor@localhost
    password_env: IMAP_PASSWORD

keyword_groups:
  - name: "Monthly Sales Report"
    sender_filter: "reports@erp.internal"
    keywords: ["sales report", "monthly revenue"]
    matching_mode: hybrid        # keyword | semantic | hybrid
    interval_minutes: 60
    alert_cooldown_minutes: 30

alerting:
  smtp_host: localhost
  smtp_port: 1025
  from: alerts@mailbox-watch
  to: [ops@company.com]
```

---

## Demo Script (for the pitch)

1. `docker-compose up` → open `localhost:8000` — all rows green
2. Wait past interval → row turns **Warning** then **Alert**
3. Open `localhost:8025` (Mailpit) → show alert email received
4. Send a test email to Greenmail → row flips back to **OK**
5. Open Config Editor → change interval → save → show live reload
6. `docker-compose down && up` → show state survived restart

---

## Timeline

| Time | Milestone |
|---|---|
| +0h | Repo structure, `config.yaml`, Pydantic models, SQLite schema |
| +2h | Poller + Tier 1/2 matcher working against Greenmail |
| +4h | Alerter + all API endpoints + SSE stream working |
| +6h | React dashboard live with real data |
| +8h | Config editor working, Docker Compose fully integrated |
| +9h | Tier 3 LLM added as toggle, end-to-end demo rehearsed |
| +10h | README cleanup, repo pushed by 13:00 Day 2 |

---

## Key Technical Decisions

| Concern | Choice | Reason |
|---|---|---|
| IMAP library | `imapclient` | UID tracking, Pythonic API, IDLE-ready |
| State | SQLite WAL | Zero infra, crash-safe, queryable |
| Matching | 3-tier pipeline | Deterministic fast path + LLM fallback |
| Alerts | `smtplib` + Mailpit | Fully offline demo, visual confirmation |
| Real-time UI | FastAPI SSE + EventSource | No WebSocket complexity, no JS library |
| Config | YAML + `.env` secrets | Operator-friendly, version-control safe |
| Deployment | Docker Compose | Single command, reproducible, portable |
