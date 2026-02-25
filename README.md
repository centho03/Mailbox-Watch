# 📬 Mailbox Watch

Automated, reliable, and real-time. Mailbox Watch is a resilient monitoring and filtering system designed to observe shared mailboxes, parse emails through an intelligent 3-tier pipeline, track SLAs, suppress duplicate alerting noise, and surface live operational status to an operations team via a React dashboard.

---

## 🚀 Key Features

* **Multi-Mailbox Async Polling:** Uses `imapclient` and UID watermarks to fetch only unseen emails efficiently.
* **Highly Resilient:** Built-in connection lifecycle management with exponential backoff for IMAP/network instability.
* **Intelligent 3-Tier Hybrid Filtering Engine:**
  * **Tier 1 (Speed):** Native IMAP `SEARCH FROM` for fast sender/domain gating.
  * **Tier 2 (Precision):** Lightning-fast, hardcoded regex matching against decoded subjects and bodies.
  * **Tier 3 (AI Fallback - Optional):** Semantic matching using `GPT-4o-mini` on text snippets for ambiguous scenarios.
* **State & Alert Management:** Tracks SLA windows internally using a crash-safe SQLite WAL state store.
* **Alert Fatigue Protection:** Employs smart duplicate alert suppression with custom cooldown periods.
* **Real-Time Dashboard Context:** Pushes state changes (Green/Yellow/Red statuses) from the Python backend to the React dashboard instantly using Server-Sent Events (SSE) via FastAPI.

---

## 🏗 Architecture Summary

```text
[Greenmail IMAP]  ←──  [Poller + Matcher]  ──→  [SQLite WAL]  ──→  [FastAPI REST/SSE]  ──→  [React Dashboard]
                              ↓                                              ↓
                    Tier 1: Sender filter                         [Mailpit SMTP catch-all]
                    Tier 2: Regex match
                    Tier 3: LLM (GPT-4o-mini, optional)
```

The system employs a single Docker Compose environment containing the `app` container, `mailpit`, and `greenmail`. It operates as a single Python monolith process where React is built statically and served by FastAPI.

For a comprehensive visual flowchart of the system trigger, filtering pipeline, and alerting phases, see [WORKFLOW_DIAGRAM.md](./WORKFLOW_DIAGRAM.md).

---

## 🛠 Tech Stack

**Backend System**

* **Core:** Python 3.10+, `asyncio`
* **API & Streaming:** FastAPI (`EventSource` SSE)
* **Email Processing:** `imapclient`, `email.header`
* **Configuration Management:** Pydantic v2, YAML (`config.yaml`)
* **Data Persistence:** SQLite (WAL mode)
* **Alert Dispatching:** `smtplib`

**Frontend Interface**

* **Framework:** React / Vite
* **Core Components:** `StatusTable`, `HealthPanel`, `AlertHistory`, `ConfigEditor`
* **Communication:** Native `EventSource` hook (`useStatusStream`)

**Infrastructure & Deployment**

* **Containerization:** Docker & Docker Compose (Multi-stage builds)
* **Development Utilities:** Mailpit (SMTP Catch-all for UI viewing), Greenmail (Mock IMAP/SMTP server)

---

## ⚙️ Quick Start (Docker Environment)

To spin up the entire application stack including mock mail servers locally:

1. **Clone the repository:**

    ```bash
    git clone https://github.com/jukkamaa/Mailbox-Watch.git
    cd Mailbox-Watch
    ```

2. **Environment Variables:**
    Copy the `.env.example` file and configure any necessary secrets:

    ```bash
    cp .env.example .env
    ```

3. **Start Services:**
    Run Docker Compose to build and start the application container alongside `mailpit` and `greenmail`.

    ```bash
    docker-compose up --build
    ```

4. **Access the Applications:**
    * **React Dashboard:** `http://localhost:8000` (Served natively through static files on FastAPI port)
    * **Mailpit SMTP UI:** `http://localhost:8025`
    * **FastAPI Swagger Docs:** `http://localhost:8000/docs`

---

## 🔧 Configuration Details

Configuration is driven both by environment variables and a live-reloadable `config.yaml` file.

Operators can configure target mailboxes, define group SLAs (`interval_minutes`), modify cooldown periods (`alert_cooldown_minutes`), and toggle `matching_mode` (`keyword`, `semantic`, or `hybrid`) remotely through the UI's ConfigEditor without needing to restart the Docker container.

Example `config.yaml` snippet:

```yaml
mailboxes:
  - host: localhost
    port: 3143
    tls: false
    username: monitor@localhost

keyword_groups:
  - name: "Monthly Sales Report"
    sender_filter: "reports@erp.internal"
    keywords: ["sales report", "monthly revenue"]
    matching_mode: hybrid
    interval_minutes: 60
    alert_cooldown_minutes: 30
```

---

## 📂 Project Structure

```text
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
├── config.yaml          ← Live reloadable config
├── .env.example
├── Dockerfile           ← Multi-stage build
├── docker-compose.yml
├── README.md
└── WORKFLOW_DIAGRAM.md  ← System workflow diagram
```
