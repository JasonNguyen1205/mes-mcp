import pytest

from mes_mcp.tools.sql_builder import build_sql_query
from mes_mcp.guardrails import validate_table_reference, label_result_status


VERIFIED_COLUMNS = ["ORDER_NO", "MATERIAL", "BATCH", "QUANTITY"]
SCHEMA_EVIDENCE = "oracle_mes_schema result for TRACE.MV_MATERIAL_ISSUE"


def build(**overrides):
    values = {
        "intent": "material issue for order",
        "source": "TRACE.MV_MATERIAL_ISSUE",
        "columns": ["ORDER_NO", "MATERIAL"],
        "verified_columns": VERIFIED_COLUMNS,
        "filters": {"ORDER_NO": "1020001"},
        "order_by": ["ORDER_NO ASC"],
        "page_size": 100,
        "offset": 0,
        "scope": "GENERAL",
        "schema_evidence": SCHEMA_EVIDENCE,
    }
    values.update(overrides)
    return build_sql_query(**values)


def test_builds_select_with_separate_binds_and_pagination():
    result = build()
    assert result["ok"] is True
    assert any("excluded from Material Readiness evidence" in warning for warning in result["warnings"])
    assert any("remains UNVERIFIED" in warning for warning in result["warnings"])
    assert result["sql"].startswith("SELECT ORDER_NO, MATERIAL FROM TRACE.MV_MATERIAL_ISSUE")
    assert "ORDER_NO = :f_1" in result["sql"]
    assert ";" not in result["sql"]
    assert result["binds"] == {"f_1": "1020001", "page_offset": 0, "page_size": 100}
    assert result["source_metadata"]["independently_verified"] is False


def test_filter_injection_remains_a_bind_value():
    payload = "' OR 1=1 --"
    result = build(filters={"ORDER_NO": payload})
    assert result["ok"] is True
    assert payload not in result["sql"]
    assert result["binds"]["f_1"] == payload


def test_rejects_ifs_sources_even_with_matching_evidence():
    """IFS remains rejected regardless of schema_evidence."""
    for candidate in ("TRACE.IFS_PRODUCTION_PLAN", "LINECONTROL.IFS_SOMETHING"):
        with pytest.raises(ValueError, match="IFS"):
            build(source=candidate, schema_evidence=f"oracle_mes_schema result for {candidate}")


def test_smt_source_requires_explicit_smt_scope():
    result = build(source="TRACE.MV_MATERIAL_ISSUE_SMT", scope="SMT", schema_evidence="oracle_mes_schema result for TRACE.MV_MATERIAL_ISSUE_SMT")
    assert result["ok"] is True


def test_rejects_columns_not_in_schema_evidence():
    result = build(columns=["ORDER_NO", "PASSWORD"])
    assert result["ok"] is False
    assert result["errors"][0]["code"] == "SQL_BUILDER_VALIDATION_ERROR"


def test_clamps_page_size_and_rejects_negative_offset():
    result = build(page_size=9000)
    assert result["ok"] is True
    assert result["pagination"]["page_size"] == 500
    assert result["binds"]["page_size"] == 500
    assert result["warnings"][-1].startswith("page_size was clamped")
    assert not build(offset=-1)["ok"]


def test_requires_deterministic_order_by():
    assert not build(order_by=[])["ok"]
    assert not build(order_by=["ORDER_NO DESC; DROP TABLE X"])["ok"]


def test_rejects_missing_schema_evidence_and_non_scalar_filter_values():
    assert not build(schema_evidence="")["ok"]
    assert not build(filters={"ORDER_NO": ["1020001"]})["ok"]


# ---- Guardrail enforcement tests (Admin Rules) ----


def test_validate_table_reference_rejects_ifs_named_tables():
    """Admin Rule 99-ifs-exclusion: IFS-named tables rejected."""
    for candidate in ("TRACE.IFS_PRODUCTION_PLAN", "trace.ifs_material_alloc", "LINECONTROL.ifs_thing"):
        with pytest.raises(ValueError, match="IFS"):
            validate_table_reference(candidate)


def test_validate_table_reference_scope_aware_for_component_used():
    """validate_table_reference no longer broadly rejects COMPONENT_USED — only for MATERIAL_READINESS scope."""
    # GENERAL scope (default) does not block COMPONENT_USED
    validate_table_reference("TRACE.COMPONENT_USED")  # should not raise

    # But IFS rejection remains unconditional
    with pytest.raises(ValueError, match="IFS"):
        validate_table_reference("TRACE.IFS_PRODUCTION_PLAN")


def test_sql_builder_enforces_material_readiness_source_exclusions():
    result = build(scope="MATERIAL_READINESS")
    assert result["ok"] is False
    assert "excluded from Material Readiness" in result["errors"][0]["message"]


def test_material_readiness_sources_are_excluded_by_scope():
    """Forbidden source families cannot be used as Material Readiness evidence."""
    for source in (
        "TRACE.COMPONENT_USED",
        "TRACE.MV_MATERIAL_ISSUE",
        "TRACE.MV_MATERIAL_ISSUE_SMT",
        "TRACE.WAREHOUSE_TRANSFER",
        "TRACE.V_MATERIAL_FULFILL_FG_STATUS",
        "TRACE.DATA_MI",
        "TRACE.MI_QPA",
    ):
        with pytest.raises(ValueError, match="excluded from Material Readiness"):
            validate_table_reference(source, scope="MATERIAL_READINESS")

    # The same genealogy table remains available outside readiness scope.
    validate_table_reference("TRACE.COMPONENT_USED", scope="TRACEABILITY")


def test_label_result_status_scoped_unknown_not_global_zero():
    """Admin Rule: empty/error/timeout → scoped unknown, not zero activity."""
    assert label_result_status(0) == "NOT_FOUND"
    assert label_result_status(15) == "VERIFIED"
    assert label_result_status(0, had_error=True) == "UNVERIFIED"
    assert label_result_status(0, had_timeout=True) == "UNVERIFIED"


def test_label_result_status_error_overrides_empty():
    """Error/timeout takes precedence over row count."""
    assert label_result_status(50, had_error=True) == "UNVERIFIED"
    assert label_result_status(50, had_timeout=True) == "UNVERIFIED"


# ---- SQL and table reference guardrails regression coverage ----


def test_validate_table_reference_restores_schema_and_table_allowlists():
    validate_table_reference("TRACE.V_PRODUCTION_PLAN")
    validate_table_reference("TRACE.MV_MATERIAL_ISSUE")
    validate_table_reference("TRACE.COMPONENT_USED")  # traceability outside readiness only
    validate_table_reference("TRACE.MASTER_PRODUCTION_SCHEDULE")  # admin-approved MR schedule source
    validate_table_reference("LINECONTROL.LINE_LAST_STATE")
    validate_table_reference("SAPSR3.MATDOC@S4")
    validate_table_reference('SAPSR3."/SCWM/AQUA"@S4')
    with pytest.raises(ValueError, match="Schema"):
        validate_table_reference("PUBLIC.USERS")
    validate_table_reference("TRACE.ARBITRARY_TABLE")
    validate_table_reference("LINECONTROL.ARBITRARY_VIEW")
    with pytest.raises(ValueError, match="@S4"):
        validate_table_reference("SAPSR3.MATDOC")
    # Admin Rule permits bounded SAPSR3.<OBJECT>@S4 attempts when the
    # repository allowlist is incomplete; live execution remains MCP-only.
    validate_table_reference(
        "SAPSR3.VBAK@S4", schema_evidence="reference-driven bounded query"
    )


def test_validate_read_only_sql_allows_only_quoted_ewm_namespace_sources_on_s4():
    from mes_mcp.guardrails import validate_read_only_sql
    sql = 'SELECT RAWTOHEX(MATID) FROM SAPSR3."/SCWM/AQUA"@S4 WHERE MANDT = :mandt'
    assert validate_read_only_sql(sql) == sql
    with pytest.raises(ValueError, match='namespace|@S4'):
        validate_read_only_sql('SELECT * FROM SAPSR3."/SCWM/UNAPPROVED"@S4 WHERE MANDT = :mandt')
    with pytest.raises(ValueError, match='quoted|namespace|@S4'):
        validate_read_only_sql('SELECT * FROM SAPSR3./SCWM/AQUA@S4 WHERE MANDT = :mandt')
    with pytest.raises(ValueError, match='@S4'):
        validate_read_only_sql('SELECT * FROM SAPSR3."/SCWM/AQUA" WHERE MANDT = :mandt')


def test_validate_read_only_sql_restricts_dwh_prod_to_trace_schema():
    from mes_mcp.guardrails import validate_read_only_sql

    sql = "SELECT GR_GI, BUDAT_MKPF, COSTS FROM TRACE.V_MATERIAL_IN_OUT@DWH_PROD WHERE BUDAT_MKPF >= :date_from"
    assert validate_read_only_sql(sql) == sql
    assert validate_read_only_sql("SELECT OWNER, TABLE_NAME FROM ALL_TAB_COLUMNS@DWH_PROD WHERE OWNER = 'TRACE'")
    with pytest.raises(ValueError, match="TRACE schema only"):
        validate_read_only_sql("SELECT * FROM SAP.MATERIAL@DWH_PROD WHERE MATERIAL_NUMBER = :material")
    assert validate_read_only_sql("SELECT * FROM TRACE.ARBITRARY_TABLE@DWH_PROD WHERE ID = :id")
    with pytest.raises(ValueError, match="TRACE schema only"):
        validate_read_only_sql("SELECT * FROM PUBLIC.ARBITRARY_TABLE@DWH_PROD")
    with pytest.raises(ValueError, match="OWNER = 'TRACE'"):
        validate_read_only_sql("SELECT OWNER, TABLE_NAME FROM ALL_TAB_COLUMNS@DWH_PROD")


def test_validate_read_only_sql_accepts_with_and_ignores_literals_comments():
    from mes_mcp.guardrails import validate_read_only_sql
    sql = "WITH x AS (SELECT 'UPDATE' AS note FROM dual) SELECT * FROM x -- DELETE"
    assert validate_read_only_sql(sql) == sql


def test_validate_read_only_sql_rejects_multiple_statements_and_dynamic_sql():
    from mes_mcp.guardrails import validate_read_only_sql
    with pytest.raises(ValueError, match="Multiple"):
        validate_read_only_sql("SELECT 1 FROM dual; SELECT 2 FROM dual")
    with pytest.raises(ValueError, match="DML/DDL|executable"):
        validate_read_only_sql("SELECT DBMS_SQL.PARSE('x') FROM dual")
    with pytest.raises(ValueError, match="FOR UPDATE"):
        validate_read_only_sql("SELECT * FROM dual FOR UPDATE")


def test_validate_tool_call_allows_context_only_and_blocks_live_sap_tools():
    from mes_mcp.guardrails import GuardrailViolationError, validate_tool_call
    assert validate_tool_call("sap_knowledge_search") == "sap_knowledge_search"
    assert validate_tool_call("sap_allowed_objects") == "sap_allowed_objects"
    for name in (
        "sap_object_columns", "sap_material_readiness_evidence",
        "sap_order_component_requirements", "sap_query", "sap_query_metadata",
        "sap_query_allowed_objects", "sap_material_readiness_order_discovery",
    ):
        with pytest.raises(GuardrailViolationError, match="oracle_mes_read_only_query"):
            validate_tool_call(name)
