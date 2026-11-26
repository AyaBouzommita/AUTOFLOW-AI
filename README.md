# AutoFlow AI

> Intelligent Multi-Agent Workflow Automation Platform  
> Built with MERN Stack, Python, LangGraph, and Google Gemini API.

---

## Overview

AutoFlow AI is a web application that transforms natural-language task requests into structured, executable workflows using exactly two specialized AI agents:

1. **Planner Agent**: Analyzes user requests, understands objectives, and creates a structured execution plan.
2. **Execution and Validation Agent**: After explicit user approval, executes approved tasks using deterministic tools, validates numerical findings with Pandas, and synthesizes a final report via Google Gemini.

---

## Architectural Principles

- **MERN Stack**: Modern React frontend, Express.js API gateway, and MongoDB persistence.
- **Python AI Microservice**: FastAPI server hosting LangGraph orchestration.
- **Google Gemini API**: Sole LLM provider configured with eligible free-tier models (`GEMINI_MODEL=gemini-2.5-flash`).
- **Human-in-the-Loop Barrier**: Strict approval requirement before plan execution.
- **Deterministic Math**: Computations run in Python/Pandas, not simulated by LLMs.
- **Server-Side Security**: All secrets and API keys are isolated server-side.

---

## Monorepo Layout

```
autoflow-ai/
├── frontend/         # React 18, Vite, Tailwind CSS, Recharts
├── backend/          # Node.js 22 LTS, Express, Mongoose, JWT, Multer
├── ai-service/       # Python 3.13, FastAPI, LangGraph, google-genai
├── docs/             # Technical documentation & architectural diagrams
├── sample-data/      # Sample datasets for local demonstration
├── .github/          # CI/CD workflows and issue templates
└── docker-compose.yml# Optional local MongoDB container
```

---

## Documentation Links

- [System Architecture](docs/architecture.md)
- [Database Schema](docs/database-schema.md)
- [REST API Documentation](docs/api-documentation.md)
- [Two-Agent Specification](docs/ai-agents.md)
