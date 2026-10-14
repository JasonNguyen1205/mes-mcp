"""Deprecated standalone server entry point. SAP tools are hosted by the unified MES MCP.

The module remains only to produce a clear migration error for old launch commands.
Connector compatibility helpers live in :mod:`sap_mcp.oracle`; registered tools live in
:mod:`mes_mcp.tools.sap`.
"""


def main() -> None:
    raise SystemExit(
        "Standalone SAP MCP has been retired. Configure and launch the unified MES MCP "
        "using scripts/run-mcp.sh or `uv run python -m mes_mcp`."
    )


if __name__ == "__main__":
    main()
