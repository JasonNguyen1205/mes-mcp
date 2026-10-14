# Canonical MES Material-Data Terminology

Effective: 2026-10-09. This document is authoritative for MES MCP prompts, tool descriptions, RAG, reports, and AnythingLLM knowledge.

## ERP system of record

- The ERP system is **SAP**. Refer to SAP as the ERP source in business descriptions and user-facing responses.
- Do not describe IFS as the current ERP or use “IFS ERP” as a system-of-record label.

## Canonical label for the material list visible in MES

Use **“Thông tin nguyên vật liệu đã được load xuống MES”** (English: **“Material information loaded into MES”**) instead of “Thành phần theo IFS”, “IFS components”, or “IFS allocation” when describing the material dataset displayed or consumed by MES.

This label means the material requirements/data currently loaded into MES. It does **not** imply that the dataset is the complete or current SAP BOM/production-order component list, nor does it prove that SAP procurement is allocated to the order, stock is available, material was issued, or line-side receipt is complete. Compare it with live SAP RESB/order-component evidence and MES transfer/MI/receipt evidence as separate layers.

## Legacy physical database identifiers

- Preserve the physical object name `TRACE.IFS_SHOP_MATERIAL_ALLOC` in SQL, schemas, allowlists, and source metadata. Renaming this database object is outside a terminology correction and could break compatibility.
- The presence of `IFS` in that legacy object name is a technical identifier, not evidence that IFS is the current ERP. Explain its business meaning as the legacy MES-side table that stores material requirements loaded into MES.
- Keep raw field names such as `ORDER_NO`, `QTY_REQUIRED`, and `QTY_ISSUED` unchanged when documenting source columns. Describe `ORDER_NO` as the order key in this MES-loaded material dataset; do not equate it to SAP `AUFNR` without a validated bridge.
- Preserve the legacy API field `ifs_issued_qty` only as a compatibility alias. Prefer `mes_loaded_qty_issued` in user-facing descriptions and new integrations.
- SAP-side reservation/withdrawal (`RESB-BDMNG`/`ENMNG`), MES-loaded material `QTY_REQUIRED`/`QTY_ISSUED`, issue projection, warehouse transfers, final-destination receipt, GR, IQC/usage decision, and eligible stock are distinct evidence layers.

## Required wording in reports and tool output

- Section title: **Thông tin nguyên vật liệu đã được load xuống MES**.
- Describe row counts as “records/material requirements loaded into MES”, not “IFS component count”.
- When counts differ from SAP RESB, report a **component-population mismatch between SAP requirements and the material information loaded into MES**. Do not silently map similar material codes or assume either population is complete.
- When data is absent, stale, timed out, or only partially queried, state the exact scope and evidence status. A zero row count or timeout is not proof of universal absence.
