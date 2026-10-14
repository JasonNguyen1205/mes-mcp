# MES MCP

A unified MCP application for MES traceability, production intelligence, and read-only SAP S/4 evidence workflows.

## Architecture

```text
MES MCP (src/mes_mcp) — one server and one tool registry
  ├─ MES domain: Oracle TRACE / LINECONTROL, traceability, routing, station/test evidence
  ├─ SAP domain: allowlisted SAP S/4 metadata and procurement/material evidence via DB link S4
  ├─ RAG: MES and SAP domain knowledge, retrieved before analysis
  ├─ Evidence-gated intelligence, timelines, and reporting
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
`mes-mcp-http.service` (user systemd). The unified server exposes MES and SAP
tools in one registry; the verified MCP inventory contained 87 tools on
2026-10-14. A safe `health_check` call returned `status=ok`.

For standalone stdio use, the project wrapper remains available:

```json
{
  "command": "/home/jason_nguyen/mes-mcp/scripts/run-mcp.sh",
  "args": []
}
```

The live Cline settings are in `/home/jason_nguyen/.cline/data/settings/cline_mcp_settings.json`.
Do not copy credentials into this repository. See the MES Anything operational
runbook at `/home/jason_nguyen/mes-anything/docs/mcp-services-and-cline-setup.md`
for the combined service topology and validation steps.

## Material-data terminology

Use the canonical definitions in [`rag/mes/MATERIAL_DATA_TERMINOLOGY.md`](rag/mes/MATERIAL_DATA_TERMINOLOGY.md): SAP is the ERP; the user-facing material section is “Thông tin nguyên vật liệu đã được load xuống MES”. Legacy database identifiers are preserved but do not define the ERP system.
