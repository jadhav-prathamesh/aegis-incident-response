<div align="center">
  <img src="assets/banner.svg" width="100%" alt="Aegis Incident Response Banner"/>

<br/>

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=22&pause=1000&color=8B5CF6&center=true&vCenter=true&width=680&height=44&lines=5%20Specialized%20Agents%3A%20Detect%20-%3E%20Plan%20-%3E%20Act%20-%3E%20Validate;Approval-Gated%20Remediation%20%C2%B7%20Dry-Run%20by%20Default;FastAPI%20%2B%20LangGraph%20%2B%20ChromaDB%20%C2%B7%2093%20Tests%20Passing" alt="Aegis Incident Response Typing Animation"/>

  <br/>

  [![CI](https://github.com/jadhav-prathamesh/aegis-incident-response/actions/workflows/ci.yml/badge.svg?style=for-the-badge)](https://github.com/jadhav-prathamesh/aegis-incident-response/actions/workflows/ci.yml)
  [![Tests](https://img.shields.io/badge/tests-93%20passing-10b981?style=for-the-badge&logo=pytest&logoColor=white)](tests/)
  [![Explore the diagram](https://img.shields.io/badge/Explore%20the%20diagram-GitDiagram-6d28d9?style=for-the-badge&logo=mermaid&logoColor=white)](https://gitdiagram.com/jadhav-prathamesh/aegis-incident-response)
  [![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](pyproject.toml)
  [![Agents](https://img.shields.io/badge/agents-5-8b5cf6?style=for-the-badge)](src/agents/)
  [![License](https://img.shields.io/badge/license-Apache%202.0-f59e0b?style=for-the-badge)](LICENSE)

  <p><em>Automating incident detection, root-cause planning, safe remediation, and validation with 5 specialized agents.</em></p>

  <p>
    <a href="#-why-aegis"><strong>Why Aegis?</strong></a> ·
    <a href="#-architecture"><strong>Architecture</strong></a> ·
    <a href="#-quick-start"><strong>Quick Start</strong></a> ·
    <a href="#-api-overview"><strong>API</strong></a> ·
    <a href="#-configuration"><strong>Config</strong></a>
  </p>
</div>

---

## 💭 Why Aegis?

**You're on-call at 2 AM.** PagerDuty screams — production is down. You scramble to understand the error, dig through logs, search runbooks, apply a fix, monitor recovery, and verify everything's clean. By the time you're done, it's 4 AM and you've got a post-mortem to write.

**What if instead, you could just say "fix it"?**

That's Aegis. It's an AI-powered platform that automates the entire incident response lifecycle — from detection to remediation to validation. Think of it as your tireless SRE sidekick who never sleeps, never gets tired, and knows every runbook by heart.

### Who is this for?

| Role | What Aegis does for you |
|------|------------------------|
| 🧑‍💻 **SRE / DevOps Engineer** | Automates runbook execution, reduces MTTR, eliminates toil |
| 👨‍💼 **Engineering Manager** | Tracks incident trends, measures team response effectiveness |
| 🏢 **Platform Team** | Embeddable API, extensible agent framework, custom actions |
| 🎓 **Cloud Enthusiast** | Learn multi-agent AI architectures, LangGraph, vector search in practice |

### The Problem

- **Incident response is reactive.** You find out about issues when users complain, not when they start.
- **Runbooks are manual.** Even with documentation, every incident requires humans to read, interpret, and execute steps.
- **Knowledge is siloed.** Only senior engineers know how to fix certain issues — and they're the ones getting paged at 3 AM.
- **Post-mortems are late.** By the time you analyze what happened, the context is cold.

### The Aegis Solution

1. **🤖 Autonomous agents** that understand incidents, plan fixes, execute actions, monitor results, and validate success
2. **🧠 LLM-powered reasoning** using LangGraph for structured, auditable decision-making
3. **📚 Vector search** across past incidents to find similar issues and solutions instantly
4. **🔌 API-first design** — integrate with PagerDuty, Slack, Jira, or your own tools
5. **✅ Built-in validation** — synthetic tests, compliance checks, baseline comparisons

---

## 🏗️ Architecture

```mermaid
flowchart TB
    classDef trigger fill:#334155,stroke:#94a3b8,color:#ffffff,stroke-width:1.5px
    classDef brain fill:#6d28d9,stroke:#c4b5fd,color:#ffffff,stroke-width:2px
    classDef agent fill:#1d4ed8,stroke:#93c5fd,color:#ffffff,stroke-width:1.5px
    classDef store fill:#0f766e,stroke:#5eead4,color:#ffffff,stroke-width:1.5px
    classDef verify fill:#047857,stroke:#6ee7b7,color:#ffffff,stroke-width:2px

    Inc["Incoming Incident<br/>REST API / Dashboard"]:::trigger
    Orch["Orchestrator Agent<br/>LLM Routing + Fallback"]:::brain
    Plan["Planner Agent<br/>RCA & Hybrid KB Search"]:::agent
    Exec["Executor Agent<br/>Approval-Gated Actions"]:::agent
    Obs["Observer Agent<br/>Health, Metrics & Alerts"]:::agent
    Val["Validator Agent<br/>Synthetic Tests & Compliance"]:::verify
    Store[("Postgres / Redis /<br/>ChromaDB or pgvector")]:::store

    Inc --> Orch
    Orch --> Plan
    Orch --> Exec
    Orch --> Obs
    Plan <--> Store
    Obs <--> Store
    Plan --> Val
    Exec --> Val
    Obs --> Val
```

### The 5 Agents

| Agent | 🎯 Role | What it does |
|-------|---------|--------------|
| **🔄 Orchestrator** | The Brain | Receives incidents, uses LLM to understand severity & type, decides which agents to activate, coordinates the full response |
| **📋 Planner** | The Strategist | Breaks down incidents into actionable tasks, searches vector DB for similar past incidents, creates a remediation plan |
| **⚡ Executor** | The Doer | Runs approved actions — restart services, scale deployments, rollback versions, failover regions, clear caches |
| **👁️ Observer** | The Watcher | Monitors recovery via health checks, Prometheus metrics, log analysis, alert correlation |
| **✅ Validator** | The Inspector | Verifies fixes with synthetic tests, compliance checks, baseline comparisons — ensures the problem is really gone |

### Tech Stack

| Layer | Technology |
|-------|-----------|
| 🐍 **Language** | Python 3.12+ |
| 🧠 **AI Framework** | LangGraph, LangChain, OpenAI-compatible APIs |
| 🌐 **Backend** | FastAPI + uvicorn |
| 🔍 **Vector DB** | ChromaDB / pgvector |
| 💾 **Cache** | Redis |
| 🗄️ **Database** | PostgreSQL (asyncpg) |
| 📊 **Monitoring** | Prometheus, Grafana |
| 📈 **Dashboard** | Streamlit |
| 🐳 **Infrastructure** | Docker, Docker Compose |
| ✅ **Testing** | pytest (**93 tests** verified, + 3 subtests) |

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.12+** — [Download](https://www.python.org/downloads/)
- **Docker & Docker Compose** — for full stack (optional)

### 🪟 Local Development (Windows / Mac / Linux)

```bash
# 1. Clone the repo
git clone https://github.com/jadhav-prathamesh/aegis-incident-response.git
cd aegis-incident-response

# 2. Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate     # Linux/Mac
# .venv\Scripts\activate       # Windows

# 3. Install all dependencies
pip install -e ".[dev]"

# 4. Run all 93 tests
python -m pytest tests/ -v

# 5. Start the API server
python -m src.main
```

> 🎉 **Your API is now running at** [http://localhost:8000](http://localhost:8000)

### 🐳 Docker Compose (Full Stack)

```bash
# Copy the example config
cp .env.example .env

# Start everything — API, Dashboard, DB, Redis, Prometheus, Grafana
docker-compose up -d
```

| Service | Address | What it is |
|---------|---------|------------|
| 🚪 **API** | http://localhost:8000 | FastAPI REST backend |
| 📊 **Dashboard** | http://localhost:8501 | Streamlit UI |
| 🗄️ **PostgreSQL** | localhost:5432 | Primary database |
| ⚡ **Redis** | localhost:6379 | Cache & queue |
| 🔍 **ChromaDB** | localhost:8100 | Vector embeddings |
| 📈 **Prometheus** | localhost:9090 | Metrics collection |
| 📉 **Grafana** | localhost:3000 | Metrics visualization |

### 🔥 Quick API Test

```bash
# Check if the API is alive
curl http://localhost:8000/health

# Response:
# {"status":"healthy","version":"1.0.0"}
```

---

## 📡 API Overview

### Health & Readiness

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Liveness probe — is the server alive? |
| `GET` | `/ready` | Readiness probe — is the server ready to accept traffic? |
| `GET` | `/info` | Platform info (version, config status) |

### Incidents 🚨

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/incidents` | List all incidents |
| `GET` | `/api/v1/incidents/{id}` | Get incident details |
| `POST` | `/api/v1/incidents` | Create a new incident |
| `PATCH` | `/api/v1/incidents/{id}` | Update incident status |
| `GET` | `/api/v1/incidents/{id}/similar` | Find similar past incidents |

### Approvals ✅

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/approvals/pending` | List pending approval requests |
| `POST` | `/api/v1/approvals` | Create an approval request |
| `POST` | `/api/v1/approvals/{id}/approve` | Approve an action |
| `POST` | `/api/v1/approvals/{id}/reject` | Reject an action |

### Agents 🤖

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/agents/execute` | Execute an agent task |
| `GET` | `/api/v1/agents/types` | List available agent types |
| `GET` | `/api/v1/agents/{type}/health` | Check an agent's health |

### Monitoring 🔍

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/monitoring/health/{service}` | HTTP health check for a service |
| `GET` | `/api/v1/monitoring/metrics/{resource}` | Resource metrics (CPU, mem, etc.) |
| `GET` | `/api/v1/monitoring/alerts` | Active alerts |
| `GET` | `/api/v1/monitoring/deployments/{service}` | Deployment status |

### Validation ✅

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/validation/synthetic` | Run a synthetic test |
| `POST` | `/api/v1/validation/alerts` | Verify alert resolution |
| `POST` | `/api/v1/validation/compliance` | Check compliance against policies |
| `POST` | `/api/v1/validation/baselines` | Compare against performance baselines |
| `POST` | `/api/v1/validation/rollback` | Validate a rollback is safe |

---

## 📁 Project Structure

```
aegis-incident-response/
│
├── src/
│   ├── core/               # Core domain logic, models, services
│   │   ├── models.py       # 30+ Pydantic domain models & enums
│   │   ├── config.py       # 11 nested config groups (pydantic-settings)
│   │   ├── exceptions.py   # 30+ typed exceptions with HTTP mapping
│   │   ├── vector_db.py    # ChromaDB & pgvector backends
│   │   ├── embeddings.py   # OpenAI embeddings with local fallback
│   │   ├── knowledge_base.py  # Semantic + lexical hybrid search
│   │   ├── action_dispatcher.py # 15 action handlers
│   │   ├── approval.py     # Full approval workflow
│   │   ├── monitoring.py   # Health, Prometheus, Alertmanager
│   │   ├── validation.py   # Synthetic tests, compliance, baselines
│   │   ├── incident_store.py  # In-memory incident repo
│   │   ├── similar_incidents.py # Vector + brute-force similarity
│   │   ├── utils.py        # Shared utilities
│   │   ├── logging.py      # Structlog with stdlib fallback
│   │   └── database.py     # Async PostgreSQL (asyncpg)
│   │
│   ├── agents/             # LangGraph agent implementations
│   │   ├── base.py         # Abstract base agent
│   │   ├── orchestrator.py # Decision engine
│   │   ├── planner.py      # RCA & remediation planning
│   │   ├── executor.py     # Action execution
│   │   ├── observer.py     # Monitoring & health checks
│   │   └── validator.py    # Fix verification
│   │
│   ├── api/                # FastAPI REST endpoints
│   │   ├── app.py          # FastAPI app setup
│   │   └── routes/
│   │       ├── health.py
│   │       ├── incidents.py
│   │       ├── approvals.py
│   │       ├── agents.py
│   │       ├── monitoring.py
│   │       └── validation.py
│   │
│   ├── dashboard/          # Streamlit UI
│   │   └── app.py
│   │
│   └── main.py             # Application entry point
│
├── tests/                  # 93 pytest tests across 8 test modules
├── docs/                   # 20 comprehensive documentation files
├── config/                 # Prometheus configuration
├── contest/                # AI Innovation Challenge submission materials
│
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── LICENSE                 # Apache 2.0
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
└── SECURITY.md
```

---

## 🧪 Testing

```bash
# Run everything
python -m pytest tests/ -v

# Run a specific test file
python -m pytest tests/test_api.py -v

# Run with coverage report
python -m pytest tests/ --cov=src
```

### Test Files (93 passing tests verified)

| File | Focus |
|------|-------|
| `test_agent_orchestrator.py` | Routing decisions, fallbacks, status transitions, LLM errors |
| `test_agent_pipeline.py` | Observer, Planner, Executor & Validator agent logic |
| `test_action_dispatcher.py` | Action handlers, dry-run mode, unknown actions |
| `test_api.py` | Health, Incidents, Approvals, Agents & error chaining |
| `test_approval.py` | Approval request lifecycle & auto-approval rules |
| `test_dashboard.py` | Dashboard helpers & incident indexing |
| `test_planner_search.py` | Seed-corpus fallback, vector DB & PromQL query checks |
| `test_similar_incidents.py` | Similarity ranking & edge cases |

---

## ⚙️ Configuration

Copy `.env.example` to `.env` and customize values (see [`.env.example`](.env.example) for the complete list):

| Variable | Default (`.env.example`) | Purpose |
|----------|--------------------------|---------|
| `APP_ENV` / `DEBUG` | `development` / `true` | Runtime environment & debug mode |
| `API_HOST` / `API_PORT` | `0.0.0.0` / `8000` | FastAPI bind address and port |
| `DATABASE_URL` | `postgresql+asyncpg://...` | Async PostgreSQL connection URI |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis cache / queue URL |
| `VECTOR_DB_PROVIDER` | `pgvector` | Vector backend (`pgvector` or ChromaDB) |
| `LLM_PROVIDER` / `OPENROUTER_MODEL` | `openrouter` / `...nemotron...:free` | LLM provider & model ID |
| `OPENROUTER_API_KEY` | *(required for live LLM)* | API key (fallback heuristics used when unset) |
| `SELF_HEALING_APPROVAL_REQUIRED` | `true` | Gate remediation behind human approval |
| `SELF_HEALING_DRY_RUN` | `true` | Execute actions in dry-run mode by default |
| `PROMETHEUS_URL` / `SLACK_WEBHOOK_URL` | `http://localhost:9090` / *(unset)* | Observability & alerting endpoints |

---

## ⚠️ Limitations

- **Default in-memory / fallback modes:** Without live Postgres, Redis, ChromaDB, or an LLM API key configured, incident storage and agent routing fall back to local/heuristic modes rather than persistent production backends.
- **Container stack not verified on authoring host:** Docker is not installed locally, so `docker-compose up` and `Dockerfile` builds should be verified in a Docker environment.
- **Pydantic v2 deprecation warnings:** 24 `json_encoders` deprecation warnings appear during pytest runs (non-breaking today; flagged for future Pydantic v3 cleanup).

---

## 🗺️ Roadmap

- [ ] **PagerDuty integration** — auto-ingest incidents from PagerDuty webhooks
- [ ] **Slack bot** — respond to incidents right from Slack
- [ ] **Jira ticket creation** — auto-create post-mortem tickets
- [ ] **More agent actions** — k8s rollback, database failover, DNS changes
- [ ] **Multi-LLM support** — Anthropic Claude, Google Gemini, local Ollama
- [ ] **Webhook actions** — trigger external automation workflows
- [ ] **Incident timeline UI** — visual incident timeline in the dashboard
- [ ] **RBAC** — role-based access control for the dashboard & API

---

## 🤝 Contributing

We ❤️ contributions! Whether you're fixing a typo, adding a feature, or improving docs — you're welcome here.

👉 See [CONTRIBUTING.md](CONTRIBUTING.md) for detailed guidelines.

**Quick steps:**

1. Fork the repo
2. Create a feature branch (`git checkout -b feature/awesome-stuff`)
3. Commit your changes (`git commit -m 'feat: add awesome stuff'`)
4. Push (`git push origin feature/awesome-stuff`)
5. Open a Pull Request

---

## 📜 License

This project is licensed under the **Apache License 2.0** — see [LICENSE](LICENSE) for details.

This means you can freely use, modify, and distribute this software, even for commercial purposes. We chose Apache 2.0 because it's a permissive license that also provides patent protection — perfect for welcoming contributions from the community.

---

## 💬 Questions? Ideas? Issues?

| Channel | Purpose |
|---------|---------|
| [🐛 GitHub Issues](https://github.com/jadhav-prathamesh/aegis-incident-response/issues) | Bug reports, feature requests |
| [💬 GitHub Discussions](https://github.com/jadhav-prathamesh/aegis-incident-response/discussions) | Questions, ideas, community support |
| [📖 Documentation](https://github.com/jadhav-prathamesh/aegis-incident-response/tree/master/docs) | In-depth guides, API reference, deployment |

---

<div align="center">
  <p>Built by <a href="https://github.com/jadhav-prathamesh">Prathamesh Jadhav</a> · <a href="https://www.linkedin.com/in/prathmesh--jadhav">LinkedIn</a> · <a href="LICENSE">Apache 2.0 License</a></p>

<sub><em>Automated triage with human-in-the-loop safety gates.</em></sub>
</div>

