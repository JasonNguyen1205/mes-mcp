# MES MCP

MCP services for MES traceability and SAP S/4 evidence workflows.

## Architecture

```text
MES MCP (src/mes_mcp)
  ├─ Oracle MES / TRACE / LINECONTROL
  ├─ MES RAG and traceability workflows
  ├─ production reporting
  └─ agent/workspace support

SAP MCP (src/sap_mcp)
  └─ read-only SAP S/4 evidence via Oracle DB link S4
```

MES and SAP are separate MCP packages.

## Run

```bash
uv sync
uv run python -m unittest discover -s tests -v
uv run python -m mes_mcp
```

SAP MCP can be started independently:

```bash
uv run python -m sap_mcp
```

## Configuration

All application settings use the `MES_MCP_*` namespace. Oracle credentials use `DB_*` variables and the stable pseudonym key uses `MES_MCP_PSEUDONYM_KEY`. Keep `.env` private.

## MES capabilities

- Oracle schema/object discovery
- MES routing and station analysis
- order research and timeline
- material transfer evidence
- ICT/HV/FT/rework/FPY evidence
- serial genealogy and traceability
- MES RAG search
- daily production reporting

## SAP capabilities

- SAP S/4 metadata/evidence access through the fixed Oracle DB link `S4`
- read-only object and knowledge workflows
- no SAP writes are exposed

## Cline MCP

Cline should launch the MES server through the project wrapper:

```json
{
  "command": "/home/jason_nguyen/mes-mcp/scripts/run-mcp.sh",
  "args": []
}
```

The SAP server is configured separately when SAP tools are required.
