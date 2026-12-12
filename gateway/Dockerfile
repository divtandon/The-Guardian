# The gateway. Build from the repository root:
#   docker build -f gateway/Dockerfile -t theguardian-gateway .
# Mount a folder holding guardian.yaml and policy.yaml at /config (see docs/deploy.md).
FROM python:3.13-slim

WORKDIR /srv
COPY gateway/pyproject.toml gateway/pyproject.toml
COPY gateway/theguardian gateway/theguardian
RUN pip install --no-cache-dir ./gateway && rm -rf gateway

# uid 1000 is the usual first user on Linux, so mounted folders stay writable
RUN useradd --uid 1000 --no-create-home guardian \
    && install -d -o guardian -g guardian /data /config
USER guardian

ENV GUARDIAN_HOST=0.0.0.0 \
    GUARDIAN_PORT=8765 \
    GUARDIAN_CONFIG=/config/guardian.yaml \
    GUARDIAN_DB_PATH=/data/audit.db \
    GUARDIAN_TOKENS_PATH=/data/tokens.yaml \
    PYTHONUNBUFFERED=1

VOLUME /data
EXPOSE 8765
HEALTHCHECK --interval=15s --timeout=4s --start-period=20s \
    CMD ["python", "-c", "import os, urllib.request as r; r.urlopen('http://127.0.0.1:' + os.environ['GUARDIAN_PORT'] + '/healthz', timeout=3)"]

ENTRYPOINT ["guardian"]
CMD ["serve"]
