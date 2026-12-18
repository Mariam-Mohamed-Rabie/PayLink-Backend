# PayLink API image (FastAPI app: paylink.app:app)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Dependencies first, so this layer is cached until requirements.txt changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Only what the running system needs (tests, docs and CI files stay out).
COPY paylink ./paylink
COPY db ./db
COPY migrations ./migrations

# Do not run as root inside the container.
RUN useradd --create-home --uid 10001 paylink && chown -R paylink /app
USER paylink

EXPOSE 8000

# Same check the deploy script uses: GET /health must answer 200.
HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=5 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

CMD ["uvicorn", "paylink.app:app", "--host", "0.0.0.0", "--port", "8000"]