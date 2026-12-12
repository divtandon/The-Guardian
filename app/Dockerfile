# The dashboard. Build from the repository root:
#   docker build -f app/Dockerfile -t theguardian-app .
# Public demo:  docker run -p 8000:8000 -e GUARDIAN_DEMO=1 theguardian-app
# Real use:     set GUARDIAN_ADMIN_TOKEN and share the gateway's /data and /config.
FROM python:3.13-slim

WORKDIR /srv
# The dashboard uses the gateway's policy, scanner and audit code but never talks MCP,
# so --no-deps leaves the MCP SDK out of this image.
COPY gateway/pyproject.toml gateway/pyproject.toml
COPY gateway/theguardian gateway/theguardian
COPY app/pyproject.toml app/pyproject.toml
COPY app/theguardian_app app/theguardian_app
RUN pip install --no-cache-dir --no-deps ./gateway \
    && pip install --no-cache-dir ./app \
    && rm -rf gateway app

RUN useradd --uid 1000 --no-create-home guardian \
    && install -d -o guardian -g guardian /data /config
USER guardian

ENV PORT=8000 \
    GUARDIAN_DB_PATH=/data/audit.db \
    GUARDIAN_POLICY_PATH=/config/policy.yaml \
    PYTHONUNBUFFERED=1

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --start-period=20s \
    CMD ["python", "-c", "import os, urllib.request as r; r.urlopen('http://127.0.0.1:' + os.environ['PORT'] + '/api/health', timeout=3)"]

# sh, because hosts such as Render choose the port when the container starts
CMD ["sh", "-c", "exec python -m uvicorn theguardian_app.main:app --host 0.0.0.0 --port \"$PORT\""]
