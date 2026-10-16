# MES MCP

A unified MCP application for MES traceability, production intelligence, and read-only SAP S/4 evidence workflows.

## Architecture

```text
MES MCP (src/mes_mcp) — one server and one tool registry
  ├─ MES domain: Oracle TRACE / LINECONTROL, traceability, routing, station/test evidence
  ├─ SAP domain: allowlisted SAP S/4 metadata and procurement/material evidence via DB link S4
  ├─ Intelligence: intent classification, evidence graph, production timeline engine
  ├─ Learning cycle: live-data candidates, evidence validation, RAG promotion gates
  ├─ Safety: guardrails (denylist), error classification, result cache
  ├─ RAG: MES and SAP domain knowledge, retrieved before analysis
  └─ Agent/runtime/workspace support

Remote Desktop Commander → Local Cline MCP → Cline CLI → unified MES MCP
```

MES and SAP remain distinct domain boundaries, but SAP tools are registered inside the MES MCP application. There is no separately deployed SAP MCP server.

## Run

```bash
uv sync
uv run python -m unittest discover -s tests -v
uv run python -m mes_mcp
```

## Configuration

All application settings use the `MES_MCP_*` namespace. Oracle credentials use `DB_*` variables and the stable pseudonym key uses `MES_MCP_PSEUDONYM_KEY`. Keep `.env` private.

Full config surface is in [`src/mes_mcp/config.py`](src/mes_mcp/config.py):

| Key prefix | Purpose |
|---|---|
| `MES_MCP_*` | Core app settings (transport, host, port, log level) |
| `MES_MCP_MODEL_*` | Model routing and provider defaults |
| `LITELLM_*` | LiteLLM gateway configuration |
| `DB_*` | Oracle connection details |
| `MES_MCP_PSEUDONYM_KEY` | Stable pseudonym key for identifier masking |

## Safety layers

### Guardrails (`src/mes_mcp/guardrails.py`)
Enforces safety boundaries at the tool-chain level:
- **Forbidden tools**: absolute block list (e.g. `sap_mcp`, `oracle_mes_sap_query`).
- **Allowed schemas**: TRACE, LINECONTROL, SAPSR3 only.
- **Read-only enforcement**: regex validation that rejects any SQL containing DML/DDL keywords.

### Error classification (`src/mes_mcp/error_classification.py`)
Classifies MCP tool-call errors into typed categories with retry policies:

| Category | Retry | Example |
|---|---|---|
| `validation` | No retry | Schema/input validation failure |
| `timeout` | Exponential backoff | Query or call timeout |
| `connection` | Exponential backoff | Oracle/MCP connection lost |
| `guardrail` | No retry | Guardrail violation |
| `transient` | Jittered backoff | Network glitch, 5xx equivalent |
| `partial_result` | Immediate | Some results returned, may need retry |

### Result cache (`src/mes_mcp/connectors/result_cache.py`)
SQLite WAL-backed result cache for read-only Oracle queries:
- Deterministic cache key from whitespace-normalized SQL and type-safe bind serialization.
- Per-entry TTL: MATDOC-heavy queries expire faster (120 s default); all others after 3600 s.
- Aggregate payload cap of 256 MiB via LRU eviction; max 10,000 entries.
- Single-flight keyed by cache key so concurrent misses issue only one underlying query.

## Intelligence capabilities

The intelligence layer understands MES semantics, builds evidence graphs, and reasons over verified live evidence:

- **Intent classification**: Routes natural-language questions to evidence plans (order_report, find_orders_by_part, routing, genealogy, production_timeline, quality_wip_material).
- **Evidence graph**: Builds `EvidenceGraph` with typed nodes (identity, planning_routing, genealogy, actual_production, finished_packing, quality, material, line_control) and contradictions detection.
- **Production timeline engine**: Unified SO timeline from routing → genealogy → units → operations → station events → tests → rework → FPY → WIP → materials → finished/packing.
- **Learning cycle**: Bounded live MES queries detect gaps vs RAG; validated candidates enter curated knowledge; human review required before RAG promotion.

## MES capabilities

- Oracle schema/object discovery across TRACE and LINECONTROL
- MES routing, station analysis, SO genealogy, and production timelines
- ICT/HV/FT/rework/FPY and finished-goods/packing evidence
- MES RAG search and evidence validation
- Read-only production reporting

## SAP domain capabilities (inside MES MCP)

- SAP S/4 connection and allowlisted object metadata through Oracle DB link `S4`
- Curated SAP/MES knowledge search
- Local MES-loaded material requirements and PO projection evidence
- Material readiness evidence with explicit uncertainty boundaries
- MES line-staging readiness, distinct from SAP ATP or plant-wide stock readiness

SAP tool responses must not imply order allocation, current stock, GR/IQC completion, or a READY state unless those semantics are supported by validated live evidence. All database access is read-only; RAG is contextual knowledge, not proof of current operational facts.

## Cline MCP integration

On `FVN-ML-001`, the configured Cline entry `mes-mcp` currently uses the
managed Streamable HTTP service at `http://127.0.0.1:8000/mcp`, supervised by
`mes-mcp-http.service` (user systemd). The unified server exposes MES, SAP,
intelligence, and utility tools in one registry; verified tool inventory was 87+
on 2026-10-14. A safe `health_check` call returned `status=ok`.

For standalone stdio use, the project wrapper remains available:

```json
{
  "command": "/home/jason_nguyen/mes-mcp/scripts/run-mcp.sh",
  "args": []
}
```

Project scripts in [`scripts/`](scripts/):

| Script | Purpose |
|---|---|
| `run-mcp.sh` | Start the MCP server (stdio transport) |
| `run-learning-cycle.sh` | Run the learning cycle against live MES data |
| `validate_all_large_candidates.py` | Validate large-learning candidates against RAG coverage |
| `validate_all_small_candidates.py` | Validate small-learning candidates against RAG coverage |

The live Cline settings are in `/home/jason_nguyen/.cline/data/settings/cline_mcp_settings.json`.
Do not copy credentials into this repository. See the MES Anything operational
runbook at `/home/jason_nguyen/mes-anything/docs/mcp-services-and-cline-setup.md`
for the combined service topology and validation steps.

## Material-data terminology

Use the canonical definitions in [`rag/mes/MATERIAL_DATA_TERMINOLOGY.md`](rag/mes/MATERIAL_DATA_TERMINOLOGY.md): SAP is the ERP; the user-facing material section is “Thông tin nguyên vật liệu đã được load xuống MES”. Legacy database identifiers are preserved but do not define the ERP system.
