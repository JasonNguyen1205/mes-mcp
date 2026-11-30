from __future__ import annotations

from unittest.mock import patch

import pytest

from mes_mcp.connectors import oracle_mes


def _uid(internal_uid: str, external_uid: str) -> dict:
    return {
        "INTERNAL_UID": internal_uid,
        "EXTERNAL_UID": external_uid,
        "CUSTOMER_UID": None,
        "ORDER_NO_PCBA": "1030248",
        "PART_NO_PCBA": "20007381",
        "ORDER_NO_FA": "1030247",
        "PART_NO_FA": "20003377",
        "CURRENT_LOCATION": "PRINT-LABEL",
        "CREATED_DATE": "2026-10-19T15:39:38",
    }


def test_so_unit_traceability_builds_exact_unit_and_packaging_matrix() -> None:
    uid_rows = [_uid("I-001", "C-001"), _uid("I-002", "C-002")]
    panel_rows = [
        {
            "PANEL_ID": 1,
            "PANEL_BARCODE": "PANEL-A",
            "PANEL_BARCODE2": "PANEL-B",
            "PCB_BARCODE": "I-001",
            "ORDER_NO": "1030248",
            "PART_NO": "20007381",
        },
        {
            "PANEL_ID": 2,
            "PANEL_BARCODE": "PANEL-C",
            "PANEL_BARCODE2": "PANEL-D",
            "PCB_BARCODE": "I-002",
            "ORDER_NO": "1030248",
            "PART_NO": "20007381",
        },
    ]
    housing_rows = [
        {
            "ORDER_NO": "1030247",
            "PART_NO": "20003377",
            "FRIWO_BARCODE": "I-001",
            "CUSTOMER_BARCODE": "C-001",
        },
        {
            "ORDER_NO": "1030247",
            "PART_NO": "20003377",
            "FRIWO_BARCODE": "I-002",
            "CUSTOMER_BARCODE": "C-002",
        },
    ]
    finished_good_rows = [
        {
            "ORDER_NO": "1030247",
            "PART_NO": "20003377",
            "INTERNAL_BARCODE": "I-001",
            "BARCODE": "C-001",
            "BARCODE_BOX": "BOX-001",
            "BARCODE_PALETTE": "PALLET-001",
            "DATE_OF_PACKING": "2026-10-22T16:00:00",
        }
    ]

    with patch.object(
        oracle_mes, "_rows", side_effect=[uid_rows, panel_rows, housing_rows, finished_good_rows]
    ) as rows:
        result = oracle_mes.so_unit_traceability(
            fa_order_no="1030247",
            fa_part_no="20003377",
            pcba_order_no="1030248",
            pcba_part_no="20007381",
        )

    assert rows.call_count == 4
    assert "order_no_pcba = :pcba_order_no" in rows.call_args_list[0].args[0]
    assert "order_no_fa = :fa_order_no" in rows.call_args_list[0].args[0]
    assert " OR " not in rows.call_args_list[0].args[0].upper()
    assert "pcb_barcode IN" in rows.call_args_list[1].args[0]
    assert "friwo_barcode IN" in rows.call_args_list[2].args[0]
    assert "internal_barcode IN" in rows.call_args_list[3].args[0]

    assert result["status"] == "PARTIAL"
    assert result["identity_chain_status"] == "VERIFIED"
    assert result["packaging_status"] == "PARTIAL"
    assert result["summary"] == {
        "unit_count": 2,
        "panel_linked_unit_count": 2,
        "housing_linked_unit_count": 2,
        "customer_external_match_unit_count": 2,
        "finished_good_internal_match_unit_count": 1,
        "finished_good_exact_pair_unit_count": 1,
        "finished_good_customer_mismatch_unit_count": 0,
        "current_finished_good_unmatched_unit_count": 1,
        "box_count": 1,
        "pallet_count": 1,
        "panel_barcode_pair_count": 2,
    }
    assert result["unit_rows"][0]["finished_good_status"] == "VERIFIED"
    assert result["unit_rows"][1]["finished_good_status"] == "NOT_FOUND_IN_CURRENT_FINISHED_GOOD_PS"
    assert result["page_exhausted"] is True
    assert result["scope_complete"] is True
    assert result["read_only"] is True


def test_so_unit_traceability_refuses_ambiguous_pcba_edge() -> None:
    genealogy = {
        "edges": [
            {
                "source": "FA-1",
                "target": "PCBA-1",
                "source_part_no_fa": "FA-PART",
                "source_part_no_pcba": "PCBA-PART-1",
            },
            {
                "source": "FA-1",
                "target": "PCBA-2",
                "source_part_no_fa": "FA-PART",
                "source_part_no_pcba": "PCBA-PART-2",
            },
        ]
    }
    with (
        patch.object(oracle_mes, "resolve_so_genealogy", return_value=genealogy),
        patch.object(oracle_mes, "_rows") as rows,
    ):
        result = oracle_mes.so_unit_traceability("FA-1", "FA-PART")

    assert result["status"] == "AMBIGUOUS"
    assert len(result["candidate_pcba_orders"]) == 2
    rows.assert_not_called()


def test_so_unit_traceability_returns_unverified_without_direct_edge() -> None:
    with (
        patch.object(oracle_mes, "resolve_so_genealogy", return_value={"edges": []}),
        patch.object(oracle_mes, "_rows") as rows,
    ):
        result = oracle_mes.so_unit_traceability("FA-1", "FA-PART")

    assert result["status"] == "UNVERIFIED"
    assert result["scope_complete"] is False
    rows.assert_not_called()


def test_so_unit_traceability_retains_partial_source_error() -> None:
    uid_rows = [_uid("I-001", "C-001")]
    housing_rows = [
        {
            "ORDER_NO": "1030247",
            "PART_NO": "20003377",
            "FRIWO_BARCODE": "I-001",
            "CUSTOMER_BARCODE": "C-001",
        }
    ]
    finished_good_rows = []
    with patch.object(
        oracle_mes,
        "_rows",
        side_effect=[uid_rows, RuntimeError("panel source timeout"), housing_rows, finished_good_rows],
    ):
        result = oracle_mes.so_unit_traceability(
            "1030247", "20003377", pcba_order_no="1030248", pcba_part_no="20007381"
        )

    assert result["status"] == "ERROR"
    assert result["scope_complete"] is False
    assert result["source_status"]["TRACE.LINK_BARCODE_PANEL"]["status"] == "error"
    assert result["source_errors"] == [
        {"source": "TRACE.LINK_BARCODE_PANEL", "error": "RuntimeError"}
    ]


def test_so_unit_traceability_validates_limit() -> None:
    with pytest.raises(ValueError, match="limit must be between 1 and 250"):
        oracle_mes.so_unit_traceability(
            "1030247", "20003377", pcba_order_no="1030248", limit=0
        )


def test_internal_barcode_traceability_includes_exact_panel_links() -> None:
    uid_rows = [
        {
            "INTERNAL_UID": "I-001",
            "EXTERNAL_UID": "C-001",
            "ORDER_NO_PCBA": "1030248",
            "PART_NO_PCBA": "20007381",
            "ORDER_NO_FA": "1030247",
            "PART_NO_FA": "20003377",
        }
    ]
    panel_rows = [
        {
            "PANEL_ID": 1,
            "PANEL_BARCODE": "PANEL-A",
            "PANEL_BARCODE2": "PANEL-B",
            "PCB_BARCODE": "I-001",
            "ORDER_NO": "1030248",
            "PART_NO": "20007381",
        }
    ]
    housing_rows = [
        {
            "FRIWO_BARCODE": "I-001",
            "CUSTOMER_BARCODE": "C-001",
            "ORDER_NO": "1030247",
            "PART_NO": "20003377",
        }
    ]
    packing_rows = [
        {
            "INTERNAL_BARCODE": "I-001",
            "CUSTOMER_BARCODE": "C-001",
            "BARCODE_BOX": "BOX-001",
            "BARCODE_PALETTE": "PALLET-001",
        }
    ]
    complete_history = {"events": [], "complete": True}

    with (
        patch.object(
            oracle_mes,
            "_rows",
            side_effect=[uid_rows, panel_rows, housing_rows, packing_rows],
        ) as rows,
        patch.object(
            oracle_mes, "order_station_history", return_value=complete_history
        ),
    ):
        result = oracle_mes.internal_barcode_traceability("I-001")

    assert rows.call_count == 4
    assert "pcb_barcode = :internal_barcode" in rows.call_args_list[1].args[0]
    assert result["panel_links"] == panel_rows
    assert result["panel_truncated"] is False
    assert any(row["source"] == "TRACE.LINK_BARCODE_PANEL" for row in result["raw_rows"])
    assert result["page_exhausted"] is True


def test_so_unit_traceability_resolves_one_direct_pcba_edge() -> None:
    genealogy = {
        "edges": [
            {
                "source": "FA-1",
                "target": "PCBA-1",
                "source_part_no_fa": "FA-PART",
                "source_part_no_pcba": "PCBA-PART",
            }
        ]
    }
    uid_rows = [
        {
            "INTERNAL_UID": "I-001",
            "EXTERNAL_UID": "C-001",
            "ORDER_NO_PCBA": "PCBA-1",
            "PART_NO_PCBA": "PCBA-PART",
            "ORDER_NO_FA": "FA-1",
            "PART_NO_FA": "FA-PART",
        }
    ]
    with (
        patch.object(oracle_mes, "resolve_so_genealogy", return_value=genealogy) as resolver,
        patch.object(oracle_mes, "_rows", side_effect=[uid_rows, [], [], []]) as rows,
    ):
        result = oracle_mes.so_unit_traceability("FA-1", "FA-PART")

    resolver.assert_called_once_with("FA-1", "FA-PART")
    assert rows.call_args_list[0].args[1] == {
        "pcba_order_no": "PCBA-1",
        "fa_order_no": "FA-1",
        "fa_part_no": "FA-PART",
        "pcba_part_no": "PCBA-PART",
    }
    assert result["pcba_order_no"] == "PCBA-1"
    assert result["pcba_part_no"] == "PCBA-PART"
    assert result["link_resolution_source"] == "TRACE.MES_INTERNAL_UID"
    assert result["status"] == "PARTIAL"


def test_oracle_mes_bundle_advertises_unit_traceability_descriptor() -> None:
    from mes_mcp.tools.oracle_mes import build_oracle_mes_bundle

    bundle = build_oracle_mes_bundle()
    assert any(
        getattr(tool, "name", None) == "oracle_mes_so_unit_traceability"
        for tool in bundle.tools
    )


def test_so_report_embeds_unit_traceability_from_resolved_pcba_edge() -> None:
    genealogy = {
        "verified": True,
        "genealogy_source": "TRACE.MES_INTERNAL_UID",
        "edges": [
            {
                "source": "FA-1",
                "target": "PCBA-1",
                "source_part_no_fa": "FA-PART",
                "source_part_no_pcba": "PCBA-PART",
            }
        ],
    }
    unit_result = {
        "status": "PARTIAL",
        "identity_chain_status": "VERIFIED",
        "packaging_status": "PARTIAL",
        "source_status": {
            "TRACE.MES_INTERNAL_UID": {"status": "rows", "count": 2},
            "TRACE.LINK_BARCODE_PANEL": {"status": "rows", "count": 2},
        },
    }
    with (
        patch.object(
            oracle_mes,
            "_shop_order_identity",
            return_value=([{"ORDER_NO": "FA-1"}], "TRACE.SHOP_ORDER_HISTORY", None),
        ),
        patch.object(
            oracle_mes,
            "resolve_so_routing",
            return_value={
                "sap_operation_context": {
                    "operations": [{"OPERATION_NO": "10"}],
                    "source": "TRACE.SAP_OPERATION_LIST",
                },
                "mes_routing": {"stations": [{"station": "MI"}], "source": "TRACE.MES_ROUTING"},
            },
        ),
        patch.object(oracle_mes, "resolve_so_genealogy", return_value=genealogy),
        patch.object(oracle_mes, "so_unit_traceability", return_value=unit_result) as unit_tool,
        patch.object(
            oracle_mes,
            "so_production_evidence",
            return_value={
                "station_actual_evidence_found": True,
                "packing_evidence_found": True,
                "sources": [{"source": "TRACE.FINISHED_GOOD_PS"}],
            },
        ),
    ):
        report = oracle_mes.so_report("FA-1", "FA-PART", include_unit_traceability=True)

    unit_tool.assert_called_once_with(
        fa_order_no="FA-1",
        fa_part_no="FA-PART",
        pcba_order_no="PCBA-1",
        pcba_part_no="PCBA-PART",
        limit=250,
    )
    assert report["unit_traceability"] == unit_result
    assert report["evidence_contract"]["evidence_matrix"]["unit_identity_chain"] is True
    assert report["evidence_contract"]["evidence_matrix"]["unit_packaging"] is False
    assert report["evidence_contract"]["confidence"] == "medium"


def test_so_unit_traceability_keyset_continuation_is_stable_and_scope_gated() -> None:
    first_uid_page = [_uid("I-001", "C-001"), _uid("I-002", "C-002"), _uid("I-003", "C-003")]
    second_uid_page = [_uid("I-003", "C-003")]

    with patch.object(
        oracle_mes, "_rows",
        side_effect=[
            first_uid_page, [], [], [],
            second_uid_page, [], [], [],
        ],
    ) as rows:
        first = oracle_mes.so_unit_traceability(
            "1030247", "20003377",
            pcba_order_no="1030248", pcba_part_no="20007381",
            limit=2,
        )
        second = oracle_mes.so_unit_traceability(
            "1030247", "20003377",
            pcba_order_no="1030248", pcba_part_no="20007381",
            limit=2,
            after_internal_uid=first["next_after_internal_uid"],
        )

    first_uid_sql, first_uid_binds = rows.call_args_list[0].args[:2]
    second_uid_sql, second_uid_binds = rows.call_args_list[4].args[:2]
    assert "ORDER BY internal_uid FETCH NEXT 3 ROWS ONLY" in first_uid_sql
    assert "internal_uid > :after_internal_uid" not in first_uid_sql
    assert "internal_uid > :after_internal_uid" in second_uid_sql
    assert second_uid_binds["after_internal_uid"] == "I-002"

    assert first["unit_count"] == 2
    assert first["page_exhausted"] is False
    assert first["scope_complete"] is False
    assert first["continuation"]["has_more"] is True
    assert first["continuation"]["safe_to_continue"] is True
    assert first["next_after_internal_uid"] == "I-002"

    assert second["unit_count"] == 1
    assert second["page_exhausted"] is True
    # A terminal continuation page cannot certify that previous pages were
    # fetched and reconciled by the caller.
    assert second["scope_complete"] is False
    assert second["continuation"]["has_more"] is False
    assert second["continuation"]["safe_to_continue"] is False
    assert second["next_after_internal_uid"] is None


def test_so_unit_traceability_blocks_cursor_when_linked_source_hits_safety_cap() -> None:
    uid_rows = [_uid("I-001", "C-001")]
    saturated_panel_rows = [
        {
            "PANEL_ID": index,
            "PANEL_BARCODE": f"PANEL-{index}",
            "PANEL_BARCODE2": f"PANEL2-{index}",
            "PCB_BARCODE": "I-001",
        }
        for index in range(1000)
    ]
    with patch.object(
        oracle_mes, "_rows",
        side_effect=[uid_rows, saturated_panel_rows, [], []],
    ):
        result = oracle_mes.so_unit_traceability(
            "1030247", "20003377",
            pcba_order_no="1030248", pcba_part_no="20007381",
            limit=1,
        )

    assert result["source_status"]["TRACE.LINK_BARCODE_PANEL"]["truncated"] is True
    assert result["page_exhausted"] is False
    assert result["scope_complete"] is False
    assert result["continuation"]["safe_to_continue"] is False
    assert result["continuation"]["next_after_internal_uid"] is None
    assert "source-level pagination" in result["continuation"]["blocked_reason"]


def test_so_unit_traceability_validates_keyset_cursor() -> None:
    with pytest.raises(ValueError, match="after_internal_uid"):
        oracle_mes.so_unit_traceability(
            "1030247", "20003377",
            pcba_order_no="1030248",
            after_internal_uid="",
        )
