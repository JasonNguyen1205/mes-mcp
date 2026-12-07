#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

UV_BIN="${UV_BIN:-$(command -v uv || true)}"
if [[ -z "$UV_BIN" && -x "$HOME/.local/bin/uv" ]]; then
  UV_BIN="$HOME/.local/bin/uv"
fi
if [[ -z "$UV_BIN" ]]; then
  echo "uv executable not found" >&2
  exit 127
fi

RUFF_TARGETS=(
  src/mes_mcp/tools/oracle_mes.py
  src/mes_mcp/tools/workers.py
  src/mes_mcp/workers/store.py
  src/mes_mcp/workers/collectors.py
  tests/test_mes_workers.py
)
RUFF_FORMAT_TARGETS=(
  src/mes_mcp/tools/workers.py
  src/mes_mcp/workers/store.py
  src/mes_mcp/workers/collectors.py
)

echo "== MES MCP: full test suite =="
"$UV_BIN" run pytest -q

echo "== MES MCP: bytecode compilation =="
"$UV_BIN" run python -m compileall -q src/mes_mcp tests

echo "== MES MCP: Ruff lint (changed worker/RAG implementation surface) =="
"$UV_BIN" run ruff check "${RUFF_TARGETS[@]}"

echo "== MES MCP: Ruff format (worker implementation surface) =="
"$UV_BIN" run ruff format --check "${RUFF_FORMAT_TARGETS[@]}"

echo "== MES MCP: whitespace/diff validation =="
git diff --check

echo "MES MCP quality gates: PASS"
