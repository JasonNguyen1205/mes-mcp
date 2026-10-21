# MES Learning Candidate: material transfer schema contract

**Confidence:** high

## Observation
The live Oracle dictionary confirms the two material-transfer sources expose the fields used by the P5 transfer-evidence reader. MATERIAL_TRANSFER uses COMPONENT_PART_NO; MATERIAL_TRANSFER_BB uses COMP_PART_NO. Both expose ORDER_NO, PART_NO, LOT_BATCH_NO, QUANTITY, DATE_OF_TRANSFER, LINE and STATUS.

## Evidence
- [schema] `TRACE.MATERIAL_TRANSFER` — Live all_tab_columns: ORDER_NO, PART_NO, LOT_BATCH_NO, COMPONENT_PART_NO, QUANTITY, DATE_OF_TRANSFER, LINE, STATUS.
- [schema] `TRACE.MATERIAL_TRANSFER_BB` — Live all_tab_columns: ORDER_NO, PART_NO, LOT_BATCH_NO, COMP_PART_NO, QUANTITY, DATE_OF_TRANSFER, LINE, STATUS.

## Proposed knowledge target
rag/mes/MATERIAL_TRANSFER_SCHEMA.md

## Runtime tool contract — 2026-10-19

oracle_mes_so_material_transfer must use COMPONENT_PART_NO for TRACE.MATERIAL_TRANSFER and COMP_PART_NO for TRACE.MATERIAL_TRANSFER_BB. Both sources expose order, part, lot, quantity, transfer date, line and status fields. Results remain source-separated, newest-first and bounded, with source-specific error/empty/truncation states. Transfer is not proof of current readiness.
