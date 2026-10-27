#!/usr/bin/env bash
# MES MCP — final validation, activation, and live verification.
# Run on FVN-ML-001 as jason_nguyen.
#
# Preserves existing worktree changes and secrets.
# Does not commit, push, deploy code, or write production data.
# Restarts only mes-mcp-http.service after all preflight checks pass.

set -Eeuo pipefail
umask 077

MES_REPO="/home/jason_nguyen/mes-mcp"
KNOWLEDGE_REPO="/home/jason_nguyen/mes-anything"
SERVICE="mes-mcp-http.service"
MCP_URL="http://127.0.0.1:8000/mcp"
LOG_DIR="${HOME}/mes-mcp-validation"
TIMESTAMP="$(date +%Y%m%d-%H%M%S)"
LOG_FILE="${LOG_DIR}/activation-${TIMESTAMP}.log"

mkdir -p "$LOG_DIR"
chmod 700 "$LOG_DIR"
exec > >(tee -a "$LOG_FILE") 2>&1

trap 'rc=$?; echo; echo "[ERROR] Script failed at line ${LINENO}; exit=${rc}"; echo "[INFO] Log: ${LOG_FILE}"; exit "$rc"' ERR

section() {
    printf '\n\n========== %s ==========\n' "$1"
}

die() {
    echo "[FAIL] $*"
    exit 1
}

section "1. Environment and repository validation"

[[ "$(hostname -s)" == "FVN-ML-001" ]] ||
    die "Expected FVN-ML-001; current host is $(hostname -s)"

[[ "$(id -un)" == "jason_nguyen" ]] ||
    die "Run this script as jason_nguyen."

[[ -d "$MES_REPO/.git" ]] ||
    die "MES MCP Git repository not found: $MES_REPO"

[[ -d "$KNOWLEDGE_REPO" ]] ||
    die "Knowledge project directory not found: $KNOWLEDGE_REPO"

cd "$MES_REPO"

echo "Host: $(hostname -s)"
echo "User: $(id -un)"
echo "MES repository: $MES_REPO"
echo "Knowledge repository: $KNOWLEDGE_REPO"
echo "Log: $LOG_FILE"

section "2. Preserve and inspect current work"

git status --short
echo
echo "--- MES MCP diff summary ---"
git diff --stat

echo
echo "--- Untracked files ---"
git ls-files --others --exclude-standard

echo
echo "--- Ensure no whitespace errors ---"
git diff --check

# Intentionally do not clean, reset, stash, commit, or checkout files.
# Existing uncommitted changes are preserved.

section "3. Run the complete MES MCP test suite"

uv run pytest -q

section "4. Compile updated Python modules"

python3 -m compileall -q \
    src/mes_mcp/connectors/oracle_mes.py \
    src/mes_mcp/tools/oracle_mes.py \
    src/mes_mcp/guardrails.py

echo "[PASS] Python compilation"

section "5. Ruff check, if installed"

if uv run --no-sync ruff --version >/dev/null 2>&1; then
    uv run --no-sync ruff check \
        src/mes_mcp/connectors/oracle_mes.py \
        src/mes_mcp/tools/oracle_mes.py \
        src/mes_mcp/guardrails.py
else
    echo "[WARN] Ruff is unavailable in the existing environment."
    echo "[WARN] Skipping Ruff without installing packages or changing dependencies."
fi

section "6. Validate knowledge-sync policy"

cd "$KNOWLEDGE_REPO"

python3 -m unittest tests.test_knowledge_sync_policy -v

section "7. Verify knowledge-sync dry run"

python3 scripts/knowledge-sync/sync.py --dry-run

echo
echo "--- Knowledge-sync manifest ---"

python3 - <<'PY'
import json
from pathlib import Path

path = Path("/home/jason_nguyen/mes-anything/knowledge/manifests/sync-state.json")

if not path.is_file():
    raise SystemExit(f"[FAIL] Manifest not found: {path}")

data = json.loads(path.read_text(encoding="utf-8"))
print("Manifest status:", data.get("status"))
print("Last run:", data.get("run_at"))
print("Source count:", len(data.get("sources", {})))

if data.get("status") not in {"completed", "completed-no-change"}:
    raise SystemExit("[FAIL] Knowledge sync manifest is not in a successful state.")

records = data.get("anythingllm", {}).get("records", {})
for name, record in records.items():
    print(
        f"AnythingLLM {name}: "
        f"{record.get('status', 'unknown')}"
    )
PY

cd "$MES_REPO"

section "8. Verify systemd user-service access"

UID_NUM="$(id -u)"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/${UID_NUM}}"

if [[ -z "${DBUS_SESSION_BUS_ADDRESS:-}" ]] &&
   [[ -S "${XDG_RUNTIME_DIR}/bus" ]]; then
    export DBUS_SESSION_BUS_ADDRESS="unix:path=${XDG_RUNTIME_DIR}/bus"
fi

systemctl --user status "$SERVICE" --no-pager

echo
echo "--- Service configuration ---"
systemctl --user show "$SERVICE" \
    --property=LoadState \
    --property=ActiveState \
    --property=SubState \
    --property=MainPID \
    --property=ExecStart

section "9. Final pre-restart checks"

systemctl --user is-active --quiet "$SERVICE" ||
    die "$SERVICE is not active; refusing automatic recovery or configuration changes."

git diff --check

echo "[PASS] All required preflight checks passed."
echo "[INFO] Restarting only $SERVICE."

section "10. Restart MES MCP"

systemctl --user restart "$SERVICE"

systemctl --user is-active --quiet "$SERVICE" ||
    die "$SERVICE did not return to active state."

echo "[PASS] MES MCP service is active."

section "11. Wait for MCP endpoint"

READY=0

for attempt in $(seq 1 30); do
    if curl --silent --show-error \
        --connect-timeout 2 \
        --max-time 4 \
        -o /dev/null \
        "$MCP_URL" 2>/dev/null; then
        READY=1
        echo "[INFO] MCP endpoint is responding."
        break
    fi

    sleep 2
done

[[ "$READY" -eq 1 ]] ||
    die "MCP endpoint did not respond within 60 seconds."

section "12. Verify MCP initialization and registered tools"

python3 - <<'PY'
import json
import urllib.error
import urllib.request

URL = "http://127.0.0.1:8000/mcp"
SESSION_ID = None
REQUEST_ID = 1001


def request(method, params=None, notification=False):
    global SESSION_ID, REQUEST_ID
    body = {"jsonrpc": "2.0", "method": method}
    if not notification:
        body["id"] = REQUEST_ID
        REQUEST_ID += 1
    if params is not None:
        body["params"] = params

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-03-26",
    }
    if SESSION_ID:
        headers["Mcp-Session-Id"] = SESSION_ID

    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            SESSION_ID = response.headers.get("Mcp-Session-Id", SESSION_ID)
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"[FAIL] {method}: HTTP {exc.code}: {detail[:1200]}") from exc

    if notification:
        return None
    if not raw.strip():
        raise SystemExit(f"[FAIL] {method}: empty MCP response")

    # Streamable HTTP commonly returns SSE frames beginning with `event: message`.
    messages = []
    data_lines = []
    for line in raw.splitlines():
        if line.startswith("data:"):
            data_lines.append(line[5:].strip())
        elif not line.strip() and data_lines:
            messages.append("\n".join(data_lines))
            data_lines = []
    if data_lines:
        messages.append("\n".join(data_lines))

    if messages:
        parsed = [json.loads(item) for item in messages if item]
        result = next((item for item in parsed if item.get("id") == body.get("id")), None)
        if result is None:
            raise SystemExit(f"[FAIL] {method}: no JSON-RPC response for id {body.get('id')}")
    else:
        result = json.loads(raw)

    if "error" in result:
        raise SystemExit(f"[FAIL] {method}: {json.dumps(result['error'])}")
    return result.get("result", {})


initialized = request(
    "initialize",
    {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "mes-mcp-final-validation", "version": "1.0.0"},
    },
)
print("Initialize successful.")
print("Server:", initialized.get("serverInfo"))
print("Protocol:", initialized.get("protocolVersion"))
request("notifications/initialized", notification=True)
result = request("tools/list")
tools = result.get("tools", [])
names = {item.get("name") for item in tools}
print(f"Registered tools: {len(tools)}")
required = {
    "oracle_mes_order_research",
    "oracle_mes_find_orders_by_part",
    "oracle_mes_resolve_so_routing",
    "oracle_mes_resolve_so_genealogy",
    "oracle_mes_so_material_transfer",
    "sap_material_readiness_order_discovery",
    "sap_quality_release_evidence",
    "oracle_mes_kanban_layout_evidence",
    "oracle_mes_read_only_query",
    "sap_query_job_start",
    "sap_query_job_status",
    "sap_query_job_result",
}
missing = sorted(required - names)
for name in sorted(required & names):
    print(f"[PASS] Registered: {name}")
if missing:
    print("[FAIL] Missing expected tools:", ", ".join(missing))
    raise SystemExit(1)
legacy = {"sap_query", "sap_query_metadata", "sap_query_allowed_objects"}
unexpected = sorted(legacy & names)
if unexpected:
    print("[FAIL] Legacy SAP query wrappers must remain absent:", ", ".join(unexpected))
    raise SystemExit(1)
print("[PASS] Unified read-only query and bounded background query tools are registered; legacy SAP query wrappers remain absent.")
PY

section "13. Inspect service logs"

systemctl --user --no-pager --lines=80 status "$SERVICE"

echo
echo "--- Recent journal entries ---"
journalctl --user \
    -u "$SERVICE" \
    --since "-5 minutes" \
    --no-pager \
    -n 100

section "14. Final source integrity"

cd "$MES_REPO"

git diff --check

echo
echo "--- Final Git status ---"
git status --short

echo
echo "--- Final diff summary ---"
git diff --stat

echo
echo "--- Knowledge project status ---"
if git -C "$KNOWLEDGE_REPO" rev-parse --show-toplevel >/dev/null 2>&1; then
    git -C "$KNOWLEDGE_REPO" status --short
else
    echo "[INFO] $KNOWLEDGE_REPO is a project directory, not a Git worktree; leaving its files untouched."
fi

section "15. Completion"

echo "[PASS] MES MCP validation and activation script completed."
echo "[INFO] MES MCP service: $SERVICE"
echo "[INFO] MCP endpoint: $MCP_URL"
echo "[INFO] No commit, push, or Local Cline restart was performed."
echo "[INFO] Review the worktree diffs before deciding whether to commit."
echo "[INFO] Log saved at: $LOG_FILE"
