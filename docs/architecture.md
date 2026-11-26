# AutoFlow AI Architecture

## 1. System Overview

AutoFlow AI uses a decoupled three-tier architecture:

- **Frontend**: Single Page Application built on React 18, Vite, and Tailwind CSS.
- **Backend Gateway**: Node.js 22 LTS with Express, providing JWT authentication, workflow storage, CSV validation, and serving as the secure proxy.
- **AI Microservice**: Python 3.13 FastAPI application hosting LangGraph StateGraph, controlling execution flow between the Planner Agent and the Execution & Validation Agent.
- **Persistence**: MongoDB (via MongoDB Atlas M0 Free Tier or optional local Docker instance).

## 2. Multi-Agent Workflow

```mermaid
flowchart TD
    User([User]) -->|Submits natural-language task| Frontend[React Client]
    Frontend -->|POST /api/workflows/:id/plan| Backend[Express Backend]
    Backend -->|POST /ai/plan| AIService[FastAPI Service]
    AIService --> PlannerAgent[Planner Agent]
    PlannerAgent -->|Structured plan JSON| Backend
    Backend -->|Status: Awaiting Approval| Frontend
    User -->|Reviews and Approves| Frontend
    Frontend -->|POST /api/workflows/:id/execute| Backend
    Backend -->|POST /ai/execute| AIService
    AIService --> ExecAgent[Execution & Validation Agent]
    ExecAgent --> Tools[Authorized Deterministic Tools: Pandas]
    Tools --> Validation[Deterministic Result Verification]
    Validation --> ReportGen[Report Generation via Gemini]
    ReportGen --> Backend
    Backend -->|Persisted in MongoDB| Frontend
```

## 3. Security Principles

1. Client only communicates with `/api` on Express.
2. AI Service is unexposed to the public internet.
3. API credentials (`GEMINI_API_KEY`, `JWT_SECRET`) remain strictly server-side.
4. Input validation and file sanitization occur before files reach tools.
