# Combined Production Image: Express Backend + FastAPI AI Service
# Both processes share /app/backend/uploads/temp on the same filesystem.
FROM node:22-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NODE_ENV=production

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-venv \
    python3-pip \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 1. Install Python dependencies in an isolated venv
COPY ai-service/requirements.txt /app/ai-service/requirements.txt
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir -r /app/ai-service/requirements.txt
ENV PATH="/opt/venv/bin:$PATH"

# 2. Install Node production dependencies
COPY backend/package*.json /app/backend/
RUN cd /app/backend && npm ci --omit=dev

# 3. Copy application source (never .env or local uploads)
COPY backend/src /app/backend/src
COPY ai-service/app /app/ai-service/app
COPY sample-data /app/sample-data
COPY docker/start-api.sh /app/start-api.sh

RUN sed -i 's/\r$//' /app/start-api.sh \
    && chmod +x /app/start-api.sh \
    && mkdir -p /app/backend/uploads/temp \
    && groupadd -r autoflow && useradd -r -g autoflow autoflow \
    && chown -R autoflow:autoflow /app

USER autoflow

EXPOSE 5000 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD curl -fsS http://127.0.0.1:5000/api/health >/dev/null && curl -fsS http://127.0.0.1:8000/ai/health >/dev/null || exit 1

CMD ["/app/start-api.sh"]
