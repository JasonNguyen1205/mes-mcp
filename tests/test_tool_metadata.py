from mes_mcp.tool_metadata import annotations_for_tool


def test_mes_read_only_query_tool_advertises_read_only_hint():
    annotations = annotations_for_tool("oracle_mes_read_only_query", "SELECT/WITH-only query")
    assert annotations.readOnlyHint is True
    assert annotations.destructiveHint is False
    assert annotations.idempotentHint is True


def test_report_delivery_tool_advertises_action_and_open_world_hints():
    annotations = annotations_for_tool(
        "oracle_mes_deliver_daily_report",
        "Deliver the generated report through an external channel",
    )
    assert annotations.readOnlyHint is False
    assert annotations.destructiveHint is True
    assert annotations.openWorldHint is True


def test_research_job_creation_is_not_misclassified_as_read_only():
    annotations = annotations_for_tool("mes_research_job_create", "Create a durable research job")
    assert annotations.readOnlyHint is False
    assert annotations.destructiveHint is True


def test_annotations_do_not_grant_authorization():
    annotations = annotations_for_tool("sap_object_inventory", "Read-only SAP metadata inventory")
    assert annotations.readOnlyHint is True
    # The MCP client still requires Allow / Always Allow / Deny regardless of these hints.


def test_register_tool_records_explicit_read_only_review_metadata():
    from mes_mcp.tool_metadata import register_tool

    class StubServer:
        def tool(self, *args, **kwargs):
            return lambda function: function

    server = StubServer()
    decorator = register_tool(
        server,
        name="oracle_mes_read_snapshot",
        exposure="read_only_verified",
        reviewed_by="admin@example.com",
        reviewed_at="2026-12-10",
        review_ref="PR-123",
    )

    @decorator
    def read_snapshot():
        """Read-only snapshot; does not write."""
        return {}

    assert read_snapshot.__mcp_exposure__ == {
        "exposure": "read_only_verified",
        "reviewed_by": "admin@example.com",
        "reviewed_at": "2026-12-10",
        "review_ref": "PR-123",
    }


def test_register_tool_rejects_action_tool_marked_read_only():
    import pytest

    from mes_mcp.tool_metadata import register_tool

    class StubServer:
        def tool(self, *args, **kwargs):
            return lambda function: function

    decorator = register_tool(
        StubServer(),
        name="oracle_mes_write_snapshot",
        exposure="read_only_verified",
        reviewed_by="admin",
        reviewed_at="2026-12-10",
        review_ref="PR-124",
    )

    with pytest.raises(ValueError, match="positive readOnlyHint"):
        @decorator
        def write_snapshot():
            """Read-only snapshot; does not write."""
            return {}
