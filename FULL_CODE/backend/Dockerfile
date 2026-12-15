# Nexus Triage API (owner A). Built by FULL_CODE/docker-compose.yml; data, models and results are mounted.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/FULL_CODE/backend \
    NEXUS_DB_PATH=/app/state/nexus.db

# libgomp1: OpenMP runtime for LightGBM / XGBoost / CatBoost
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# The code finds config/, tools/ and ../data via its own location, so it runs from source (no wheel install).
WORKDIR /app/FULL_CODE/backend
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .

RUN useradd --create-home nexus && mkdir -p /app/state /app/FULL_CODE/results && chown -R nexus /app/state /app/FULL_CODE/results
USER nexus

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/api/health').status != 200)"
CMD ["python", "-m", "nexus", "serve", "--host", "0.0.0.0", "--port", "8000"]
