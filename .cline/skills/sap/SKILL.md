---
name: sap
description: SAP skill router for S/4HANA, BOM, production orders, procurement, material readiness, ABAP/CDS, HANA, BTP, CAP, Fiori/UI5, APIs, analytics, and SAP integration. Live production data must use the approved unified MES MCP query tool only.
version: 1
---

# SAP Skills for MES MCP

## Mandatory authority boundary

For all live SAP/MES production data, this skill is subordinate to `.clinerules/00-core.md`, `.clinerules/50-security.md`, the applicable Admin Rules, and `.cline/skills/mes-mcp/SKILL.md`. The only approved live query path is `mes-mcp__oracle_mes_read_only_query` with read-only `SELECT`/`WITH`, verified columns and relationships, bounded filters/pages, explicit timeouts, and verified tool output.

Do not use SAP/HANA CLI, SAP clients, direct Oracle clients, SQL*Plus, `tnsping`, DB shells, `sap_query`, or alternate access paths for live production queries. Generic SAP skills and project RAG are reference/development material only; they do not authorize production access. Do not write production data, change secrets/configuration, restart services, or deploy during research.

## Skill routing

1. Read `.cline/skills/sap/SAP_SKILL_CATALOG.md` to find the relevant installed SAP skill and project reference.
2. For S/4HANA business-data questions, read relevant `rag/sap/` references first, then verify columns, joins and rows through the approved unified MES MCP query tool.
3. For material readiness, also follow `.cline/skills/material-readiness/SKILL.md`; do not mix pre-release SAP readiness with MES staging, issue, transfer, MI or destination receipt evidence.
4. For Oracle DB-link query design, use `.cline/skills/oracle/SKILL.md`; it does not relax the read-only access boundary.
5. For ABAP/CDS, CAP, BTP, HANA/SQLScript, Fiori/UI5, APIs or analytics development, read only the matching installed skill. CLI examples in those skills must not be used to bypass production query policy.

## Available semantic SAP MCP tools

- `sap_object_columns` / `sap_object_inventory`: bounded metadata discovery; empty/error results remain inconclusive.
- `sap_order_component_requirements`: SAP RESB demand by normalized AUFNR.
- `sap_verify_reference_schema`: check live DDIC field metadata for bounded SAP reference objects.
- `sap_bom_structure_evidence`: verify MAST/STPO fields, then collect bounded single-level assignment and item evidence; not a validated multi-level BOM explosion.
- `sap_material_document_evidence`: verify MATDOC fields before reading rows with required material, plant and posting-date filters; does not reconcile reversals or prove usable stock.
- `sap_order_shortage_evidence_check`: collect RESB demand and MARD stock evidence for a single order/plant; not CO24/ATP and never a final shortage verdict.
- `sap_bom_assignments`: bounded MAST assignment candidates only; not a BOM explosion.
- `sap_material_stock`: bounded raw MARD stock-category rows; not a readiness verdict.
- `sap_material_procurement_evidence` and `sap_material_readiness_evidence`: evidence snapshots with explicit missing gates.
- `oracle_mes_read_only_query`: canonical general-purpose live query path for additional schema-verified, bounded SAP/MES SELECT/WITH statements.

Do not claim multi-level BOM explosion, CO24/ATP equivalence, or end-to-end sales-to-material-document flow until those semantics and joins are independently verified and dedicated tests exist. Do not register duplicate aliases for existing capabilities.

## SAP production-order identifier rule

SAP `AUFNR` and MES SO/`ORDER_NO` represent the same production-order identifier with formatting differences. Trim leading zeroes for comparison and display (for example, Oracle `LTRIM(AUFNR, '0')`). Preserve the original SAP value when required for joins or downstream SAP operations. Do not assume candidate orders or schema fields exist without live evidence.

## Evidence and reporting

Separate project documentation, installed skill guidance, live observation, and inference. Never claim a tool call, live query, test or runtime skill discovery succeeded based only on agent prose. If structured tool-call evidence is missing, a query times out, or a page is incomplete, report `UNVERIFIED`/`GAP` and stop rather than switching access paths.
