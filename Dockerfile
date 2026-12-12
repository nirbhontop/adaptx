# syntax=docker/dockerfile:1

# ---- Frontend build ----
FROM node:22.12.0-alpine3.21 AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- Runtime ----
FROM python:3.12.8-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PARADOX_ENV=production \
    PARADOX_DATABASE_URL=sqlite:////data/paradox.db \
    PARADOX_SEED_DEMO=true

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /build/frontend/dist /app/frontend/dist

# Non-root runtime user; /data is the only writable location.
RUN groupadd --system --gid 10001 adaptx \
    && useradd --system --uid 10001 --gid adaptx --home-dir /app adaptx \
    && mkdir -p /data /app/backend/data/uploads \
    && chown -R adaptx:adaptx /data /app/backend/data
USER adaptx

EXPOSE 8000
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
