# MES MCP Authentication, LiteLLM and Material Readiness — Historical Follow-up Tasks

**Supersession notice (2026-11-16):** This is a dated diagnostic note. The standalone SAP MCP entry is not an active service boundary and must not be revived; SAP tools are hosted inside the unified MES MCP. Current runtime/service state must be checked separately before any operational action.

Date: 2026-10-17 (Asia/Ho_Chi_Minh)
Host: FVN-ML-001

## Verified during read-only inspection

- Unified MES MCP is configured for `stdio` in `/home/jason_nguyen/mes-mcp/.env` and in the Cline runner MCP settings. Its local HTTP MCP endpoint is on `127.0.0.1:8000`; a FastMCP client successfully listed the registered tools without an HTTP bearer token. The endpoint is loopback-bound, not a remote network listener. Treat it as a local trust boundary; do not expose it externally without an explicit authentication design.
- The listener on `127.0.0.1:8765` is Local Cline MCP, not MES MCP. Its `/mcp` endpoint returns HTTP 401 without a bearer token; the socket-proxy port `8766` forwards to `10.100.10.156:8765`. Do not conflate Local Cline MCP authentication with MES MCP transport.
- LiteLLM config: `/home/jason_nguyen/.config/litellm/config.yaml` (mode 0600), `general_settings.master_key` references an environment variable. Its environment file is also mode 0600. No secret values belong in this note or logs.
- LiteLLM on `127.0.0.1:4000`: `/v1/models` returned 401 without credentials and 200 with the configured master key; the `LITELLM_API_KEY` configured in MES MCP `.env` also returned 200. A minimal authenticated Chat Completions request to model `agent` returned 200. The config advertises 10 models.
- LiteLLM `mcp_servers.local_cline` uses bearer-token auth via the `CLINE_MCP_TOKEN` environment reference. `mcp_servers.mes_mcp` targets `http://127.0.0.1:8000/mcp` without a separate bearer token; this is loopback-only.
- Two LiteLLM processes exist. PID 2963943 listens on `127.0.0.1:4000`; PID 6608 has a listener on `0.0.0.0:10224`. The auxiliary listener returned 401 for `/health` and `/v1/models` without credentials, while `/health/liveliness` returned 200. The reason for the second process/listener and whether port 10224 should be reachable from the LAN still need owner/config review; do not kill/restart either process during diagnosis.
- `systemctl --user` could not connect to the user bus in the inspected remote shell, so it did not establish service-manager status. No service or config changes were made.
- MES MCP live SAP DB-link probe previously returned `HEALTHY` for `S4`; this verifies only the tested query, not all SAP sources or authentication for unrelated services.

## Outstanding tasks (ordered)

### A. Authentication and LiteLLM

- [ ] Trace how the MES MCP HTTP/stdio transport is launched in production and document the actual boundary: local stdio trust, loopback HTTP, and any reverse/socket proxy. Keep port 8000 loopback-only unless a reviewed authentication mechanism is introduced.
- [ ] Verify the active MES MCP process actually receives the intended `LITELLM_API_KEY` environment variable without printing it; retain a safe end-to-end model invocation test through the MES MCP model runtime.
- [ ] Reconcile the two LiteLLM processes and listeners (`127.0.0.1:4000` and `0.0.0.0:10224`). Identify the parent/supervisor and purpose of 10224, review exposure policy, and only then propose any change. No kill/restart yet.
- [ ] Validate that LiteLLM's `local_cline` MCP connector still uses bearer auth and only the approved tool allowlist; confirm `mes_mcp` connector remains loopback-only and does not accidentally create a direct DB/SAP path.
- [ ] Inspect LiteLLM auth/error logs for the previously observed 401 without recording request tokens or other secrets. Do not rotate/change secrets unless explicitly authorized and backed by evidence.
- [ ] Establish a repeatable non-secret smoke test: unauthenticated LiteLLM API request must be rejected; authenticated model-list and minimal model-call must pass; authenticated Local Cline MCP status must pass; MES MCP read-only query remains the only approved live MES/SAP data route.

### B. Worker tool selection and registration

- [ ] Distinguish runtime registration from worker selection. MES MCP currently registers `oracle_mes_read_only_query`, `sap_query`, `sap_query_metadata`, `sap_query_allowed_objects`, and domain readiness tools; do not claim these were deleted/disabled.
- [ ] Inspect the actual worker tool-selection/allowlist implementation and tests. For live MES/SAP facts, enforce `oracle_mes_read_only_query` through unified MES MCP only; use `mes_rag_search` as interpretation context where required. SQL builder may construct SQL but must not execute it.
- [ ] Audit runner configuration for the standalone `sap-mcp` entry. Confirm it cannot be selected by workers or bypass unified MES MCP; preserve the existing config until the runtime path and dependencies are understood.

### C. Material Readiness evidence gaps

- [SUPERSEDED by Admin Rule 2026-10-18] Do not verify or require an SO → SAP `AUFNR` identity bridge. SO/`ORDER_NO` and `AUFNR` are the same production-order identifier with formatting differences. Independently verify RESB demand completeness using bounded, deterministic pages; this is not a bridge-cardinality task.
- [ ] Validate `SAPSR3.RESB@S4` metadata, reservation semantics, deletion/final-issue flags, quantity/UOM fields, plant, and need date over multiple bounded live cases. A missing bridge/page or empty result is `UNVERIFIED`, not zero demand.
- [ ] Find and verify order/component-level PO allocation evidence. Matching PO by material alone is not allocation proof; do not use `WANTEDDATE` as ETD/ETA.
- [ ] Find and verify eligible stock by plant/storage location/batch/status; reconcile GR and reversals, blocked/quality stock, and IQC usage decision. Do not claim readiness until quantity, UOM and supply-by-need-date reconcile.
- [ ] Keep MES material issue, transfer history, staging/fulfillment views and MI sources excluded from the overall Material Readiness calculation per current Admin Rule. Any separately approved staging evidence must remain a separate evidence scope.
- [ ] Keep final overall status `UNVERIFIED` until the required denominator, allocation, stock, GR/reversal, quality release, UOM and date evidence are independently validated.

## Safety and change policy

- Use Remote Desktop Commander on FVN-ML-001 for authorized inspection and Local Cline/MES MCP for approved workflows.
- Live MES/SAP data must use the unified MES MCP `oracle_mes_read_only_query` path with read-only `SELECT`/`WITH` and approved source rules. No direct Oracle/SAP clients, shell DB access, standalone SAP MCP bypass, production writes, materialized-view refreshes, secret disclosure, or unapproved service/config changes.
- Preserve pre-existing dirty/untracked work. Do not commit, push, rotate secrets, or restart services without explicit authorization and a verified plan.
