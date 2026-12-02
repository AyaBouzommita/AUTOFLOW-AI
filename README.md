# AutoFlow AI

> **Intelligent Multi-Agent Workflow Automation Platform**  
> Built with MERN (React 18 + Express + MongoDB Atlas), Python 3.13, FastAPI, LangGraph, Pandas, and Google Gemini (`gemini-2.5-flash`).

---

## 1. Overview

**AutoFlow AI** is a domain-agnostic SaaS platform that turns natural-language analytics objectives and CSV datasets (Sales, Finance, HR, Logistics, Operations, Support, etc.) into structured, auditable, and mathematically verified workflows using **strictly two specialized AI agents**:

1. **Agent 1 — Planner Agent (`LangGraph + Google Gemini`)**: Analyzes the user's objective and dataset metadata (column names, row/column counts) and outputs a structured JSON execution plan constrained to authorized tools (`csv_inspection`, `csv_analysis`, `calculator`, `report_generation`). Never executes code or calculations.
2. **Agent 2 — Execution & Validation Agent (`LangGraph + Deterministic Pandas`)**: After explicit human approval locked by **plan version** and **SHA-256 hash**, executes authorized Pandas/Python operations deterministically, runs consistency & reconciliation checks, and compiles a verified Markdown report with optional qualitative synthesis via Google Gemini.

---

## 2. Architectural Principles

- **Dual-Agent Separation**: Exactly two agents (`planner_agent`, `execution_validation_agent`) orchestrated with LangGraph.
- **Human-in-the-Loop (HITL) Security Barrier**: Execution is impossible until the workflow owner explicitly approves the exact `{ planVersion, planHash }` SHA-256 digest. Both Express and FastAPI independently verify SHA-256 integrity before running any task.
- **Deterministic Mathematics**: Numerical aggregations, percentages, averages, and anomaly detections execute purely in Python/Pandas — LLMs never fabricate raw calculations.
- **Zero Arbitrary Code Execution**: FastAPI only dispatches to four closed, deterministic tool handlers (`TOOL_REGISTRY`); no `eval`, `exec`, or LLM-generated Python execution.
- **Gateway Isolation**: The React client talks exclusively to the Express REST API (`/api`). FastAPI (`:8000`) and MongoDB Atlas are strictly shielded behind Express (`:5000`).
- **Cloud-Only Database**: Persists exclusively to **MongoDB Atlas M0** (`mongodb+srv://...`) with zero local database binaries.

---

## 3. Monorepo Layout

```text
AUTOFLOW_AI/
├── frontend/             # React 18, Vite 6, Tailwind CSS, Recharts, Lucide React
├── backend/              # Node.js 22 LTS, Express, Mongoose, Zod, JWT, Multer 2.x
├── ai-service/           # Python 3.13, FastAPI, LangGraph, google-genai, Pandas
├── sample-data/          # Multi-domain demonstration CSV datasets
│   ├── sales-sample.csv
│   └── operations-hr-sample.csv
├── docs/                 # Architecture, DB schema, REST API, and Agent specs
├── .github/workflows/    # GitHub Actions CI (backend-test, frontend-build, ai-service-test)
└── .gitignore            # Excludes .env secrets, node_modules, dist, uploads/temp/*.csv
```

---

## 4. Prerequisites

- **Node.js**: `>= 22.0.0` (LTS) and `npm`
- **Python**: `3.13` and `pip`
- **MongoDB Atlas**: Free M0 cluster (`mongodb+srv://...`)
- **Google Gemini API Key**: From Google AI Studio (`gemini-2.5-flash`)

---

## 5. Installation & Environment Configuration

### A. Backend (`backend/`)
```bash
cd backend
npm install
cp .env.example .env
```
Edit `backend/.env` with your actual values (never commit `.env`):
```env
PORT=5000
NODE_ENV=development
CLIENT_URL=http://localhost:5173
AI_SERVICE_URL=http://localhost:8000
JWT_SECRET=<at_least_32_random_characters>
JWT_EXPIRES_IN=7d
MAX_FILE_SIZE=5242880
MONGODB_URI=mongodb+srv://<user>:<password>@<cluster>.mongodb.net/autoflow_ai?retryWrites=true&w=majority
```

### B. AI Microservice (`ai-service/`)
```bash
cd ai-service
pip install -r requirements.txt
cp .env.example .env
```
Edit `ai-service/.env`:
```env
PORT=8000
HOST=127.0.0.1
ENV=development
GEMINI_API_KEY=<your_google_gemini_api_key>
GEMINI_MODEL=gemini-2.5-flash
GEMINI_TEMPERATURE=0.1
MAX_CSV_SIZE_BYTES=5242880
```

### C. Frontend (`frontend/`)
```bash
cd frontend
npm install
cp .env.example .env
```
Default `frontend/.env`:
```env
VITE_API_URL=http://localhost:5000/api
```

---

## 6. Running the Application (3 Terminals)

1. **Start AI Microservice (port 8000)**:
   ```bash
   cd ai-service
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
   Healthcheck: `http://localhost:8000/ai/health`

2. **Start Express Backend Gateway (port 5000)**:
   ```bash
   cd backend
   npm run start
   ```
   Healthcheck: `http://localhost:5000/api/health`

3. **Start React Frontend (port 5173)**:
   ```bash
   cd frontend
   npm run dev
   ```
   Open in browser: **`http://localhost:5173`**

---

## 7. User Guide

1. **Register & Sign In**: Create an account on `/register` (password requires ≥ 8 chars with uppercase, lowercase, and a number) and log in at `/login`.
2. **Create a Workflow (`/workflows/new`)**: Enter a title, optional description, your analytics goal, and upload any `.csv` file up to 5 MB (try `sample-data/sales-sample.csv` or `sample-data/operations-hr-sample.csv`). Click **View CSV** to inspect rows before submitting.
3. **Formulate Plan (Agent 1)**: On the workflow detail page, click **Formulate Plan (Agent 1)**. Gemini decomposes the goal into structured tasks and Express computes a canonical `SHA-256` hash (`Awaiting Approval`).
4. **Review & Authorize (HITL Gate)**: Click **Review & Authorize (HITL)**, inspect the version and SHA-256 hash, and click **Authorize & Lock Plan** (`Approved`).
5. **Execute & Inspect Results (Agent 2)**: Click **Execute Workflow (Agent 2)**. FastAPI re-verifies the SHA-256 hash, executes deterministic Pandas tools, validates aggregations, and renders the **Verified Execution Report** (with **Copy** and **Export .MD** actions).
6. **Manage & Audit**:
   - Click **View CSV** / **Download** anytime from the Attached Dataset card.
   - Click **Edit** to update name, description, prompt, or replace the CSV dataset (replacing prompt or CSV automatically invalidates prior approvals).
   - Click **Delete** to remove a workflow, its temporary CSV, and execution history.
   - Visit **Executions History** (`/history`) to audit past runs and reports.

---

## 8. Automated Tests & Build

```bash
# Backend integration & security tests (26 Vitest tests)
cd backend && npm test

# AI service unit & execution tests (10 Pytest tests)
cd ai-service && pytest -v

# Frontend production bundle
cd frontend && npm run build
```

---

## 9. Documentation

- [System Architecture](docs/architecture.md)
- [Database Schema](docs/database-schema.md)
- [REST API Documentation](docs/api-documentation.md)
- [Two-Agent Specification](docs/ai-agents.md)

---

## 10. Docker

```bash
# Développement (MongoDB local + API Express/FastAPI + Frontend Nginx)
docker compose up --build -d

# Production (MongoDB Atlas externe via variables d'environnement)
docker compose -f docker-compose.prod.yml up --build -d
```

Voir [DOCKER.md](DOCKER.md) pour les détails de configuration et les health checks.
