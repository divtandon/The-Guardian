# Build context is the repo root (see docker-compose.yml) so this can also pull in
# gateway/theguardian — the scan-test playground imports theguardian.scanner
# directly (see theguardian_app/ui/scan_test_page.py). --no-deps below is
# deliberate: it installs that module without pulling in the `mcp` SDK the
# gateway needs but the dashboard doesn't.
FROM python:3.13-slim

WORKDIR /srv

COPY gateway/pyproject.toml gateway/pyproject.toml
COPY gateway/theguardian gateway/theguardian
RUN pip install --no-cache-dir --no-deps ./gateway

COPY app/pyproject.toml app/pyproject.toml
COPY app/theguardian_app app/theguardian_app
RUN pip install --no-cache-dir ./app

ENV GUARDIAN_DB_PATH=/data/audit.db \
    GUARDIAN_POLICY_PATH=/config/policy.yaml

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "theguardian_app.main:app", "--host", "0.0.0.0", "--port", "8000"]
