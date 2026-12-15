---
is_current: true
category: scoped_validated_query_semantics
event_date: "2026-10-21"
---

# PO Schedule-Line Quantity Semantics — 2026-10-21

## Reusable query knowledge (project-validated, not a universal SAP guarantee)

- EKPO is PO-item grain keyed by client MANDT, PO EBELN, and item EBELP. EKET is schedule-line grain keyed by MANDT, EBELN, EBELP, and ETENR. Join on MANDT + EBELN + EBELP; preserve ETENR.
- EKET.MENGE is schedule quantity, EKET.WEMNG is physical received quantity, and EKET.DABMG is the MRP-reduced quantity. Keep physical outstanding MENGE-WEMNG separate from the observed project MRP-open calculation MENGE-DABMG. This calculation is validated only for the recorded scope and must not be generalized into a universal SAP availability rule.
- Null or invalid MENGE/WEMNG/DABMG must not be silently coerced into a verified derived quantity. Preserve raw values and mark derived values unverified.
- Apply EKPO item status before interpreting schedule rows as active supply: LOEKZ X/L is treated as deleted by project rules; ELIKZ=X is delivery-complete. Preserve INSMK; X indicates quality-inspection stock and is not proof of unrestricted/useable stock.
- Use exact material/client/plant/date predicates and stable ordering by EBELN, EBELP, ETENR. A page filled to its limit is partial; record page size, count, last key, errors, and exhaustion state. Empty, timed-out, or joined results do not prove global absence.
- Schedule date EKET.EINDT, supplier confirmation EKES.EINDT, PR requested date EBAN.LFDAT, physical receipt/history, QM release, stock category, UOM, and order allocation are separate evidence gates. Material-number match alone does not prove order pegging.

<!-- rag-status: historical -->

## Case evidence — order 000001028258

- Client 500, plant 6730, reservation 0008268423, need date 2026-10-22; 39 distinct active-demand materials; EKET.EINDT >= 20261021; stable key (EBELN, EBELP, ETENR). The exact scope returned 79 rows in one page of 200 and was exhausted for those predicates only.
- 75 active schedule lines had physical outstanding MENGE-WEMNG > 0. Only 34 active lines across 16 materials had project MRP-open MENGE-DABMG > 0. No active MRP-open line was due on or before 2026-10-22.
- PO 4500094400/00010, material 1825591: MENGE=3100.032 KG, WEMNG=0, DABMG=MENGE, INSMK=X, EKET/EKES date 2026-10-22, linked PR LFDAT 2026-11-07. Date conflict remains unresolved; exact EKBE query returned no rows in the recorded scope.
- PO 4500083937/00040, material 20002420: MENGE=35000 ST, WEMNG=0, DABMG=MENGE, INSMK=X, EKET date 2026-10-22, AB confirmation date 2026-10-28. Exact EKBE query returned no rows in the recorded scope.
- Material readiness remains UNVERIFIED: these rows do not prove GR, QM release, unrestricted stock, or allocation to production order 000001028258. Do not repeat the exhausted scope; define a distinct, justified query and follow the current bounded read-only query contract.

Evidence: /home/jason_nguyen/mes-mcp-validation/po-schedule-1028258-verification-20261021-corrected.md and the corresponding JSONL, pagination state, and confirmation/history JSON in /home/jason_nguyen/mes-mcp-validation.
