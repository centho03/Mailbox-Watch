# 📬 Mailbox Watch

[![Tests](https://github.com/centho03/Mailbox-Watch/actions/workflows/tests.yml/badge.svg)](https://github.com/centho03/Mailbox-Watch/actions/workflows/tests.yml)

**Get alerted when an important email *doesn't* arrive.** Many businesses rely on scheduled emails such as reports, backup logs and exports. When one goes missing, nobody notices until something breaks. Mailbox Watch checks your mailboxes, tracks when each expected email last arrived, and alerts you when one is late.

![Mailbox Watch dashboard with sample data: two connected mailboxes, and three expected emails showing OK, warning and alerting](docs/images/dashboard.png)

## 👥 About this project

Built as a team for the Mailbox Watch hackathon challenge by Istekki in February 2026. The original repository is [jukkamaa/Mailbox-Watch](https://github.com/jukkamaa/Mailbox-Watch).

* **Innocent** ([@centho03](https://github.com/centho03)): project plan, architecture and technology choices; designed and built the modern glass-style redesign of the dashboard
* **Jukka Maaninka** ([@jukkamaa](https://github.com/jukkamaa)): backend, first version of the dashboard, and Docker setup
* **Sur**: README and workflow diagram

Some of the team's work, including the dashboard redesign, was committed from Jukka's account, so the commit history doesn't show every contribution.

This fork continues the project after the hackathon. It adds:

* Alerts that keep working when a mailbox is unreachable, and health status for each mailbox
* Encrypted alert emails, expiring login tokens and passwords kept out of the config file
* Regular expression patterns, AI-only matching and alert reminders
* Checks that stop an invalid config from replacing a working one
* An automated test suite that runs on every push

---

## 🚀 Key Features

* **Multi-Mailbox Async Polling:** Uses `imapclient` to fetch only unseen emails efficiently.
* **Highly Resilient:** Built-in connection lifecycle management with exponential backoff for IMAP/network instability.
* **Intelligent 3-Tier Hybrid Filtering Engine:**
  * **Tier 1 (Speed):** Native IMAP `SEARCH FROM` for fast sender/domain gating.
  * **Tier 2 (Precision):** Lightning-fast regex matching of your configured keywords against decoded subjects and bodies.
  * **Tier 3 (AI Fallback - Optional):** Semantic matching using `GPT-4o-mini` on text snippets for ambiguous scenarios. Needs `LLM_ENABLED=true` and an `OPENAI_API_KEY` in `.env`.
* **State & Alert Management:** Tracks SLA windows internally using a crash-safe SQLite WAL state store.
* **Alert Fatigue Protection:** Sends one alert per missed email, with optional reminders after a custom cooldown period.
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

For a comprehensive visual flowchart of the system trigger, filtering pipeline, and alerting phases, see [WORKFLOW_DIAGRAM.md](docs/WORKFLOW_DIAGRAM.md).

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
    git clone https://github.com/centho03/Mailbox-Watch.git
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

### Try the guided demo

This walks through an email arriving, one going missing, the alert, and the recovery in about 75 seconds:

```bash
docker compose -f docker-compose.yml -f docker-compose.demo.yml up --build
python demo_presentation.py a   # in a second terminal; needs: pip install requests
```

---

## 🔧 Configuration Details

Configuration is driven both by environment variables and a live-reloadable `config.yaml` file.

Operators can configure target mailboxes, define group SLAs (`interval_minutes`), set how often to send reminders while an email is still missing (`alert_cooldown_minutes`; leave it out to alert only once), and toggle `matching_mode` (`keyword`, `semantic`, or `hybrid`) remotely through the UI's ConfigEditor without needing to restart the Docker container.

Example `config.yaml` snippet:

```yaml
mailboxes:
  - id: main
    host: greenmail
    port: 3143
    tls: false
    username: monitor
    password_env: IMAP_PASSWORD   # variable name in .env

keyword_groups:
  - name: "Monthly Sales Report"
    mailbox_id: main
    sender_filter: "reports@erp.internal"
    keywords: ["sales report", "monthly revenue"]   # exact words or phrases
    patterns: ['report-\d+']                        # optional regular expressions
    matching_mode: hybrid
    interval_minutes: 60
    alert_cooldown_minutes: 30

alerting:
  smtp_host: mailpit
  smtp_port: 1025
  from_addr: alerts@mailbox-watch
  to_addrs:
    - ops@company.com
  # For a real mail server (the password is read from .env):
  # smtp_security: starttls        # none | starttls | tls
  # smtp_username: alerts@company.com
  # smtp_password_env: SMTP_PASSWORD
```

Changes saved in the UI are written to `config.yaml` in the project folder, so they survive container rebuilds.

---

## 🧪 Tests

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest
```

---

## 🚧 Known limitations

* **Mailbox sign-in is password-only.** Microsoft 365 needs OAuth to read mail over IMAP, which isn't supported yet.
* **Tested against a local mail server (Greenmail) only**, not a real provider or an encrypted IMAP connection.
* **AI matching was tested with a stand-in server**, not the real OpenAI API. If the AI service is down, the email counts as not matching.
* **Login attempts aren't limited**, so keep the app on a trusted network and use a long admin password.
* **During a long outage, checks slow down** to about one every five minutes, so alerts can be that late.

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
│       ├── auth.py      ← POST /api/login
│       └── config_api.py ← GET /api/config, PUT /api/config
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
├── tests/               ← Automated tests (pytest)
├── docs/                ← Documentation, workflow diagram and original planning notes
├── demo_presentation.py ← Guided demo of the full alert cycle
└── README.md
```
