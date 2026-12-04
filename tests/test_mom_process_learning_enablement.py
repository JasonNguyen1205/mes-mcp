"""Offline regression tests wired to actual MES MCP production modules.

These tests validate tool registration, contract-to-registry consistency,
the production evidence gate, station-versus-packing evidence, SO report
aggregation, timeline event preservation, SAP key normalization and RAG
retrieval. They do not execute live SQL or certify production-row semantics.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from mes_mcp.connectors import oracle_mes as oracle_mes_connector
from mes_mcp.connectors.oracle_mes import (
    so_production_evidence,
    so_report,
    so_station_throughput,
    so_timeline,
)
from mes_mcp.connectors.sap_oracle import _normalize_aufnr
from mes_mcp.tools import oracle_mes as oracle_mes_tools
from mes_mcp.tools.oracle_mes import (
    _mes_rag_search,
    _validate_mes_report_evidence,
    build_oracle_mes_bundle,
)
from mes_mcp.tools.sap import build_sap_bundle
from mes_mcp.tools.traceability import (
    TraceabilityQuery,
    build_traceability_bundle,
    build_traceability_stub,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
REPORT_CONTRACTS = REPO_ROOT / "docs" / "learning" / "MES_MOM_REPORT_CONTRACTS_2026-11-16.md"


@pytest.fixture(scope="module")
def registered_tools() -> frozenset[str]:
    bundles = (
        build_oracle_mes_bundle(),
        build_sap_bundle(),
        build_traceability_bundle(),
    )
    return frozenset(tool.name for bundle in bundles for tool in bundle.tools)


def test_six_report_contracts_exist_and_reference_registered_tools(
    registered_tools: frozenset[str],
) -> None:
    contract_text = REPORT_CONTRACTS.read_text(encoding="utf-8")
    contract_names = re.findall(r"^## Contract \d+: .+$", contract_text, re.MULTILINE)
    referenced_tools = set(re.findall(r"mes-mcp__([A-Za-z0-9_]+)", contract_text))

    assert len(contract_names) == 6
    assert referenced_tools
    assert referenced_tools <= registered_tools, (
        f"Unregistered report tools: {sorted(referenced_tools - registered_tools)}"
    )


def test_traceability_preview_is_a_fixed_placeholder() -> None:
    """The legacy preview handler must remain visibly non-production."""
    records = build_traceability_stub(
        TraceabilityQuery(lot_number="LOT-TEST", material_code="PART-TEST")
    )
    assert len(records) == 1
    assert records[0].station == "unconfigured"
    assert records[0].timestamp == "1970-01-01T00:00:00Z"


def test_station_throughput_tool_is_registered_but_marked_unverified(
    registered_tools: frozenset[str],
) -> None:
    assert "oracle_mes_so_station_throughput" in registered_tools
    descriptor = next(
        tool
        for tool in build_oracle_mes_bundle().tools
        if tool.name == "oracle_mes_so_station_throughput"
    )
    assert "UNVERIFIED" in descriptor.description


def test_station_throughput_handler_returns_unverified_without_live_query() -> None:
    result = so_station_throughput(order_no="1023944", station="BB")
    assert result["status"] == "UNVERIFIED_SOURCE_EXCLUDED"
    assert result["rows"] == []
    assert result["candidate_source_status"] == (
        "UNVERIFIED_FOR_SO_TO_PRODUCTION_ORDER_BRIDGE"
    )


def test_report_evidence_gate_passes_only_with_matching_source_references() -> None:
    result = _validate_mes_report_evidence(
        claims=[
            {
                "claim": "The unit has a verified genealogy edge",
                "knowledge_refs": ["MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md"],
                "oracle_refs": ["TRACE.MES_INTERNAL_UID"],
            }
        ],
        knowledge_sources=[
            {"source": "MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md"}
        ],
        oracle_sources=[{"source": "TRACE.MES_INTERNAL_UID"}],
    )
    assert result["gate"] == "PASS"
    assert result["blocked_claim_count"] == 0


def test_report_evidence_gate_blocks_missing_live_source() -> None:
    result = _validate_mes_report_evidence(
        claims=[
            {
                "claim": "The order was packed",
                "knowledge_refs": ["MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md"],
                "oracle_refs": ["TRACE.FINISHED_GOOD_PS"],
            }
        ],
        knowledge_sources=[
            {"source": "MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md"}
        ],
        oracle_sources=[],
    )
    assert result["gate"] == "BLOCKED"
    assert result["claims"][0]["status"] == "BLOCKED"
    assert "no matching live Oracle source" in result["claims"][0]["missing"]


def test_report_evidence_gate_does_not_pass_empty_claim_set() -> None:
    result = _validate_mes_report_evidence([], [], [])
    assert result["gate"] == "BLOCKED"


def test_so_production_evidence_separates_station_from_packing_and_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_rows(sql: str, binds: dict, limit: int, timeout_ms: int) -> list[dict]:
        if "TRACE.FINISHED_GOOD_PS" in sql:
            return [{
                "PACKED_ROWS": 12,
                "DISTINCT_UNITS": 12,
                "BOXES": 2,
                "PALLETS": 1,
                "FIRST_PACKING": "2026-11-16T08:00:00",
                "LAST_PACKING": "2026-11-16T10:00:00",
            }]
        if "TRACE.DATA_HIGH_VOLTAGE" in sql:
            return [{
                "RECORDS": 15,
                "UNITS": 12,
                "FIRST_EVENT": "2026-11-16T07:00:00",
                "LAST_EVENT": "2026-11-16T10:00:00",
                "STATUS_1_RECORDS": 14,
                "STATUS_0_RECORDS": 1,
            }]
        if "TRACE.DATA_REWORK" in sql:
            raise RuntimeError("source unavailable")
        return [{
            "RECORDS": 0,
            "UNITS": 0,
            "FIRST_EVENT": None,
            "LAST_EVENT": None,
            "STATUS_1_RECORDS": 0,
            "STATUS_0_RECORDS": 0,
        }]

    monkeypatch.setattr(oracle_mes_connector, "_rows", fake_rows)

    result = so_production_evidence("SO-1", "PART-1")

    assert result["status"] == "partial"
    assert result["actual_evidence_found"] is True
    assert result["station_actual_evidence_found"] is True
    assert result["packing_evidence_found"] is True
    assert result["packing_evidence"]["units"] == 12
    assert [item["source"] for item in result["evidence"]] == [
        "TRACE.DATA_HIGH_VOLTAGE"
    ]
    statuses = {item["source"]: item["status"] for item in result["sources"]}
    assert statuses["TRACE.DATA_ICT"] == "empty"
    assert statuses["TRACE.DATA_REWORK"] == "error"
    assert result["source_errors"] == [
        {"source": "TRACE.DATA_REWORK", "error": "RuntimeError"}
    ]


def test_so_report_reads_nested_routing_and_separate_production_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        oracle_mes_connector,
        "_shop_order_identity",
        lambda order_no, part_no: (
            [{"ORDER_NO": order_no, "PART_NO": part_no}],
            "TRACE.MV_PP_ORDER + TRACE.SHOP_ORDER_HISTORY",
            None,
        ),
    )
    monkeypatch.setattr(
        oracle_mes_connector,
        "resolve_so_routing",
        lambda order_no, part_no: {
            "sap_operation_context": {
                "source": "TRACE.SAP_OPERATION_LIST",
                "operations": [{"OPERATION_NO": "0010"}],
            },
            "mes_routing": {
                "source": "TRACE.ROUTING + TRACE.ROUTING_STATION",
                "stations": [{"STATION_ID": 1}],
            },
        },
    )
    monkeypatch.setattr(
        oracle_mes_connector,
        "resolve_so_genealogy",
        lambda order_no, part_no: {
            "verified": True,
            "genealogy_source": "TRACE.MES_INTERNAL_UID",
        },
    )
    monkeypatch.setattr(
        oracle_mes_connector,
        "so_production_evidence",
        lambda order_no, part_no: {
            "actual_evidence_found": True,
            "station_actual_evidence_found": True,
            "packing_evidence_found": True,
            "sources": [
                {"source": "TRACE.FINISHED_GOOD_PS"},
                {"source": "TRACE.DATA_HIGH_VOLTAGE"},
            ],
            "evidence": [{"source": "TRACE.DATA_HIGH_VOLTAGE"}],
        },
    )

    result = so_report("SO-1", "PART-1")
    matrix = result["evidence_contract"]["evidence_matrix"]

    assert matrix == {
        "identity": True,
        "planning": True,
        "mes_route": True,
        "actual_production": True,
        "finished_packing": True,
        "genealogy": True,
    }
    assert result["evidence_contract"]["confidence"] == "strong"
    assert {
        item["source"] for item in result["evidence_contract"]["provenance"]
    } >= {
        "TRACE.MV_PP_ORDER + TRACE.SHOP_ORDER_HISTORY",
        "TRACE.SAP_OPERATION_LIST",
        "TRACE.ROUTING + TRACE.ROUTING_STATION",
        "TRACE.MES_INTERNAL_UID",
        "TRACE.FINISHED_GOOD_PS",
        "TRACE.DATA_HIGH_VOLTAGE",
    }


def test_so_timeline_preserves_repeated_events_and_uses_finished_good_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        oracle_mes_connector,
        "resolve_so_routing",
        lambda order_no, part_no: {"mes_routing": {"stations": []}},
    )
    monkeypatch.setattr(
        oracle_mes_connector,
        "resolve_so_genealogy",
        lambda order_no, part_no: {"verified": True, "linked_orders": ["PCBA-1"]},
    )
    monkeypatch.setattr(
        oracle_mes_connector,
        "order_station_history",
        lambda order_no, limit, part_no: {
            "events": [
                {
                    "SOURCE_TABLE": "DATA_HIGH_VOLTAGE",
                    "EVENT_TIME": "2026-11-16T08:00:00",
                    "BARCODE": "UNIT-1",
                    "STATUS": 1,
                },
                {
                    "SOURCE_TABLE": "DATA_HIGH_VOLTAGE",
                    "EVENT_TIME": "2026-11-16T08:01:00",
                    "BARCODE": "UNIT-2",
                    "STATUS": 0,
                },
                {
                    "SOURCE_TABLE": "FINISHED_GOOD_PS",
                    "EVENT_TIME": "2026-11-16T08:02:00",
                    "BARCODE": "UNIT-1",
                    "BARCODE_BOX": "BOX-1",
                },
            ],
            "source_status": [{"source_table": "DATA_HIGH_VOLTAGE", "status": "ok"}],
            "complete": True,
            "truncated": False,
        },
    )
    monkeypatch.setattr(
        oracle_mes_connector,
        "line_current_state",
        lambda order_no: {
            "rows": [
                {
                    "LAST_UPDATE": "2026-11-16T08:03:00",
                    "LINE": "Assembly 1",
                    "ORDER_NO_WIP": "SO-WIP-1",
                }
            ]
        },
    )
    monkeypatch.setattr(
        oracle_mes_connector,
        "result_data_blob_sample",
        lambda **kwargs: pytest.fail("Timeline must not substitute an ICT BLOB for packing rows"),
    )

    result = so_timeline("SO-1", "PART-1")
    station_events = [
        event for event in result["events"]
        if event["source_table"] == "TRACE.DATA_HIGH_VOLTAGE"
    ]

    assert result["event_count"] == 4
    assert len(station_events) == 2
    assert {event["barcode"] for event in station_events} == {"UNIT-1", "UNIT-2"}
    assert any(event["event_type"] == "finished_packing" for event in result["events"])
    assert result["genealogy"]["linked_orders"] == ["PCBA-1"]
    assert result["complete"] is True


def test_so_timeline_handler_import_is_registered() -> None:
    assert callable(oracle_mes_tools.so_timeline)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1023944", "000001023944"),
        ("000001023944", "000001023944"),
        ("000000000006", "000000000006"),
        ("", None),
        ("000000000000", None),
        ("12A3944", None),
        ("1234567890123", None),
    ],
)
def test_production_aufnr_normalizer(raw: str, expected: str | None) -> None:
    assert _normalize_aufnr(raw) == expected


def test_normalized_order_six_prefix_is_detectable_without_mutating_raw_key() -> None:
    raw_order_no = "000000000006"
    normalized_aufnr = _normalize_aufnr(raw_order_no)
    assert normalized_aufnr is not None
    canonical_order_no = normalized_aufnr.lstrip("0")
    assert canonical_order_no.startswith("6")
    assert raw_order_no == "000000000006"


@pytest.mark.parametrize(
    ("query", "expected_source"),
    [
        (
            "MES MOM report contracts traceability genealogy",
            "MES_MOM_REPORT_ROUTER_AND_EXACT_ENTITY_TRACEABILITY_2026-11-27.md",
        ),
        (
            "MES MOM process catalogue routing execution",
            "MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md",
        ),
    ],
)
def test_mes_rag_search_retrieves_new_canonical_documents(
    query: str, expected_source: str
) -> None:
    result = _mes_rag_search(query=query, limit=20)
    sources = {item["source"] for item in result["results"]}
    assert result["retrieval"] == "lexical_keyword_with_freshness_classification"
    assert expected_source in sources
    assert all("freshness_status" in item and "is_current" in item for item in result["results"])
