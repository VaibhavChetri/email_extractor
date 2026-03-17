# ============================================================
# Email-to-LLM Processing Pipeline — Dockerfile
# ============================================================
# Multi-purpose: runs as API server, Celery worker, or Beat scheduler
# depending on the CMD/command override in docker-compose.yml

FROM python:3.12-slim

# System dependencies for psycopg2, PyMuPDF, and pdfplumber
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    libmupdf-dev \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser

WORKDIR /app

# Install Python dependencies (layer cached)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Own files by appuser
RUN chown -R appuser:appuser /app

USER appuser

# Expose API port
EXPOSE 8000

# Default: run the FastAPI server
# Override in docker-compose for worker/beat
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
