"""Isolated Background Workers Dockerfile (heavy ML + sync + RAG dependencies)."""
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1 \
    PYTHONPATH=/app

WORKDIR /app

COPY apps/api/requirements.txt /app/api-reqs.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/api-reqs.txt \
    scikit-learn xgboost joblib

COPY packages /app/packages
COPY apps/workers /app/workers

RUN useradd -m -u 1002 worker && mkdir -p /app/data/olap && chown -R worker:worker /app
USER worker

CMD ["python", "-m", "workers.sync_worker"]
