# ==============================================================================
# SmartInventoryDemandPrediction - Production Dockerfile
# Multi-stage optimized, non-root secure container for Streamlit & ML Inference
# ==============================================================================

# ------------------------------------------------------------------------------
# Stage 1: Build & Dependencies
# ------------------------------------------------------------------------------
FROM python:3.11-slim AS builder

WORKDIR /build

# Install build dependencies for compiled wheels (e.g. psycopg, numpy)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and build wheels
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip wheel --no-cache-dir --wheel-dir=/build/wheels -r requirements.txt

# ------------------------------------------------------------------------------
# Stage 2: Final Runtime Image
# ------------------------------------------------------------------------------
FROM python:3.11-slim AS runner

LABEL maintainer="SmartInventoryDemandPrediction Team" \
      version="1.0.0" \
      description="Production retail inventory demand forecasting & POS ingestion system"

# Configure Python execution flags
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PORT=8501 \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app

# Install runtime system packages (curl for healthcheck, libpq for PostgreSQL)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install wheels from builder stage
COPY --from=builder /build/wheels /wheels
COPY --from=builder /build/requirements.txt .
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels

# Create non-root system user for security hardening
RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /bin/bash -m appuser

# Copy application source directories
COPY --chown=appuser:appgroup frontend/ /app/frontend/
COPY --chown=appuser:appgroup backend/ /app/backend/
COPY --chown=appuser:appgroup ml/ /app/ml/
COPY --chown=appuser:appgroup database/ /app/database/
COPY --chown=appuser:appgroup etl/ /app/etl/
COPY --chown=appuser:appgroup data/ /app/data/
COPY --chown=appuser:appgroup artifacts/ /app/artifacts/
COPY --chown=appuser:appgroup scripts/ /app/scripts/
COPY --chown=appuser:appgroup config/ /app/config/
COPY --chown=appuser:appgroup .env.example /app/.env.example

# Create runtime directories for logs, model cache, and database snapshots
RUN mkdir -p /app/database/backups /app/artifacts/reports /app/artifacts/models /app/artifacts/plots && \
    chown -R appuser:appgroup /app

# Switch to unprivileged non-root user
USER appuser

# Expose standard Streamlit web port
EXPOSE 8501

# Container healthcheck monitoring Streamlit core liveness and model registry health
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:8501/_stcore/health || python scripts/health_check.py --smoke || exit 1

# Production entrypoint
ENTRYPOINT ["streamlit", "run", "frontend/app.py"]
CMD ["--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
