<div align="center">
  <img src="assets/banner.svg" width="100%" alt="Aegis Incident Response Banner"/>

<br/>

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=22&pause=1000&color=8B5CF6&center=true&vCenter=true&width=700&height=44&lines=5%20Agents%3A%20Orchestrate%20-%3E%20Plan%20-%3E%20Approve%20-%3E%20Execute%20-%3E%20Validate;Dry-Run%20Safe%20by%20Default%20%C2%B7%20Persistent%20SQLAlchemy%20%2B%20Audit%20Trail;FastAPI%20%2B%20Prometheus%20%2Fmetrics%20%2B%20117%20Tests%20%2B%20Non-Root%20Docker" alt="Aegis Incident Response Typing Animation"/>

  <br/>

  [![CI](https://github.com/jadhav-prathamesh/aegis-incident-response/actions/workflows/ci.yml/badge.svg?style=for-the-badge)](https://github.com/jadhav-prathamesh/aegis-incident-response/actions/workflows/ci.yml)
  [![Tests](https://img.shields.io/badge/tests-117%20passing-10b981?style=for-the-badge&logo=pytest&logoColor=white)](tests/)
  [![Explore the diagram](https://img.shields.io/badge/Explore%20the%20diagram-GitDiagram-6d28d9?style=for-the-badge&logo=mermaid&logoColor=white)](https://gitdiagram.com/jadhav-prathamesh/aegis-incident-response)
  [![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](pyproject.toml)
  [![License](https://img.shields.io/badge/license-Apache%202.0-f59e0b?style=for-the-badge)](LICENSE)

  <p><em>An incident-response platform built around FastAPI, LangGraph, persistent SQLAlchemy storage, approval-gated safe automation, Prometheus metrics, and webhook integrations.</em></p>

  <p>
    <a href="#-architecture"><strong>Architecture</strong></a> ·
    <a href="#-what-works-out-of-the-box-vs-external-setup"><strong>Scope & Status</strong></a> ·
    <a href="#-quick-start"><strong>Quick Start</strong></a> ·
    <a href="#-api-overview"><strong>API</strong></a> ·
    <a href="#-configuration"><strong>Config</strong></a> ·
    <a href="#-running-tests"><strong>Tests</strong></a>
  </p>
</div>

---

## 🎯 The Problem

During production incidents, engineers bounce between alerts, runbooks, logs, approval chats, and ticket updates. **Aegis** brings those steps into one auditable API and dashboard with **safe defaults** — dry-run execution enabled by default, human approval gates (`PENDING` by default), strict input validation, and full append-only audit trails.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    classDef trigger fill:#334155,stroke:#94a3b8,color:#ffffff,stroke-width:1.5px
    classDef api fill:#1d4ed8,stroke:#93c5fd,color:#ffffff,stroke-width:1.8px
    classDef brain fill:#6d28d9,stroke:#c4b5fd,color:#ffffff,stroke-width:1.8px
    classDef safe fill:#b45309,stroke:#fcd34d,color:#ffffff,stroke-width:1.8px
    classDef store fill:#0f766e,stroke:#5eead4,color:#ffffff,stroke-width:1.5px

    PD["PagerDuty Webhook<br/>(HMAC verified)"]:::trigger
    SL["Slack Slash Cmds<br/>(HMAC + 5m replay)"]:::trigger
    UI["Streamlit Dashboard<br/>(REST API Client)"]:::trigger

    API["FastAPI Backend<br/>Auth + /metrics + /health + /ready"]:::api
    WF["Workflow Runner<br/>Orch → Plan → Policy →<br/>Approval → Exec → Obs → Val"]:::brain
    DISP["Safe Action Dispatcher<br/>dry_run=True default<br/>allowlist validation"]:::safe
    DB[("SQLAlchemy DB<br/>SQLite default<br/>PostgreSQL ready")]:::store
    KB["KB & Similarity<br/>Chroma / pgvector<br/>or blake2b fallback"]:::store
    PROM["Prometheus<br/>scrapes /metrics"]:::trigger

    PD --> API
    SL --> API
    UI --> API
    API --> WF
    WF --> DISP
    WF <--> KB
    API <--> DB
    WF <--> DB
    PROM -->|GET /metrics| API
```

---

## ✅ What Works Out-of-the-Box vs. External Setup

| Capability | Status | Details |
|------------|--------|---------|
| **Persistent Incidents, Approvals, Workflows & Audit Trail** | ✅ Implemented & tested | SQLAlchemy 2.0 ORM defaulting to local SQLite (`data/aegis.db`); zero external DB needed. |
| **Safe Dry-Run Default & Input Validation** | ✅ Implemented & tested | `SELF_HEALING_DRY_RUN=true` default; strict IP/hostname/K8s/log-path validation; `CUSTOM_SCRIPT` disabled unless opted in. |
| **Human Approval Gates** | ✅ Implemented & tested | Defaults to `PENDING` (never silently auto-approved unless explicitly overridden in dev). |
| **End-to-End Multi-Agent Workflow Runner** | ✅ Implemented & tested | `POST /api/v1/incidents/{id}/run-workflow` executes Orchestrator → Planner (real policy check) → Approval Gate → Executor → Observer (real log regex scan) → Validator (real SLA/doc compliance). |
| **Prometheus Metrics & Health Probes** | ✅ Implemented & tested | `GET /metrics` (`prometheus_client`), `/health`, and `/ready` (real DB `SELECT 1` check returning `503` if down). |
| **API-Key Auth Middleware** | ✅ Implemented & tested | Constant-time `X-API-Key` / `Bearer` verification; enforced when `SECURITY_API_KEY` is set or fail-closed outside `development`. |
| **Streamlit Dashboard ↔ REST API** | ✅ Implemented & tested | Uses `AegisAPIClient` (`httpx`) when `API_URL` is configured (Compose-ready), or shared local SQLAlchemy DB standalone. |
| **PagerDuty Webhook (`#1`)** | ✅ Implemented & tested | `POST /api/v1/integrations/pagerduty/webhook` with HMAC-SHA256 verification and lifecycle mapping (`triggered`/`acknowledged`/`resolved`). |
| **Slack Slash Commands (`#3`)** | ✅ Handler implemented | `POST /api/v1/integrations/slack/commands` (`/aegis status|summarize|approve`) with `X-Slack-Signature` & 5-min replay check. Live Slack app install/outbound bot requires user tokens. |
| **Non-Root Hardened Docker + CI Smoke** | ✅ Verified in CI | `python:3.12-slim`, pinned `requirements-docker.txt`, `USER appuser`, stdlib `urllib` healthcheck; GitHub Actions builds image and probes `/health`, `/ready`, `/metrics`. |
| **External Infra (Optional)** | ⚙️ Bring your own | Live LLM key (`LLM_API_KEY`), PostgreSQL (`DB_DRIVER=postgresql+asyncpg`), Redis, ChromaDB, live `kubectl`/cloud SDK/ServiceNow actions (some tool wrappers remain stubs). |

---

## ⚡ Quick Start

```bash
git clone https://github.com/jadhav-prathamesh/aegis-incident-response.git
cd aegis-incident-response

python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

pip install -e ".[dev]"
cp .env.example .env

# 1. Start the API server (creates data/aegis.db automatically)
python -m src.main
# API docs:    http://127.0.0.1:8000/docs
# Readiness:   http://127.0.0.1:8000/ready
# Prometheus:  http://127.0.0.1:8000/metrics

# 2. In a second terminal, start the Streamlit dashboard connected to the API
API_URL=http://127.0.0.1:8000 streamlit run src/dashboard/app.py
```

### Run with Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

---

## 🔌 API Overview

| Method & Path | Auth | Description |
|---------------|------|-------------|
| `GET /health` | Open | Liveness probe |
| `GET /ready` | Open | Readiness probe (pings DB; `503` if unreachable) |
| `GET /metrics` | Open | Prometheus exposition metrics (`aegis_*`) |
| `GET /info` | Open | Version, environment, and `dry_run_default` |
| `GET/POST /api/v1/incidents` | API Key* | List or create persistent incidents |
| `GET/PATCH /api/v1/incidents/{id}` | API Key* | Fetch or update an incident |
| `POST /api/v1/incidents/{id}/run-workflow` | API Key* | Run full multi-agent workflow (dry-run safe) |
| `GET /api/v1/incidents/{id}/workflows` | API Key* | List persisted workflow runs |
| `GET /api/v1/incidents/{id}/audit` | API Key* | Read append-only audit trail |
| `GET /api/v1/approvals/pending` | API Key* | List pending approvals |
| `POST /api/v1/approvals/{id}/approve|reject` | API Key* | Approve or reject a pending action |
| `POST /api/v1/monitoring/logs` | API Key* | Scan supplied `log_lines` for error/OOM/timeout patterns |
| `POST /api/v1/validation/compliance` | API Key* | Real doc, execution-ID, and severity SLA check |
| `POST /api/v1/integrations/pagerduty/webhook` | HMAC | PagerDuty v3 webhook ingestion (`#1`) |
| `POST /api/v1/integrations/slack/commands` | HMAC | Slack `/aegis` slash command handler (`#3`) |

<sub>*API key (`X-API-Key` or `Authorization: Bearer <key>`) is required whenever `SECURITY_API_KEY` is set, and fails closed (`503`) in non-`development` environments if unset.</sub>

---

## ⚙️ Configuration

All settings match `src/core/config.py` and `.env.example`:

| Variable | Default | Purpose |
|----------|---------|---------|
| `ENVIRONMENT` | `development` | `development`, `staging`, or `production` |
| `API_URL` | `""` | Dashboard backend URL (e.g. `http://api:8000`) |
| `DB_DRIVER` | `sqlite+aiosqlite` | Switch to `postgresql+asyncpg` for Postgres |
| `DB_URL` | `None` | Full SQLAlchemy async URL override |
| `DB_SQLITE_PATH` | `data/aegis.db` | Local SQLite database path |
| `SECURITY_API_KEY` | `""` | Shared key enabling auth on `/api/v1/*` |
| `SELF_HEALING_DRY_RUN` | `true` | Simulate remediation actions by default |
| `SELF_HEALING_APPROVAL_REQUIRED` | `true` | Keep risky actions in `PENDING` until approved |
| `SELF_HEALING_ALLOW_CUSTOM_SCRIPTS` | `false` | Block arbitrary shell scripts by default |
| `VECTOR_DB_EMBEDDING_DIMENSION` | `1536` | Matches `text-embedding-3-small` |
| `LLM_API_KEY` | `""` | Optional; blank uses deterministic offline fallbacks |
| `INTEGRATION_PAGERDUTY_SECRET` | `""` | Optional HMAC-SHA256 webhook verification secret |
| `INTEGRATION_SLACK_SIGNING_SECRET` | `""` | Optional Slack signing secret (5-min replay window) |

---

## 🧪 Running Tests

```bash
pip install -e ".[dev]"
python -m pytest tests/ -v
```

CI runs `ruff check`, the full **117-test** pytest suite (`tests/conftest.py` isolates all DB tests onto a temp SQLite file), **and** a real `docker-smoke` job that builds `Dockerfile`, verifies non-root UID, and probes `/health`, `/ready`, and `/metrics`.

---

## 📁 Project Structure

```text
aegis-incident-response/
├── config/prometheus.yml          # Scrapes api:8000/metrics
├── src/
│   ├── agents/                    # Orchestrator, Planner (policy), Executor, Observer, Validator
│   ├── api/
│   │   ├── app.py                 # FastAPI app, lifespan init_db, auth, /metrics
│   │   └── routes/                # health, incidents, agents, approvals, monitoring, validation, integrations
│   ├── core/                      # config, database, db_models, auth, audit, metrics, workflow, action_dispatcher
│   ├── dashboard/                 # Streamlit UI + AegisAPIClient (httpx)
│   └── main.py                    # Server entry point (+ Windows uuid_utils info log)
├── tests/                         # 117 offline pytest tests (+3 subtests)
├── Dockerfile                     # Non-root python:3.12-slim + pinned deps + urllib healthcheck
├── docker-compose.yml             # Full local stack (api, dashboard, postgres, redis, chroma, prometheus, grafana)
└── requirements-docker.txt        # Pinned container dependencies
```

---

## ⚠️ Known Limitations

- Cloud provider (`cloud_action`), Kubernetes (`kubernetes_action`), and ServiceNow (`servicenow_action`) tool wrappers inside `ExecutorAgent` are still placeholders; `action_dispatcher.py` validates inputs strictly and runs in `dry_run=True` by default.
- Outbound Slack bot messaging (Issue `#3`) requires user-provided Slack workspace tokens and hosting.
- `LLM_API_KEY` defaults to empty, so the workflow runner uses deterministic offline routing, runbook search, and hashed `blake2b` embeddings until a live provider key is configured.

---

## 👤 Author

**Prathamesh Jadhav** — Systems Engineer & ML/DevOps Builder  
[GitHub](https://github.com/jadhav-prathamesh) · [LinkedIn](https://www.linkedin.com/in/prathmesh--jadhav) · Apache-2.0 License
