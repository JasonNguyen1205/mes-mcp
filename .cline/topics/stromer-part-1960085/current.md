# Stromer part 1960085 — live MR discovery checkpoint
Updated: 2026-10-27 (Vietnam time)

## Scope and safety
- User requested live-data continuation for customer Stromer, part no. 1960085.
- All live business reads below used authenticated Local Cline → unified MES MCP `oracle_mes_read_only_query`; no direct DB clients or alternate transport.
- No production writes/status changes, service/config changes, deployment, commit or push.
- The previous MR case had two target orders (000001031260 and 000001031528); user has not identified which exact SAP order to close. No order was closed.
- Current task is customer/order discovery only. Do not infer a Stromer order or readiness verdict from material number alone.

## Live observation A — production-order item candidates
Source: SAPSR3.AFPO@S4 joined SAPSR3.AUFK@S4, left-joined VBAP/VBAK using AFPO.KDAUF/KDPOS. Client 500, exact MATNR `000000000001960085`, order by AUFNR/POSNR.
- Task: `task-46c58710ea01`
- Result: `VERIFIED`, count 35, page_may_be_incomplete=false, page_exhausted=true, scope_complete=false.
- All 35 returned rows are order type ZP01 at plant 6730; all AFPO.KDAUF values are null and the sales-item/customer fields joined through that link are null.
- Four rows have LOEKZ='X': AUFNR 000001009023 (PSMNG 999), 000001009025 (1026), 000001009038 (2000), 000001009039 (2000). Preserve these raw flags and exclude only after verifying the applicable order-status rule.
- Exact AUFNR candidates returned:
  000000258343, 000001001186, 000001001388, 000001001595, 000001003173, 000001004456, 000001005551, 000001006273, 000001006457, 000001006861, 000001008244, 000001008262, 000001008586, 000001008819, 000001009023, 000001009025, 000001009038, 000001009039, 000001014707, 000001015989, 000001017477, 000001017717, 000001018191, 000001018833, 000001019831, 000001020572, 000001021023, 000001022343, 000001022620, 000001025451, 000001025788, 000001026336, 000001028876, 000001029932, 000001031137.
- The page is exhausted for this exact AFPO material query, but scope_complete=false; do not call this a global production-order inventory. Customer identity and current order status/date milestones have not yet been verified.

## Live observation B — sales-order items for the same material
Source: SAPSR3.VBAP@S4 joined SAPSR3.VBAK@S4 by MANDT/VBELN, client 500, exact MATNR `000000000001960085`, order by VBELN/POSNR.
- Task: `task-06398b1c66a8`
- Result: `VERIFIED`, count 53, page_limit 1000, page_may_be_incomplete=false, page_exhausted=true, scope_complete=false.
- 17 distinct sales-document numbers were returned (range 0002103905 through 0060002337).
- Sold-to customer ID distribution:
  - KUNNR 0001805905: 46 rows across 22 distinct documents; document types G2/PGA2/PRE2/ZTA; plants 1020 and 6730; ERDAT range 2023-01-06 to 2026-08-24.
  - KUNNR 1805905L1: 2 rows, sales document 0002103905, type ZTA, plant 6730, ERDAT 2023-01-06.
  - KUNNR 0001806212: 1 row, document 0060001138, type PRE2, plant 1020.
  - KUNNR 0002552257: 1 row, document 0023001637, type ZMUS, plant 1020.
  - KUNNR 0006000020: 1 row, document 0023002248, type ZTA, plant 6730.
  - KUNNR 0030001965: 1 row, document 0023016759, type ZTA, plant 6730.
  - KUNNR VB0002: 1 row, document 0020001094, type ZAG, plant 1020.
- VBAK.KTEXT was null in the returned rows. The KUNNR values alone do not establish which customer is Stromer.

## Customer-name mapping blocker
- Metadata calls for KNA1 through sap_object_columns returned UNVERIFIED; catalog mode specifically reported that KNA1 is not in the approved metadata-discovery set. No KNA1 business-row query was run.
- VBPA metadata also returned UNVERIFIED. Do not use an unverified join path or infer customer name from the dominant KUNNR.
- To proceed, obtain the Stromer KUNNR from the user or separately authorize a scoped addition of KNA1 to the approved metadata-discovery set, followed by schema verification and the exact read-only customer-name lookup. Do not change allowlists/configuration without that separate authorization.

## Next gates after customer identity is resolved
1. Verify customer identity against the sold-to customer master / authorized partner source.
2. Join the verified Stromer sales/customer relationship to the production order using verified keys; AFPO.KDAUF is null for all 35 candidates, so this path is not sufficient.
3. Query current order status and the confirmed `TRACE.MV_PP_ORDER` date milestones (GSTRP/GLTRP/GSTRS/GLTRS) for candidate orders. Do not use the legacy discovery wrapper that hard-codes order-prefix/length exclusions.
4. Select the relevant open production order only after customer, status and milestone evidence are confirmed.
5. Run the MR gates for that exact order: complete RESB demand, order-component allocation, eligible stock, receipt/reversal lifecycle, QM disposition, UOM and supply-by-need-date.
6. Keep overall readiness UNVERIFIED until every mandatory gate reconciles.

## Pending clarification
- Which exact order from the previous MR case should be closed: AUFNR 000001031260 or 000001031528 (or another order)? Clarify whether “close” means closing the SAP production order or closing the MR review/task. Current live-data authorization is read-only; no SAP order status change has been performed.


## Clarification and continuation attempt — 2026-10-27
- The user clarified that the instruction meant pausing/stopping queries for the previous production-order cases; it did not mean changing or closing an SAP production order. The prior cases are paused for this task.
- Current target: identify one AUFNR for material 1960085 that has not started production.
- A new Local Cline CLI run was attempted from /home/jason_nguyen/mes-mcp after confirming there were no active RDC terminal sessions. It failed before starting any agent work or executing a live query: Cline Credits balance was insufficient ($0.01; request ID qhvuIPnfjFCNeeAmelTTjQuvwyBaTIAO).
- No additional live query was executed by this attempt. The earlier 35 AFPO candidates are not sufficient by themselves to prove that any candidate has not started production; the query had scope_complete=false, and execution evidence/status still needs to be verified.
- No SAP order was closed; no production data, service, configuration, secret, deployment, or git state was changed by this attempt.
- Next step: restore an authorized Local Cline dispatch path/credit balance, then resume the required live-read-only checks through unified MES MCP oracle_mes_read_only_query. Do not substitute direct DB access or infer “not started” from absent rows.


## KNA1 metadata allowlist change — 2026-10-27
- User explicitly authorized adding KNA1 to the allowlist so Stromer customer identity can be verified.
- Added `KNA1` to `SAP_METADATA_ONLY_OBJECTS`, included that set in `SAP_METADATA_OBJECTS`, and exposed the separate metadata-only list through `sap_allowed_objects`. KNA1 was intentionally not added to the curated `SAP_OBJECTS` business-object inventory.
- Added regression coverage asserting KNA1 is accepted by `_metadata_identifier`, included in the metadata discovery set, and absent from `SAP_OBJECTS`.
- Validation: `uv run pytest tests/test_sap_mcp.py tests/test_sap_object_columns_pagination.py tests/test_tool_registry_contract.py -q` → 76 passed; `git diff --check` passed.
- This is a source/worktree change only. The running MES MCP service was not restarted, so the allowlist change is not yet confirmed active in the live runtime. No live KNA1 metadata lookup or customer-name lookup has been run after this source change.
- Preserved unrelated pre-existing worktree edits, including existing changes in `src/mes_mcp/tools/sap.py`; no commit, push, deploy, production write, or service/config change was performed.


## SQL Builder removal and MR query attempt — 2026-10-27
- Removed the tracked Local Cline MCP module `src/local_cline_mcp/sql_builder.py` as requested. It was not registered from `server.py`; repository search now finds only a descriptive test prompt mentioning “SQL Builder,” not executable references. No unrelated Local Cline files were changed.
- Local Cline MCP validation: `uv run pytest -q --tb=short` → 408 passed; `git diff --check` passed. Worktree shows only the expected deletion plus pre-existing untracked `.cline/topics/`, `.env.bak-*`, and `smoke_result.txt`; those were preserved.
- Loaded SAP, Oracle, MES MCP and Material Readiness skill guidance. Started a focused read-only investigation via Cline using the configured LiteLLM route (not Cline Credits). The live tool `mes-mcp__sap_allowed_objects` returned the current runtime allowlist: KNA1 was still absent from `metadata_discovery_objects`, confirming the source-only KNA1 allowlist change has not loaded into the running service. No restart was attempted.
- Next attempted metadata verification call: `mes-mcp__sap_object_inventory(objects=["AFPO", "AUFK"], timeout_ms=30000)`. The tool call remained without a result for more than 60 seconds; no structured metadata rows or error status were returned. To avoid overlapping heavy requests and obey the no-restart rule, the agent process was stopped. No production business-row query was issued by this attempt.
- Current conclusion: no fresh AUFNR or MR verdict can be reported from this attempt. The prior 35 AFPO candidates remain historical scoped evidence only; none is newly verified as not started. Customer Stromer identity remains unverified because KNA1 is not active in the runtime. Resume only when the approved MES MCP metadata/query path responds; do not substitute direct DB access or claim READY_FOR_RELEASE/SHORTAGE.
- No SAP order was closed; no production data was written; no service/config/secret change, deployment, commit, push, or canonical knowledge sync occurred.
