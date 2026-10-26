# Research Service Implementation Checkpoint — 2026-10-25

## Scope and safeguards
Work is in /home/jason_nguyen/mes-mcp on FVN-ML-001. Pre-existing dirty changes were preserved. No production query was executed, no service/configuration was changed, and no restart, deployment, commit or push was performed.

## Implementation
- Added src/mes_mcp/services/research_service.py: persistent SQLite job state, immutable initial plan preview, one-time approval token, ordered bounded steps, result checkpoints, event trail, completion checks, cancellation and recovery.
- Approval token hashes the job identity, objective, criteria, initial SQL/binds, row/time limits, step budget and guardrail declaration. Approval is for one job only; it is not global permission for future jobs.
- Added model-runtime follow-up planning. Once approved initial steps complete, the configured planner can propose follow-up SQL under a hard 12-step cap. Follow-up SQL is treated as untrusted and passes the existing SELECT/WITH, SAP source, bind, row-limit and timeout checks before execution.
- Serialized research jobs inside each service instance to prevent overlapping reads; restart recovery resumes only previously approved jobs.
- Added/updated SAP-bundle tools: mes_research_job_create, mes_research_job_approve, mes_research_job_status, mes_research_job_result, mes_research_job_resume, mes_research_job_cancel and mes_research_job_events.
- Added tests/test_research_service.py and updated docs/MES_RESEARCH_SERVICE.md.
- Execution and model-driven follow-up planning remain disabled unless MES_MCP_RESEARCH_EXECUTION_ENABLED=true is explicitly configured. That setting has not been changed.

## Verification
- Targeted tests: 19 passed, including one-time plan-token approval, automatic follow-up planning, restart recovery of previously approved jobs, and serialized query execution.
- Python compileall: passed.
- git diff --check: passed.
- Full suite: 331 passed. The six EKET regression failures were caused by stale test mocks that omitted the now-required complete RESB evidence contract; the mocks were updated to include verified source status, pagination completeness and non-truncated scope. Production connector logic was not weakened or bypassed.
- Ruff is unavailable in the project environment (uv run ruff could not spawn the executable).

## Runtime status
- Existing MCP process was observed earlier running the pre-edit source. It has not been restarted; the new tools are not verified active in runtime.
- No production data was queried by these changes/tests.
- Material Readiness remains UNVERIFIED until all domain-specific demand, allocation, eligible-stock, GR/reversal, QM, UOM, need-date and MES fulfillment evidence gates pass.
- A job's COMPLETED status means its configured checks passed only; it cannot override Material Readiness evidence rules.

## Runtime activation and MCP smoke test — 2026-10-25 19:24 +07
- With explicit user authorization, set `MES_MCP_RESEARCH_EXECUTION_ENABLED=true` in `/home/jason_nguyen/.config/mes-mcp/http.env` (mode remains `0600`) and restarted `mes-mcp-http.service` through the user systemd manager. No secrets or existing `.env` values were replaced.
- Verified service state `active/running`, new PID `2399627`, listener `127.0.0.1:8000`, and the running process environment contains the execution flag.
- Streamable HTTP MCP handshake passed: `initialize` returned HTTP 200, `notifications/initialized` returned HTTP 202, and `tools/list` returned 124 tools including all seven `mes_research_job_*` lifecycle tools plus `mes_research_sap_metadata`.
- End-to-end lifecycle smoke test through MCP: created a clearly labelled smoke-test job (creation executed no SQL); a deliberately invalid approval token returned `APPROVAL_REJECTED`; status remained `AWAITING_APPROVAL` with `approved=0`; audit events recorded creation and rejection; cancellation moved the job and pending step to `CANCELLED`. Final status confirmed cancellation.
- No SQL was approved or executed and no production business data was queried during smoke testing. The temporary smoke-test job remains in durable audit history as `CANCELLED`.
- Post-activation verification: full suite `uv run pytest -q --tb=short` passed (331 tests); targeted research/query-job/tool-registry suite passed (19 tests); `git diff --check` passed. Runtime tool registration is verified, but actual query execution has intentionally not been smoke-tested until a specific bounded SQL plan is explicitly approved.
- No commits, pushes, deployment or production data writes were performed. Existing dirty worktree changes were preserved.

## Approved live executor smoke test outcome — 2026-10-25
- User explicitly approved job `663abe717e6a4d8c986fd792aa1a0b67` and the exact single SQL/bind/limit/timeout plan. Before approval, verified the persisted SQL was exactly `SELECT :probe AS SMOKE_TEST FROM DUAL@S4`, bind `probe=MES_MCP_RESEARCH_SMOKE_20261025`, limit `1`, timeout `5000 ms`, one step, and status `AWAITING_APPROVAL` with `approved=0`.
- Reconstructed the approval token from the immutable persisted plan via `ResearchService._approval_token(job_id)` and asserted every plan field before calling `mes_research_job_approve` once. MCP returned `QUEUED`; audit events recorded `JOB_APPROVED` with `approval_count=1`, then `STEP_STARTED`.
- Worker executed only the approved probe. It failed with `DPY-4011: the database or network closed the connection; socket timed out while recovering from previous socket timeout`. Persisted result was `result_status=UNVERIFIED`, `count=0`, empty rows and `read_only=true`. Final job status is `BLOCKED`; step status is `FAILED`. This is a connection/timeout failure, not evidence that the database link is absent or that there is no data.
- Verified `mes_research_job_status`, `mes_research_job_result`, and `mes_research_job_events` for this job after completion. No retry, no additional SQL, no other production query, and no follow-up planner execution was triggered. Job remains blocked pending a separately approved recovery/diagnostic plan.

## Post-failure diagnostics — 2026-10-25
- Inspected the running process and system journal without issuing SQL. MCP process `2399627` remains alive and listening on `127.0.0.1:8000`; the system journal confirms the MCP HTTP requests completed normally at the transport layer.
- Observed one established TCP session from the MCP process to Oracle listener `10.100.10.80:1521`. This only proves a socket is established; it does not prove that Oracle round-trips are healthy.
- Re-read the persisted local SQLite research-job record (not the production database): job `663abe717e6a4d8c986fd792aa1a0b67` remains `BLOCKED`, approved once, step `FAILED`, timeout `5000 ms`, with the same `DPY-4011` error. The server journal does not contain the driver exception; the detailed failure is preserved in the job result/event store.
- The executor delegates through `sap_oracle._sap_rows` to the existing unified `oracle_mes.read_only_query` and shared pool; the actual cursor call uses `conn.call_timeout`. The approved `DUAL@S4` probe is treated as a DUAL probe, so the requested 5000 ms timeout remained 5000 ms. No evidence yet distinguishes a short timeout from a stale/broken Oracle session or an upstream network/database issue.
- A Remote Desktop Commander shell invocation of `systemctl --user` failed with `Failed to connect to bus: No medium found`; this is a shell-session user-bus limitation, not evidence that the MCP service is down. Process and listener checks independently confirm it is running. No service restart or configuration change was attempted.
- No retry, no further SQL, no metadata/DDIC query, no raw Oracle client, and no direct database shell was used. Next recovery gate: recover/verify the authenticated Local Cline/MES MCP dispatch path, then present a narrowly bounded diagnostic plan and obtain approval for any new production SQL before executing it. Material Readiness remains `UNVERIFIED`.

## Local Cline dispatch recovery telemetry — 2026-10-25
- The existing Local Cline MCP process `1257095` is alive and listening on `10.100.10.156:8765`; no restart was attempted.
- Its system journal shows repeated `GET /mcp` responses of `401 Unauthorized` roughly once per minute, alongside session idle-timeout messages. One nearby `POST /mcp` returned `200 OK`, so the log does not establish that every client request is unauthenticated; the caller and request headers must be identified before changing anything.
- Source inspection confirms the HTTP middleware requires `Authorization: Bearer <CLINE_MCP_TOKEN>` on all HTTP paths except `/health`. The running process has `CLINE_MCP_TOKEN`, and its value matches the `.env` value (comparison performed without printing the secret); token aliases are also present. This does not prove that the external caller sends the expected header.
- The user's VS Code `mcp.json` does not contain a Local Cline MCP endpoint; it only lists unrelated remote MCP entries. No client configuration or secret was modified.
- A safe authenticated HTTP handshake attempt was not completed; no task was dispatched. Continue by identifying the actual authorized caller/bridge and verifying its configured bearer-header source without exposing or rotating secrets. Until a non-production dispatch test succeeds, Local Cline dispatch remains UNVERIFIED.


## Continue-through-blockers plan — 2026-10-25

A blocked dependency is a work queue, not a terminal state. Continue independent, read-only/offline work while keeping unsafe or unapproved operations gated.

### Workstream A — Local Cline dispatch recovery (no production SQL)
1. Keep the existing Local Cline MCP process running; do not rotate or print tokens.
2. Identify which client is issuing periodic unauthenticated `GET /mcp` requests. The middleware requires `Authorization: Bearer <CLINE_MCP_TOKEN>`; the process token matches the local `.env` value, but that does not identify the caller.
3. Inspect existing task/card state through the authorized Local Cline workflow before creating anything. Do not create duplicate Kanban cards or overlapping tasks.
4. Verify a harmless read-only status/tool-list operation through the existing authenticated client. Only after that succeeds, dispatch a small non-production/offline task and independently inspect its result and worktree.
5. If dispatch still fails, capture the exact HTTP status and sanitized caller/config evidence; continue offline source review and tests rather than repeatedly retrying.

### Workstream B — Oracle transport diagnosis (no query retry yet)
1. Preserve job `663abe717e6a4d8c986fd792aa1a0b67` as `BLOCKED/UNVERIFIED`; do not resume or re-approve it.
2. Use existing service/job logs and process/socket telemetry first. Distinguish TCP listener reachability from a successful Oracle round trip.
3. Through the authorized connector code path, inspect pool acquisition, stale-connection handling, call timeout, cache single-flight error persistence, and cleanup behavior. Add offline regression tests if a reproducible defect is found.
4. Do not change production service configuration, pool sizing, timeout policy, secrets, or restart the service without separate authorization.
5. Before any new production SQL, recover the exact previously approved statement/binds or present a replacement plan with exact SQL, binds, source, scope, order/cursor, row limit, timeout, and expected completion evidence for explicit approval.

### Workstream C — Material Readiness evidence, independent of the failed probe
1. Continue reconciling existing captured evidence for order `000001030275`; do not re-run already captured queries.
2. Keep the three October PO/batch chains separate from older receipts. Preserve MATDOC/MDOC_CP semantics and do not net raw rows without document/item/stock-bucket reconciliation.
3. Remaining evidence gates: full bounded movement/reversal chain; receipt-specific QM usage-decision to actual stock posting; current eligible stock across applicable special-stock categories; PO/item/schedule/history and delivery links; order-specific demand allocation, UOM conversion, and need-date coverage.
4. Investigate the known procurement projection discrepancy (MV_PURCHASE_ORDERS returned no rows while MATDOC had PO-linked movements) via offline source/definition inspection until an exact approved live metadata statement and callable unified MES MCP query path are available.
5. Maintain a per-gate ledger with evidence source, query scope/date, completeness/pagination status, errors, and explicit unknowns. No timeout, empty page, or projection mismatch is a shortage verdict.

### Work completed in this continuation
- Reconfirmed MES MCP and Local Cline MCP processes/listeners are alive.
- Confirmed the approved research job remains blocked after one failed probe; no retry or additional SQL was run.
- Confirmed repeated Local Cline `GET /mcp` 401s and inspected the bearer-auth middleware without revealing token values. Caller identity remains unresolved.
- Appended this continuation plan so subsequent work can proceed in parallel rather than treating either blocker as completion.


## 2026-10-26 — Follow-up planner response parsing recovery

- Reproduced the saved research-job blocker from `b5d7a819b1c84ac8b5c81e5857735619`: step 0 remains completed; follow-up planning failed when `plan_research_follow_up` parsed an empty/malformed model response with raw `json.loads`.
- Added `_parse_research_planner_response` in `src/mes_mcp/tools/sap.py`. It accepts strict JSON objects and complete plain/JSON Markdown fences, and explicitly rejects empty output, malformed JSON, unterminated/unsupported fences, non-object output, and invalid `done`/`steps` fields. The planner makes one bounded retry with a corrective prompt after a parse/shape failure; a second invalid response still fails closed instead of being treated as complete or inventing SQL.
- Added deterministic coverage in `tests/test_research_planner_response.py` for valid plain JSON, valid fenced JSON, empty output, malformed JSON, unterminated fences, and invalid shapes.
- Verification: `uv run pytest tests/test_research_planner_response.py tests/test_research_service.py -q` — **18 passed**; `uv run python -m compileall -q src/mes_mcp` — passed; `git diff --check` — passed.
- Runtime was not restarted/reloaded and no production query was run during this code recovery. The persistent job remains blocked until the updated planner code is loaded and the existing approved job is resumed. Do not rerun completed step 0. After reload, resume only job `b5d7a819b1c84ac8b5c81e5857735619`; continue under its existing 12-step budget, SELECT/WITH/source/bind/row/time guardrails, and record each verified step. Overall Material Readiness remains **UNVERIFIED**.

- Broader regression check `uv run pytest tests/test_sap_mcp.py tests/test_research_planner_response.py tests/test_research_service.py -q` produced **80 passed, 1 failed**. The failure is `UnifiedReadOnlyQueryToolTests.test_page_limit_is_bounded_and_where_keyword_must_be_real`: the existing read-only query tool currently permits `limit=501` even when `WHERE` appears only in a comment, contrary to that test's expected 500-row cap. This path is separate from the planner parser change; do not treat the broader suite as green. A surgical edit to the limit-cap line was blocked by the remote edit safety layer, so the mismatch remains unresolved and is recorded rather than bypassing the guardrail.
