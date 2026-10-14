from mes_mcp.tools.sql_builder import build_sql_query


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


def test_rejects_unapproved_and_ifs_sources():
    assert not build(source="TRACE.IFS_PRODUCTION_PLAN")["ok"]
    assert not build(source="TRACE.MATERIAL_TRANSFER")["ok"]


def test_smt_source_requires_explicit_smt_scope():
    assert not build(source="TRACE.MV_MATERIAL_ISSUE_SMT")["ok"]
    result = build(source="TRACE.MV_MATERIAL_ISSUE_SMT", scope="SMT")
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
