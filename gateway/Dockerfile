# Build context is the repo root (see docker-compose.yml) so this can also pull in
# demo/ — the gateway's Docker entrypoint wires itself to the mock downstream server
# there (see theguardian/__main__.py) since a real downstream is out of v1 scope.
FROM python:3.13-slim

WORKDIR /srv

COPY gateway/pyproject.toml gateway/pyproject.toml
COPY gateway/theguardian gateway/theguardian
COPY demo demo

RUN pip install --no-cache-dir ./gateway

ENV GUARDIAN_HOST=0.0.0.0 \
    GUARDIAN_PORT=8765 \
    GUARDIAN_DB_PATH=/data/audit.db \
    GUARDIAN_POLICY_PATH=/config/policy.yaml \
    GUARDIAN_DEMO_PATH=/srv/demo

EXPOSE 8765

CMD ["python", "-m", "theguardian"]
