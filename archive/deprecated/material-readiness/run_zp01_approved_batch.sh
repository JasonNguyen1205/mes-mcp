#!/usr/bin/env bash
set -u

ROOT="/home/jason_nguyen/mes-mcp"
RUN_ROOT="$ROOT/outputs/mes-learning/zp01-batch-20261030"
REPORT_ROOT="/home/jason_nguyen/mes-anything/outputs/knowledge-discovery/material-readiness-live-mining/zp01-batch-20261030"
mkdir -p "$RUN_ROOT/logs" "$RUN_ROOT/reports" "$REPORT_ROOT"

# Reuse the first verified order snapshot ID so shared material scopes are mined once per batch.
SNAPSHOT_ID="$(python3 - "$REPORT_ROOT/1030901/latest.json" <<'PY'
import json, sys
from pathlib import Path
try:
    value = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")).get("snapshot_id")
    print(value or "")
except Exception:
    print("")
PY
)"
if [[ -z "$SNAPSHOT_ID" ]]; then
  SNAPSHOT_ID="$(date -u +%Y%m%dT%H%M%SZ)"
fi

# Exact approved ZP01 scope, grouped and executed sequentially by plant.
ORDERS=(
  "1030901 1020"
  "1031075 1020"
  "1031479 1020"
  "1031464 1020"
  "1031668 1020"
  "1031669 1020"
  "1031364 6730"
  "1031542 6730"
  "1031638 6730"
  "1031652 6730"
)

for entry in "${ORDERS[@]}"; do
  read -r order plant <<< "$entry"
  report_dir="$REPORT_ROOT/$order"
  log_file="$RUN_ROOT/logs/$order.log"
  mkdir -p "$report_dir"

  if [[ -s "$report_dir/latest.json" ]] && python3 - "$report_dir/latest.json" "$order" <<'PY'
import json, sys
from pathlib import Path
try:
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    has_snapshot = bool(data.get("snapshot_id"))
    reusable = has_snapshot and not data.get("source_errors") and not data.get("incomplete_streams")
    raise SystemExit(0 if str(data.get("order_no")) == sys.argv[2] and reusable else 1)
except Exception:
    raise SystemExit(1)
PY
  then
    printf '%s\tSKIPPED_EXISTING_REPORT\t%s\n' "$order" "$plant" >> "$RUN_ROOT/summary.tsv"
    continue
  fi

  printf 'START\t%s\t%s\t%s\n' "$order" "$plant" "$(date -Is)" >> "$RUN_ROOT/summary.tsv"
  (
    cd "$ROOT"
    export MR_MINING_AUTHENTICATED_CLINE_DISPATCH=1
    export MR_MINING_ALLOW_EXPLICIT_ZP01_ORDER=true
    export MR_MINING_ORDER_NO="$order"
    export MR_MINING_PLANT="$plant"
    export MR_MINING_SNAPSHOT_ID="$SNAPSHOT_ID"
    export MR_MINING_REPORT_DIR="$report_dir"
    export MES_MCP_ES_ENABLED=true
    uv run python scripts/material-readiness-mining/runner.py
  ) >"$log_file" 2>&1
  rc=$?
  printf 'FINISH\t%s\t%s\t%s\t%s\n' "$order" "$plant" "$rc" "$(date -Is)" >> "$RUN_ROOT/summary.tsv"
done

cat "$RUN_ROOT/summary.tsv"
