FROM python:3.12-slim

ARG GIT_COMMIT_SHA=unavailable
ARG RENDER_GIT_COMMIT=

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    GIT_COMMIT_SHA=${GIT_COMMIT_SHA} \
    RENDER_GIT_COMMIT=${RENDER_GIT_COMMIT}

WORKDIR /app

# Install minimal system dependencies for psycopg / scientific wheels
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY app ./app
COPY scripts ./scripts
COPY sql ./sql
COPY artifacts ./artifacts
COPY benchmarks ./benchmarks
COPY data/metadata ./data/metadata

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
