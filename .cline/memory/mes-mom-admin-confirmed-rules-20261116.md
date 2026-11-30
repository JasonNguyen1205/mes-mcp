# MES/MOM Shared Agent Memory — 2026-11-16

Canonical authority: `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`.
All MES Anything agents, sub-agents, Cline tasks, report generators and learning workers must load this file before interpreting manufacturing process or genealogy data.

## Administrator-confirmed identifiers
- Each physical SMT panel has its own SMT Panel Barcode. It identifies the panel, not the individual product.
- MI / Link Panel links the SMT Panel Barcode to the individual MES UID.
- MES UID = internal barcode = FRIWO barcode for the individual unit identity in the applicable production genealogy. Treat these as aliases/roles for one identity, not three independent serials.
- Customer Barcode is the customer-facing serial and includes both GSID and legacy STIHL serial families. Distinguish source family only when supported by source evidence.
- SAP HU Box is represented by `FINISHED_GOOD_PS.BARCODE_BOX`, with barcode convention prefix `1`.
- SAP HU Pallet is represented by `FINISHED_GOOD_PS.BARCODE_PALETTE`, with barcode convention prefix `2`.
- A canonical MES `ORDER_NO` beginning with `6` is a Rework Production Order.

## Canonical genealogy
SMT Panel Barcode -> [MI / Link Panel] -> MES UID / Internal Barcode / FRIWO Barcode -> [Link Barcode Housing] -> Customer Barcode (GSID or STIHL family) -> [Packing] -> SAP HU Box / SAP HU Pallet.

Do not collapse panel identity into unit identity. Do not assume every unit has all links at every lifecycle stage. Preserve link event, station, source, timestamp and current/history status.

## Order handling
Preserve raw SAP AUFNR. Normalize by removing leading zeroes to obtain canonical MES ORDER_NO; handle null/all-zero values explicitly. Detect rework only after normalization (starts with 6). Never infer the original/source order of a rework order without an explicit relationship.

## MES/MOM interpretation rules
- Separate SAP order/operation/work-center context, MES routing definition and actual station execution evidence.
- Distinguish BOM requirement, reservation, procurement, goods movement, line-side delivery, consumption/backflush and return.
- A BOM or transfer record alone does not prove consumption or line-side readiness.
- Distinguish planned route from observed unit/station events.
- Treat box and pallet as separate HU levels; preserve pack/unpack/cancel history.
- Model genealogy using explicit evidence and supported cardinality, including many-to-many relationships where applicable.
- Missing current links do not prove that a relationship never existed; use history only when a matching history record supports it.
- Keep current state, event time, ingestion time, source freshness, units and evidence scope distinct.
- Administrator-confirmed local semantics take precedence over conflicting code interpretation. Record implementation/data conflicts as validation tasks.
- Production analysis remains read-only through the approved unified MES MCP path.

## SAP/S4 live-read authorization — 2026-11-25
- User explicitly re-enabled live SAP S/4HANA / `@S4` queries across MES Anything.
- Use only unified MES MCP `oracle_mes_read_only_query` through authenticated Local Cline MCP; SELECT/WITH only, verified metadata, approved object/schema allowlists, binds, narrow predicates, deterministic bounded pagination and explicit timeouts.
- Keep production read-only. No direct Oracle/SQL*Plus/SAP/HANA clients, tnsping, DB shells, direct Elasticsearch, alternate transports, DML/DDL, writes, MV refreshes, configuration/secrets changes, service restarts or deployments without separate authorization.
- Use `sap_query_mined_data` for indexed snapshots; never confuse those with live SAP observations. See `inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md`.

## Reporting requirements
- Material reports must show material number AND verified material description, plant, order, quantity, UOM, status and evidence source where available.
- Keep required, reserved, available, transferred, consumed and shortage quantities semantically separate.
- Never convert missing data, failed queries or incomplete pagination into zero or a confirmed shortage.
- Mark conclusions VERIFIED, PARTIALLY VERIFIED or UNVERIFIED; separate fact from hypothesis.
- Preserve source scope, time range, freshness, grain, pagination completeness and caveats.

## Learning / promotion
Use Discover -> Understand -> Validate -> Approve -> Promote. Agents may discover and propose; only approved evidence is promoted as trusted business knowledge. Repository/RAG file updates are not proof of vector ingestion or downstream retrieval. Verify each configured consumer independently and record PASS/FAILED/BLOCKED/NOT_APPLICABLE.

## Required first read
`/home/jason_nguyen/mes-mcp/rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`
Also read the relevant detailed policies from `rag/mes/RAG_INDEX.md` and `rag/mes-anything/README.md`.
