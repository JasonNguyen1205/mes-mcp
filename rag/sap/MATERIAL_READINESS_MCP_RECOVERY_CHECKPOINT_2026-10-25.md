---
is_current: false
category: historical_mcp_recovery_checkpoint
event_date: "2026-10-25"
---

# MES MCP recovery and MATDOC checkpoint — 2026-10-25

## MCP recovery

- User authorized restart, including force restart if needed.
- Service: `mes-mcp-http.service` (user systemd unit, loopback HTTP on 127.0.0.1:8000).
- Graceful `systemctl --user restart` initially required explicit `XDG_RUNTIME_DIR=/run/user/1000` and `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus`; without them RDC returned “Failed to connect to bus: No medium found”.
- Restart eventually completed without force-killing the service. New PID: 1538448, started 2026-10-25 13:58:12 +07; unit active/running.
- MCP smoke test: initialized successfully; `list_tools` returned 113 tools including `oracle_mes_read_only_query`.
- Live read-only smoke query via unified MES MCP returned verified MARC row for material 000000000001808896, plant 6730, procurement type F. This confirms end-to-end MCP → Oracle/S4 query path is responding.
- SDK environment is now `mcp==1.30.0`, `fastmcp==2.14.1`. Source dependency updated from `mcp>=1.24.0,<2.0.0` to `mcp>=1.30.0,<2.0.0`; `uv.lock` updated. Targeted tests passed (11 query-timeout tests, 27 pagination tests, 65 SAP MCP/object-column tests); `git diff --check` passed. The transport issue is known to have been reported in the upstream SDK (https://github.com/modelcontextprotocol/python-sdk/issues/3651 and https://github.com/modelcontextprotocol/python-sdk/issues/3494). The version bump alone is not proven to permanently fix this race; monitor logs after restart.
- No production writes, service configuration edits, secret changes, or commits.

## Live MATDOC scope read

Read path: `oracle_mes_read_only_query`, SELECT only, `SAPSR3.MATDOC@S4`, client 500, plant 6730, posting date 2026-10-01 through 2026-10-25, each material queried separately, deterministic order by `BUDAT, MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID, RECORD_TYPE`, page size 200, timeout 3,600,000 ms.

| Material | Rows in returned page | Page exhausted for this exact query | Observed movements |
|---|---:|---|---|
| 000000000001808896 | 2 | Yes | 261 issue, 678 ST and 22 ST, batch 0000152737, storage location 673C, order 000001031309 |
| 000000000001817630 | 1 | Yes | 261 issue, 41 ST, batch 9000013488, storage location 673C, order 000001030828 |
| 000000000001826202 | 25 | Yes | 107/109 receipt-to-blocked-stock movements, 321 stock-status transfers, 411 transfers; batches include 0000165154, 0000165174, 0000165178; PO/item examples 4500084186/00020, 4500090468/00010, 4500092249/00010 |

These are page results for the specified material/plant/date predicates only. Tool metadata reports `scope_complete=false`; do not treat the three material pages as full order-level supply reconciliation. The 261 rows are issues, not receipts. Movement 107/109 pairs need PO-level reconciliation, reversal/cancellation checks and QM/eligible-stock checks. Do not sum rows naively because movement pairs can offset each other.

## Next evidence gates

1. Use the SAP material-document evidence tool with ISO date inputs (`YYYY-MM-DD`) and its `after_cursor` to continue keyset pages where needed; capture cursors/checkpoints.
2. For POs seen in MATDOC, retrieve matching PO item/schedule/GR details by verified keys; preserve 107/109 and subsequent 101/102 or other reversal chains.
3. Join receipt batches to QM inspection lots and usage-decision/release evidence, then reconcile current unrestricted/quality/restricted/special stock and UOM.
4. Keep Material Readiness `UNVERIFIED` until the full chain is reconciled. Timeout, empty output or partial pages do not prove no supply/SHORTAGE.


## Live MATDOC → QM → batch-stock reconciliation (2026-10-25)

Source: live read-only queries through unified MES MCP on FVN-ML-001. Scope: client 500, plant 6730, materials for order 000001030275, posting dates 2026-10-01..2026-10-25. The results below are evidence for these exact keys and dates only.

### MATDOC movements observed
- Material 000000000001808896: 2 rows, both BWART 261 issues, 678 ST and 22 ST, batch 0000152737, LGORT 673C. These are consumption/issue rows, not receipts.
- Material 000000000001817630: 1 row, BWART 261 issue of 41 ST, batch 9000013488, LGORT 673C. This is not a receipt.
- Material 000000000001826202: 25 rows. PO receipt-origin candidates:
  - PO 4500084186/00020, batch 0000165154: BWART 107 on 2026-10-01, 5,000 ST; BWART 109 on 2026-10-06, 5,000 ST.
  - PO 4500090468/00010, batch 0000165174: BWART 107 on 2026-10-01, 5,000 ST; BWART 109 on 2026-10-06, 5,000 ST.
  - PO 4500092249/00010, batch 0000165178: BWART 107 on 2026-10-01, 10,000 ST; BWART 109 on 2026-10-06, 10,000 ST.
  - Subsequent BWART 321 movements appear on 2026-10-16 and BWART 411 transfers between 673D and 673C on 2026-10-20. The returned rows include both positive and negative MDOC_CP complementary records. Do not sum MDOC and MDOC_CP as independent business movements.
- The sap_material_document_evidence tool returned all pages exhausted for each exact material/plant/date scope (2, 1 and 25 rows respectively); no page hit the limit 100. This does not complete the whole order supply scope or prove global absence.

### QM receipt linkage and usage decision
- QALS/QAVE links found for the three PO/batch combinations:
  - PO 4500084186/00020, batch 0000165154 → inspection lot 170000117298.
  - PO 4500090468/00010, batch 0000165174 → inspection lot 170000117318.
  - PO 4500092249/00010, batch 0000165178 → inspection lot 170000117322.
- Each returned a QAVE usage decision dated 2026-10-16 with VCODEGRP=ZUDFRIWO, VCODE=AUTO, VBEWERTUNG=A, VFOLGEAKTI=P_EWM_A.
- QPCT short text for catalog type 3 / group ZUDFRIWO / code AUTO / language E is “Auto UD (SKIPLOT)”.
- Selected-set evidence returned plant 6730, selected set ZIQC-010, STATUS=2, default code group ZUDFRIWO/code AC10; selected code AUTO has evaluation A, follow-up action P_EWM_A, and flags BB_VORSCH=X, BB_DUNKEL=X. TQ07 follow-up metadata shows QFOART=L, FOLGEAKTI_EWM=X. These are configuration rows; do not assume they prove a physical stock posting or final stock eligibility.
- QAMB linked lot 170000117298 to material document 5000162428/2026/item 0006, movement 109, batch 0000165154, 5,000 ST with INSMK=X, QINSPST=8; it also linked the lot to movement 321 document 4902380521/2026/item 0001. The 109 material document has an MDOC_CP complementary row with opposite stock quantity. Interpret at document/stock-bucket grain, not by raw sum.

### Current batch stock
- MCHB batch stock query for each of batches 0000165154, 0000165174 and 0000165178 returned two storage-location rows (673C and 673D) with all inspected categories zero: CLABS, CINSM, CSPEM, CUMLM, CEINM and CRETM.
- This is verified current batch-stock evidence for these exact batches and plant/locations. It does not prove there is no supply elsewhere, no special stock elsewhere, or no other eligible batch.

### Procurement projection discrepancy
- sap_material_procurement_evidence for material 000000000001826202, plant 6730 returned zero rows from OEE.TRACE.MV_PURCHASE_ORDERS (lineage SAPSR3.ZFWVN_PO_SCHED@S4 UNION ALL SAPSR3.ZFWVN_PO_CONF@S4) while MATDOC directly contains the three PO-linked 107/109 movement chains above.
- Treat this as a projection-versus-live-MATDOC discrepancy requiring PO item/schedule/history follow-up. Do not infer that no PO supply exists; the source projection is not exhaustive for this receipt scope.

### Interpretation and remaining gates
- SAP Help states 107 is receipt to valuated GR-blocked stock, 108 reverses 107, 109 releases from valuated GR-blocked stock, and 110 reverses 109; a 107 posting alone must not be treated as unrestricted physical stock. See SAP Help Goods Movement Type, Goods Receipt for Purchase Order to GR Blocked Stock, and Inspection for a Goods Receipt.
- Evidence now shows a QM usage decision and follow-up-action configuration for each identified receipt batch, but current batch stock in inspected buckets is zero and the exact post-UD stock transfer/eligibility is not fully reconciled across all three lots and all stock categories. Need inspect QAMB links for lots 170000117318 and 170000117322, reconcile 321/411 and any 108/110/102/122/return movements over a wider bounded date scope, and verify PO item/history plus demand allocation and UOM.
- Material Readiness for order 000001030275 remains UNVERIFIED; do not assert READY_FOR_RELEASE or formal SHORTAGE.


### QAMB cross-check completed for all three receipt lots (2026-10-25)
- Lot 170000117318 (batch 0000165174) links to GR/release document 5000162428/2026/item 0026, movement 109, 5,000 ST, stock-relevant inspection indicator INSMK=X, QINSPST=8; it also links to movement 321 document 4902380523/2026/item 0001 (-5,000 ST in MDOC). Both QAMB links matched MATDOC; no query errors.
- Lot 170000117322 (batch 0000165178) links to document 5000162428/2026/item 0030, movement 109, 10,000 ST, INSMK=X, QINSPST=8; it links to movement 321 document 4902380524/2026/item 0001 (-5,000 ST) and a third QAMB key for item 0000 that did not match MATDOC. This unmatched key is a specific reconciliation gap, not evidence that the document or movement is absent.
- All three lots now have at least one confirmed QAMB → MATDOC link to movement 109 and a subsequent QAMB link to movement 321. The movement 321 link is only one item of the material document; the complete document has other items and must be reconciled before calculating batch-level net quantities.
- Follow-up action P_EWM_A and usage-decision code AUTO are configured; code text is “Auto UD (SKIPLOT)”. QAVE and selected-set configuration are not equivalent to proof that current inventory is unrestricted and available for the selected order. MCHB shows zero across the inspected categories for all three receipt batches at LGORT 673C/673D.


## PO history and full transfer-document item reconciliation (2026-10-25)

All reads were executed via unified MES MCP `oracle_mes_read_only_query` after live DDIC metadata verification for EKBE, EKPO, EKET and EKES. Exact PO-key queries returned short pages; no page was truncated.

### Full material-document items for movements 321 and 411
- Document 4902380521/2026 (batch 0000165154): two MATDOC rows, movement 321, both 5,000 ST at storage location 673D; item 0001 has `SHKZG=H`, `STOCK_QTY=-5000`, item 0002 has `SHKZG=S`, `STOCK_QTY=+5000`. This is a transfer between stock buckets, not a net 5,000-ST receipt.
- Document 4902380523/2026 (batch 0000165174): two rows, same 5,000-ST debit/credit pattern at 673D.
- Document 4902380524/2026 (batch 0000165178): four rows, two paired 5,000-ST debit/credit transfers at 673D. The QAMB link to item 0001 is only one item in this 4-row document; QAMB item 0000 did not match a MATDOC row.
- Documents 4902381732, 4902381738, 4902381747 and 4902381751 dated 2026-10-20 each contain two rows for movement 411, 5,000 ST from 673D (`SHKZG=H`, `INSMK=F`) to 673C (`SHKZG=S`, `INSMK=F`). Batch identities respectively 0000165154, 0000165174, 0000165178, 0000165178. These are storage/special-stock transfer patterns; the returned rows have no `SOBKZ`, `KDAUF`, or `KDPOS` values populated, so the specific special-stock origin/assignment cannot be inferred from these fields alone.
- No reversal/cancellation indicators (`XSTOR`, `CANCELLED`, `CANCELLATION_TYPE`, `REVERSAL_MOVEMENT`, `SMBLN`) were populated on the inspected 321/411 rows. This is only for these exact documents, not an exhaustive movement scan across the material/date range.

### PO item/history/schedule/confirmation evidence
- DDIC verified the required fields for EKBE/EKPO/EKET/EKES before reading business rows.
- PO 4500084186 item 00020: EKPO quantity 5,000 ST, plant 6730, LGORT 673D, `ELIKZ=X`, not deleted, stock type `INSMK=X`, requisition 4027615648/00010. EKET schedule date 2026-10-01, scheduled 5,000, received WEMNG 5,000, WAMNG 0, GLMNG 0, DABMG 5,000. EKBE has 107 on 2026-10-01 (reported quantity 0) and 109 on 2026-10-06 (5,000 ST), plus invoice history category Q for 5,000 ST on 2026-10-07. EKES LA confirmation links delivery 0180055157 item 000060, batch 0000165154.
- PO 4500090468 item 00010: EKPO quantity 5,000 ST, `ELIKZ=X`, not deleted, `INSMK=X`, requisition 4028493587/00010. EKET schedule 2026-10-01, MENGE/WEMNG/DABMG 5,000, WAMNG/GLMNG 0. EKBE shows 107 (reported quantity 0), 109 (5,000 ST on 2026-10-06), invoice category Q 5,000 ST on 2026-10-07. EKES LA confirmation links delivery 0180055157 item 000260, batch 0000165174.
- PO 4500092249 item 00010: EKPO quantity 10,000 ST, `ELIKZ=X`, not deleted, `INSMK=X`, requisition 4028535112/00010. EKET schedule 2026-10-01, MENGE/WEMNG/DABMG 10,000, WAMNG/GLMNG 0. EKBE shows 107 (reported quantity 0), 109 (10,000 ST on 2026-10-06), invoice category Q 10,000 ST on 2026-10-07. EKES LA confirmation links delivery 0180055157 item 000300, batch 0000165178.
- PO 4500084186 also has item 00010 for 5,000 ST, received on a separate older 107/109 chain dated 2026-08-06/17 with batch 0000159505 and delivery 0180053512/000330. Do not mix this older batch with the October receipt chain.
- EKET/EKBE values agree on received quantities for the three October PO items in this scope, and PO items are marked delivery complete. That proves historical PO receipt posting, not current stock availability or allocation to production order 000001030275.

### Open evidence gaps after this cycle
- The 411 rows have `INSMK=F`, and MCHB shows zero for the three batches in stock categories at 673C/673D, but the source rows do not expose a populated special-stock indicator/account assignment. Verify the relevant special-stock tables and current stock across all applicable stock types before concluding no eligible stock.
- Query all 107/108/109/110/101/102/122/161/321/322/411/412 movements by material and batch across a bounded wider date range, using verified stable keyset pagination; reconcile each original/reversal link and MDOC vs MDOC_CP semantics.
- Verify whether the linked inbound deliveries 0180055157 and 0180053512 have all items and material-document relationships reconciled; PO history and delivery confirmation do not replace stock verification.
- Production-order allocation, complete component demand, UOM conversions, other batches, special stock, and freshness remain unclosed. MR remains UNVERIFIED.


### Special-stock verification for the three receipt batches (2026-10-25)
- Live DDIC metadata verified MSKA, MSLB and MSKU field sets before the business queries.
- MSKA exact-key queries (material 000000000001826202, plant 6730, each of batches 0000165154/0000165174/0000165178) returned no rows. This is only evidence that these batches have no matching MSKA sales-order-stock rows in that exact scope.
- MSLB exact-key queries for the same three batches returned no rows; this does not establish global absence of vendor consignment stock for other batches/materials.
- MSKU first attempt included unverified/nonexistent fields VBELN/POSNR and returned UNVERIFIED. That attempt was discarded as evidence. A corrected query using only verified MSKU fields (KUNNR, KULAB, KUINS, KUSPR, KUEIN, KUUML) returned NOT_FOUND for batches 0000165154 and 0000165174; the third batch query was still in progress at checkpoint creation and must be checked before treating this subsection as complete.
- SAP reference: 411 is a transfer of special stock to own stock for sales-order stock (indicator E); sales-order stock is order-specific, and stock types/special stock must not be assumed fungible. Validate the actual local stock/account-assignment fields before interpreting these 411 rows. SAP Help sources: Goods Movement Type; Sales Order Stock; Types of Stock.

- Corrected MSKU exact-key queries for all three batches (using only DDIC-verified columns) returned NOT_FOUND with complete short pages for batches 0000165154, 0000165174 and 0000165178. This only excludes matching customer-stock rows for these exact batch keys, not all customer/special stock for the material or all locations/batches.
