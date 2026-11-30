
# Cycle 7 — Production Routing Discovery (2026-10-15T10:45Z)

**Objective:** Verify V_PRODUCTION_PLAN, LINECONTROL.LINE_LAST_STATE, and ORDER_COMPONENT_REQUIREMENTS presence across multiple independent orders sharing a common part number to determine if routing/state loading is universal or selective.

**Cases (3 eligible + 1 holdout):**
| Case | SO No. | Part No. | Source of Selection | Lifecycle Stage |
|------|--------|----------|---------------------|-----------------|
| A | 1027474 | 20007347 | oracle_mes_latest_packed_order (packed 2026-10-13) | Post-production completed |
| B | 1029956 | 20007347 | Same part, also packed (1509 units) | Post-production completed |
| C | 1027473 | 20007381 | oracle_mes_latest_packed_order candidate | Unknown (no packing found yet) |
| Holdout | — | 20007381 | Recent part with zero FINISHED_GOOD_PS rows | Negative control |

## Phase 1 — Schema Verification (all sources before live queries)

| Source | Tool | Verified | Columns Confirmed |
|--------|------|----------|-------------------|
| TRACE.V_PRODUCTION_PLAN | oracle_mes_schema / direct SELECT | ✓ | ORDER_NO, OPERATION_NO, DEPARTMENT, WORK_CENTER_DESCRIPTION, PLAN_START_TIME, PERCENT_DONE, WERKS, AUFNR |
| LINECONTROL.LINE_LAST_STATE | oracle_mes_schema (20 cols) | ✓ | ORDER_NO, OPERATION_NO, PART_NO, REVISED_QTY_DUE, PRODUCED_QTY, STATE, DEPARTMENT, WORK_CENTER_DESCRIPTION, FPY, QTY_FP, QTY_PASS, QTY_FAIL, PPH_ACTUAL, PPH_TARGET, LAST_UPDATE, ORDER_NO_WIP |
| TRACE.FINISHED_GOOD_PS | oracle_mes_schema (28 cols) | ✓ | CONTRACT, RELEASE_NO, SEQUENCE_NO, ORDER_NO, PART_NO, DATE_OF_PACKING, BARCODE, BOX_NUMBER, SERIAL_NUMBER, etc. No PACKED_UNITS col — helper tool projects it internally. |

## Phase 2 — Live Discovery Results

### Case A: SO 1027474 / Part 20007347
| Source | Tool Call | Row Count | Status |
|--------|-----------|-----------|--------|
| V_PRODUCTION_PLAN (routing) | oracle_mes_read_only_query (bind p_order_no=1027474) | **6 rows** | VERIFIED — routing loaded, 6 operations |
| LINECONTROL.LINE_LAST_STATE | oracle_mes_read_only_query (bind p_order_no=1027474) | **1 row** | VERIFIED — line state present at one operation |
| ORDER_COMPONENT_REQUIREMENTS | sap_order_component_requirements tool | **16 rows** | VERIFIED — 16 components loaded into MES |

### Case B: SO 1029956 / Part 20007347 (same part as A)
| Source | Tool Call | Row Count | Status |
|--------|-----------|-----------|--------|
| V_PRODUCTION_PLAN (routing) | oracle_mes_read_only_query (bind p_order_no=1029956) | **0 rows** | ANOMALOUS — same part, no routing |
| LINECONTROL.LINE_LAST_STATE | oracle_mes_read_only_query (bind p_order_no=1029956) | **0 rows** | ANOMALOUS — same part, no line state |

### Case C: SO 1027473 / Part 20007381
| Source | Tool Call | Row Count | Status |
|--------|-----------|-----------|--------|
| V_PRODUCTION_PLAN (routing) | oracle_mes_read_only_query (bind p_order_no=1027473) | **0 rows** | VERIFIED — zero routing |

### Holdout: Part 20007381 FINISHED_GOOD_PS
| Source | Tool Call | Row Count | Status |
|--------|-----------|-----------|--------|
| FINISHED_GOOD_PS (packings) | oracle_mes_read_only_query (bind p_part_no=20007381, LIMIT 5) | **0 rows** | VERIFIED — confirmed negative control |

## Phase 3 — Synthesis

### Key Discovery: V_PRODUCTION_PLAN routing is PARTIAL and selective
- Part 20007347 produces conflicting results: SO 1027474 has 6 routing ops; SO 1029956 (same part) has 0.
- This means routing presence cannot be inferred from PART_NO alone — order-specific state only.
- **Implication for Material Readiness:** Any order without V_PRODUCTION_PLAN rows should be flagged as `ROUTING_UNAVAILABLE` rather than assumed ready or missing production data.

### LINECONTROL.LINE_LAST_STATE alignment with routing
- 1 line state row matches the 6-operation routing (partial WIP visibility).
- Zero line state rows correspond exactly to zero routing rows — consistent pairing.

### Known anomalies: SO 1029956 packing without routing
- oracle_mes_latest_packed_order confirmed 1,509 units packed for SO 1029956 (same part as A).
- Yet V_PRODUCTION_PLAN = 0 and LINECONTROL = 0 — production happened but routing/state not in current MES.
- This may indicate historical data migrated/archived or the packing record predates a system change.

### Tool usage summary
| Tool | Calls | Errors | Notes |
|------|-------|--------|-------|
| oracle_mes_schema (TRACE.V_PRODUCTION_PLAN) | 1 | 0 | Verified 8+ cols including WERKS, AUFNR |
| oracle_mes_schema (LINECONTROL.LINE_LAST_STATE) | 1 | 0 | Verified 20 cols including FPY, QTY_FP, LAST_UPDATE |
| oracle_mes_schema (TRACE.FINISHED_GOOD_PS) | 1 | 0 | Verified 28 cols; PACKED_UNITS confirmed ABSENT |
| oracle_mes_read_only_query | 7 | 1 schema error (PACKED_UNITS col name fixed) | All SELECT/WITH, bounded, timeout-protected |
| sap_order_component_requirements | 1 | 0 | 16 components for Case A |
| oracle_mes_latest_packed_order | 2 | 0 | Helper tool; uses internal column projection |

## Blockers
- oracle_mes_schema for TRACE.V_PRODUCTION_PLAN returned partial result (first read truncated). Follow-up query with explicit columns confirmed all needed cols exist.

## Next Action
Cross-reference Case A's 6 routing operations against station test evidence and MATERIAL_TRANSFER to build a complete lifecycle picture. Determine if the packing-without-routing anomaly in SO 1029956 is part of a pattern across other packed orders.


## Supersession notice — 2026-11-16

This is a historical discovery checkpoint. Its former interpretation of `V_PRODUCTION_PLAN` as the routing source and any `ROUTING_UNAVAILABLE` conclusion based only on an empty result must not be used as current production-level classification. Follow `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`: SAP Work Center classifies the MES production level; SAP operation context, MES Routing and actual execution are separate. A missing row in `V_PRODUCTION_PLAN` is scoped evidence only. No local Work Center-to-level mapping is verified.
