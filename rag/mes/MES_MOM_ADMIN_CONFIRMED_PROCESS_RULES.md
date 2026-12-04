---
is_current: true
category: admin_rule
---

# MES/MOM Administrator-Confirmed Process Rules
Updated: 2026-11-16
Authority: MES process-owner / administrator statements in project conversation.
Scope: MES Anything, MES MCP, process research, genealogy, Material Readiness, mining and reporting.

## A. Administrator-confirmed identifier semantics

| Identifier | Business meaning | Rule |
|---|---|---|
| SMT Panel Barcode | Physical SMT panel identity | A panel has its own panel barcode. It is not the individual product's MES UID/internal barcode. |
| MES UID / Internal Barcode / FRIWO Barcode | Individual production-unit identity | Treat these names as the same internal-unit identity in the applicable production genealogy; never count/report them as three independent serials. |
| Customer Barcode | Customer-facing product serial | Includes both GSID and legacy STIHL serial populations. Keep the source/family distinction when evidence exists. |
| SAP HU Box | Packaging handling-unit identity | MES field FINISHED_GOOD_PS.BARCODE_BOX; box barcode convention starts with 1. |
| SAP HU Pallet | Packaging handling-unit identity | MES field FINISHED_GOOD_PS.BARCODE_PALETTE; pallet barcode convention starts with 2. |
| Rework Production Order | Production order for reworked production | Canonical MES ORDER_NO starting with 6 is rework. Preserve the original order identifier and do not merge it with another order without an explicit relationship. |

## B. Administrator-confirmed genealogy sequence

1. SMT creates/identifies the physical panel with its Panel Barcode.
2. At MI / Link Panel, the SMT Panel Barcode is linked to the individual MES UID/internal barcode (FRIWO barcode).
3. At Link Barcode Housing, the internal-unit identity is linked to the customer-facing barcode (GSID or STIHL serial family).
4. During packing, the finished unit is associated with SAP HU box and/or pallet identities represented by BARCODE_BOX and BARCODE_PALETTE.

Canonical conceptual chain:
SMT Panel Barcode -> MES UID / Internal Barcode / FRIWO Barcode -> Customer Barcode (GSID or STIHL) -> SAP HU Box / SAP HU Pallet.

Do not imply that every unit has every link at every lifecycle stage. Preserve source record, station, timestamp and current/history status.

## C. Order normalization and rework classification

- Preserve raw SAP AUFNR.
- Derive canonical MES ORDER_NO by removing SAP AUFNR leading zeroes according to the established integration rule.
- Handle null and all-zero values explicitly.
- Apply rework detection to the normalized canonical MES ORDER_NO: starts with 6 = Rework Production Order.
- Never classify using the raw zero-padded AUFNR prefix.
- Do not infer a parent/original order for a rework order unless an explicit source relationship establishes it.

## D. MES/MOM operating principles to apply

These are standard MES/MOM modeling principles used to structure analysis; they do not override administrator-confirmed local process semantics.

1. **ISA-95-aligned separation of concerns:** distinguish enterprise planning/order context, manufacturing operations management, and shop-floor execution evidence. Keep SAP order/operation/work-center context separate from MES routing and station execution.
2. **Product and process genealogy:** model distinct physical/product identities and explicit transformation/link events. Retain parent-child cardinality, many-to-many relationships where supported, and the process/station that created each relationship.
3. **Material traceability:** distinguish BOM requirement, reservation, procurement/supply, goods movement, line-side delivery, consumption/backflush and return. A BOM or transfer record alone does not prove actual consumption or line-side readiness.
4. **Production execution:** distinguish order status, operation status, routing definition, dispatch/assignment, station execution and confirmation. A planned route is not proof that a unit passed a station.
5. **Equipment/work-center context:** preserve SAP Work Center and operation context independently from MES station/routing identity. Do not equate ARBPL, ARBID and WORK_CENTER_NO without row-level evidence.
6. **Packaging genealogy:** treat box and pallet as separate HU levels/identities. Preserve unit-to-box and box-to-pallet membership, packing/unpacking events, cancellations and history.
7. **Rework control:** preserve original order and rework order as distinct production contexts. Trace the reworked unit and its material/process history without silently merging orders.
8. **Event and audit history:** distinguish current state from event/history records. Missing current links do not prove a relationship never existed; reconstruct past state only from supporting history.
9. **Data quality and evidence:** preserve source, source key, event time, ingestion time, units of measure and evidence tier. Distinguish verified facts, administrator-confirmed semantics, code-defined behavior, sample-only evidence and inference.
10. **Read-only production analysis:** production discovery/mining must remain read-only unless a separately approved change explicitly authorizes otherwise.

## E. Mandatory interpretation and reporting rules

- Keep SMT Panel Barcode separate from MES UID/internal barcode/FRIWO barcode.
- Display MES UID/internal barcode/FRIWO barcode as one identity with aliases, not three serial columns/counts.
- Display customer barcode and identify GSID vs STIHL family only when source evidence supports it.
- Label BARCODE_BOX as SAP HU Box and BARCODE_PALETTE as SAP HU Pallet; validate the field and full value, not prefix alone.
- Flag normalized MES orders beginning with 6 as Rework.
- Material Readiness reports must show material number and material description, plant, order, required/available/short quantities, UoM, relevant stock/procurement/movement evidence and source/freshness where available. Never replace material detail with counts alone.
- Keep planned, transferred, consumed and available quantities distinct. Compare quantities only with compatible units and semantics.
- Keep all current/history, source errors, truncation and missing-data caveats explicit.

## F. Evidence precedence and conflict handling

1. Administrator-confirmed local business semantics govern interpretation of the local process.
2. Database rows and code establish implementation behavior, not authority to silently redefine the process.
3. When code/schema/data disagrees with confirmed semantics, record a discrepancy and a bounded validation task.
4. Standard MES/MOM concepts provide a modeling framework only; do not invent local stations, fields, statuses, mappings or process steps.
5. Never infer genealogy solely from similar identifiers, timestamps, numeric surrogate IDs or order-number similarity.

## G. Required validation backlog

- Verify the MI Link Panel event mapping from panel barcode to individual MES UID using source-scoped live evidence.
- Verify Link Barcode Housing mapping from internal-unit identity to customer barcode across GSID and STIHL populations.
- Verify SAP HU box/pallet field mappings, membership lifecycle and cancellation/unpack history.
- Validate normalized order-6 rework classification against representative live order records while preserving raw AUFNR.
- Validate material description source and distinguish BOM, transfer, consumption and stock/availability evidence.
- Preserve historical snapshots for change mining; current-state overwrites cannot support reliable snapshot-to-snapshot deltas.

