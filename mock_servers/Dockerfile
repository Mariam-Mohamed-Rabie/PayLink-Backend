# One image definition for all three mock billers.
# Build from the repository root:
#   docker build -f mock_servers/Dockerfile --build-arg MOCK=electroco -t paylink-mock-electroco .
# MOCK is one of: electroco, aquaco, topupnet.
FROM python:3.12-slim

ARG MOCK=electroco
ENV MOCK=${MOCK} \
    PORT=8001 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# The mocks do not import any paylink code, so they need only these packages.
RUN pip install "fastapi>=0.115" "uvicorn[standard]>=0.30" "pydantic>=2.7" "httpx>=0.27"

COPY mock_servers ./mock_servers

RUN useradd --create-home --uid 10001 mock && chown -R mock /app
USER mock

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD ["python", "-c", "import os, urllib.request as u; u.urlopen('http://127.0.0.1:%s/health' % os.environ['PORT'], timeout=2)"]

# Shell form on purpose: ${MOCK} and ${PORT} are expanded when the container starts.
CMD uvicorn mock_servers.${MOCK}.main:app --host 0.0.0.0 --port ${PORT}