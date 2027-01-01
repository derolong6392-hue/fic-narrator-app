#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
if [[ -x "$ROOT/vendor/index-tts/.venv/bin/python" ]]; then
  PY="$ROOT/vendor/index-tts/.venv/bin/python"
elif [[ -x "$ROOT/.venv/bin/python" ]]; then
  PY="$ROOT/.venv/bin/python"
else
  PY="${PYTHON:-python3}"
fi
export PYTHONPATH="$ROOT"
export FIC_NARRATOR_HOST="${FIC_NARRATOR_HOST:-0.0.0.0}"
export FIC_NARRATOR_PORT="${FIC_NARRATOR_PORT:-8787}"
export FIC_NARRATOR_OPEN_BROWSER="${FIC_NARRATOR_OPEN_BROWSER:-0}"
exec "$PY" -m ficnarrator
