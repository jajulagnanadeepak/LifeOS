FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# Optional OCR for images in the document vault and Tools (set INSTALL_OCR=false to skip).
ARG INSTALL_OCR=true
RUN if [ "$INSTALL_OCR" = "true" ]; then \
      apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*; \
    fi

COPY requirements.txt ./
RUN pip install -r requirements.txt
COPY . .

RUN useradd --create-home --uid 1000 lifeos && mkdir -p /app/storage && chown -R lifeos /app/storage
USER lifeos
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%s/api/v1/health/ready' % __import__('os').environ.get('PORT','8000')).status==200 else 1)"
# Apply migrations, then serve. The in-process scheduler uses a Postgres advisory lock,
# so WEB_CONCURRENCY > 1 is safe. PORT is set by hosts such as Render (8000 under Compose).
# `exec` makes uvicorn PID 1 so `docker stop` (SIGTERM) shuts it down gracefully instead of being
# SIGKILLed after the timeout.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --proxy-headers --forwarded-allow-ips='*'"]
