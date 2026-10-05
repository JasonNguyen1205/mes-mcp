#!/usr/bin/env bash
set -euo pipefail
ROOT="/home/jason_nguyen/mes-mcp"
cd "$ROOT"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
exec "$ROOT/.venv/bin/python" -m mes_mcp
