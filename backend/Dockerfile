# PetroNARM AI — Production CPU Backend Container (Railway Free Plan / Docker)
# Optimized for <=512 MB RAM (measured ~140 MB RSS).
# GPU LLM inference (Karnak 6B & PetroNARM 6B) remains isolated outside Railway.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEPLOYMENT_ENV=production \
    PORT=8000

WORKDIR /app

# Minimal OS dependencies (curl for healthcheck, libfreetype6/libjpeg for ReportLab)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libfreetype6 \
    libjpeg62-turbo \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first for layer caching
COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/requirements.txt

# Copy backend source only (no secrets, no local caches, no legacy websites)
COPY app /app/app

# Ensure writable storage directory for generated PDF reports & persisted state
RUN mkdir -p /app/app/storage/reports /app/app/storage/data && \
    useradd -m -u 10001 appuser && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/api/v1/health || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --limit-concurrency 20 --timeout-keep-alive 30"]

