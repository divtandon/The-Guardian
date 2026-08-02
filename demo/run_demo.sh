#!/usr/bin/env bash
# Spins up the mock downstream server + gateway in-process and runs the staged
# injection scenario from PROJECT_SPEC.md §12. See run_demo.py for the actual
# walkthrough — this just finds the right Python interpreter to run it with.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${GUARDIAN_PYTHON:-python}"

if [ -x "$REPO_ROOT/.venv/Scripts/python.exe" ]; then
  PYTHON="$REPO_ROOT/.venv/Scripts/python.exe"
elif [ -x "$REPO_ROOT/.venv/bin/python" ]; then
  PYTHON="$REPO_ROOT/.venv/bin/python"
fi

exec "$PYTHON" "$REPO_ROOT/demo/run_demo.py"
