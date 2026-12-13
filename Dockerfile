# CholeraWatch API + dashboard image. Built by docker-compose.yml; one image runs every Python service.

# ---- stage 1: build the React dashboard
FROM node:20-alpine AS dashboard
WORKDIR /dash
COPY app/dashboard/package.json app/dashboard/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY app/dashboard/ ./
RUN npm run build

# ---- stage 2: Python runtime
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    DASHBOARD_DIST=/app/app/dashboard/dist HF_HOME=/cache/huggingface
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
# CPU-only PyTorch keeps the image small; the GPU is used by Ollama, not by these containers.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
COPY --from=dashboard /dash/dist ./app/dashboard/dist
RUN useradd --create-home cw && mkdir -p /app/data/live /app/chroma_db /cache/huggingface logs \
    && chown -R cw /app /cache
USER cw
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health/live || exit 1
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
