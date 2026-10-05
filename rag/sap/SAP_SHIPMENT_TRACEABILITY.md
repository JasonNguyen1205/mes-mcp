# MES packaging to SAP shipment traceability

Status: MES HU fields known; SAP object/key mapping is not yet verified. Do not claim SAP-confirmed shipment without live matching evidence.

## MES starting points
- TRACE.FINISHED_GOOD_PS.BARCODE_BOX is Box-HU.
- TRACE.FINISHED_GOOD_PS.BARCODE_PALETTE is Pallet-HU.
- Preserve the relationship from packed unit to Box-HU to Pallet-HU and retain ORDER_NO, PART_NO, packing timestamps, shipment fields, and source row identity.
- Consider FINISHED_GOOD_PS_HISTORY for cancelled/deleted or missing current rows. Define current/history precedence only after validating lifecycle semantics; do not double count overlapping records.
- Packing list/container metadata may be available in TRACE.PACKING_MASTER_LIST; distinguish HU, packing list, container, shipment ID, and shipping date.

## SAP verification workflow
1. Discover SAPSR3 objects/columns through Oracle DB link S4; do not assume VEKP/VEPO or MATDOC availability.
2. Identify the actual SAP HU/shipment object and its business key using dictionary metadata and bounded read-only samples.
3. Validate Box-HU and/or Pallet-HU exact-key coverage against SAP records; check leading zeros, type/format, contract/plant scope, cancellation/status, and cardinality.
4. Validate shipment, delivery, packing list, container, and shipping date independently; do not infer shipment from a packed pallet alone.
5. Store reproducible read-only SQL and evidence counts, including matched/unmatched counts and sample limitations.
6. Mark SAP confirmation VERIFIED only when the exact HU-to-SAP-document relationship and relevant status are validated.

A query returning no match is NOT FOUND IN THAT OBJECT/SCOPE, not proof that no SAP shipment exists. Keep MES packing facts separate from SAP shipment facts.


## Verification log — 2026-10-04
- SAP MCP read-only dictionary inventory was attempted through DB link `S4` for 10 allowlisted standard objects (`MATDOC`, `MSEG`, `MKPF`, `LIKP`, `LIPS`, `EKKO`, `EKPO`, `EKET`, `EKES`, `EKBE`) and 5 allowlisted `ZFW*` objects.
- All 15 inventory lookups returned `DatabaseError` with `Lookup did not complete; absence cannot be inferred`. Follow-up column lookups encountered `DPY-4011` / socket timeout while recovering from the prior timeout.
- Interpretation: this run does NOT establish that any object is absent or present, and it does NOT validate SAP shipment/HU mapping. Treat SAP-side shipment evidence as `UNVERIFIED / LOOKUP INCOMPLETE`.
- The earlier successful `sap_connection_status` check only established that `S4` was reachable at that time; it is not evidence that dictionary queries or business-data reads succeed.
- Do not modify the approved-object allowlist, add VEKP/VEPO, or implement shipment joins based on this failed lookup. Retry with a single-object metadata probe after the DB-link/network timeout is resolved; capture Oracle error details and elapsed time. Keep MES packaging data reportable separately.
