# AUTOFLOW AI — Docker Deployment Guide

## Architecture
- `Dockerfile` (root): Combined production image running **Express (`:5000`)** and **FastAPI (`127.0.0.1:8000`)** as a non-root user (`autoflow`), sharing `/app/backend/uploads/temp` on the same filesystem.
- `frontend/Dockerfile`: Multi-stage React/Vite build served by `nginx:1.27-alpine` on port `80` (`5173:80` in dev).
- `.dockerignore`: Excludes `.env`, `node_modules`, `.git`, `__pycache__`, and `backend/uploads/temp/*` so no secrets or local artifacts are baked into images.

## Development (Local MongoDB 7.0)
```bash
# Build & start all services (MongoDB + API + Frontend)
docker compose up --build -d

# Check status & healthchecks
docker compose ps

# Stop services
docker compose down
```

## Production (External MongoDB Atlas)
Provide required environment variables (`CLIENT_URL`, `MONGODB_URI`, `JWT_SECRET`, `GEMINI_API_KEY`, `VITE_API_URL`) via `.env` or your host environment (see `.env.production.example`):
```bash
docker compose -f docker-compose.prod.yml up --build -d
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml down
```

## Public Cloud Deployment (Recommended Free MVP Stack)
- **Frontend (`frontend/`)**: **Vercel** (Free Tier) — Root Directory `frontend`, Build Command `npm run build`, Output Directory `dist`, Env `VITE_API_URL=https://<render-app>.onrender.com/api`.
- **Backend + AI Service (root `Dockerfile`)**: **Render** (Free Docker Web Service) — runs Express + FastAPI in one container sharing `/app/backend/uploads/temp`, Health Check Path `/api/health`.
- **Database**: **MongoDB Atlas M0** (Free Tier).
