# Canonical MES Material-Data Terminology

Effective: 2026-10-14. This document is authoritative for MES MCP prompts, tool descriptions, RAG, reports, and AnythingLLM knowledge. See [TERMINOLOGY_PRESENTATION_POLICY.md](TERMINOLOGY_PRESENTATION_POLICY.md) for the mandatory no-leak presentation rule.

## ERP system of record
- **SAP** is the current ERP and the source of truth for procurement, order-component demand, supplier confirmation, goods receipt, stock, and quality-inspection evidence.
- Refer to historical ERP naming only as **previous ERP**. Do not display the former platform name, including when embedded in physical MES object names.
- A physical MES object name is not evidence of which ERP originally supplied the data.

## Canonical label for material data visible in MES
Use **“Thông tin nguyên vật liệu đã được load xuống MES”** (English: **“Material information loaded into MES”**) when describing material requirements/data displayed or consumed by MES.

This label means the material requirements/data currently represented in MES. It does **not** imply that the dataset is the complete or current SAP BOM/production-order component list, nor does it prove that SAP procurement is allocated to the order, stock is available, material was issued, or line-side receipt is complete. Compare it with SAP order-component/reservation evidence and MES transfer/MI/receipt evidence as separate layers.

## Physical identifiers and compatibility
- Preserve exact physical database identifiers inside executable SQL, schema metadata, allowlists, and source adapters when required for compatibility. Do not rename database objects as part of a terminology correction.
- In RAG prose, generated knowledge, user-facing examples, summaries, labels, and reports, use neutral logical aliases such as **previous-ERP material allocation object** or **previous-ERP production-plan object**; do not display the physical identifier when it contains historical ERP naming.
- Keep raw field names unchanged only where the exact field identifier is necessary for technical work. Do not imply that a similarly named MES order key is SAP AUFNR without a validated bridge.
- Prefer neutral business-facing field names for new integrations. Keep legacy API property names only as internal compatibility aliases; present **MES-loaded issued quantity** to users.
- SAP-side reservation/withdrawal, MES-loaded material required/issued quantities, issue projections, warehouse transfers, final-destination receipt, goods receipt, quality inspection/usage decision, and eligible stock are distinct evidence layers.

## Required wording in reports and tool output
- Section title: **Thông tin nguyên vật liệu đã được load xuống MES**.
- Describe row counts as **records/material requirements loaded into MES**.
- When counts differ from SAP requirements, report a **component-population mismatch between SAP requirements and the material information loaded into MES**. Do not silently map similar material codes or assume either population is complete.
- When data is absent, stale, timed out, or only partially queried, state the exact scope and evidence status. A zero row count or timeout is not proof of universal absence.

## Validation
- Check generated documents and the AnythingLLM presentation path for leakage before release.
- Do not bypass guarded, incremental, deduplicated knowledge synchronization.
