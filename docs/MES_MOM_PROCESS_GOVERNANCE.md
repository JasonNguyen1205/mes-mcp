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

## Reporting requirements
- Material reports must show material number AND verified material description, plant, order, quantity, UOM, status and evidence source where available.
- Keep required, reserved, available, transferred, consumed and shortage quantities semantically separate.
- Never convert missing data, failed queries or incomplete pagination into zero or a confirmed shortage.
- Mark conclusions VERIFIED, PARTIALLY VERIFIED or UNVERIFIED; separate fact from hypothesis.
- Preserve source scope, time range, freshness, grain, pagination completeness and caveats.

## Learning / promotion
Use Discover -> Understand -> Validate -> Approve -> Promote. Agents may discover and propose; only evidence-validated and approved content is promoted as trusted business knowledge. Immediately after promotion, automatically trigger the approved AnythingLLM publishing workflow (including its configured Qdrant-backed collection) in the same work cycle; no separate sync request is required. Verify ingestion manifest, embedding/index completion and exact-source retrieval independently. Repository/RAG file updates are not proof of downstream retrieval. Record PASS/FAILED/BLOCKED/NOT_APPLICABLE per target. Never auto-publish hypotheses, unapproved drafts, restricted content or volatile production facts.

## Current learning artifacts — 2026-11-16
- Candidate process catalogue: `docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md`.
- Draft six report contracts: `docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md`; 22 referenced tool names were checked against 87 registered descriptors. This is code mapping only, not live evidence validation.
- Learning-cycle summary: `docs/learning/MES_MOM_PROCESS_LEARNING_2026-11-16.md`.
- Consumer ledger: `docs/learning/MES_MOM_CONSUMER_SYNC_2026-11-16.md`; overall state SYNC_PARTIAL. AnythingLLM/Qdrant ingestion was not attempted.
- Keep these artifacts outside canonical RAG until the Validate and Approve gates pass. The RAG index carries pointers only.

## Required first read
`/home/jason_nguyen/mes-mcp/rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`
Also read the relevant detailed policies from `rag/mes/RAG_INDEX.md` and `rag/mes-anything/README.md`.
