from __future__ import annotations

import json

import pytest

from mes_mcp.ict.parser import (
    ICTPayloadError,
    analyze_ict_failure,
    build_ict_program_catalog,
    build_ict_unit_attempt_report,
    parse_ict_result_data,
)


def _payload(*, status: int = 0, body: str = "804 R60 5.87 O") -> dict:
    return {
        "ictName": "", "userID": "", "boardName": "15.0310-01-01",
        "ver": "4.0.0", "date": "11/20 10:42:34", "sn": "8",
        "panel": 1, "barcode": "01858230-0000567-1031151-101",
        "revision": None,
        "openFail": (
            [{"openFailHeader": "Step Part No. MeaVal", "openFailBody": body}]
            if status == 0 else []
        ),
        "ictResultDetail": [
            {"step": "804", "partsN": "R60", "limitLow": "4.0 O", "measV": "5.87 O", "limitHigh": "6.0 O"},
            {"step": "805", "partsN": "C1/C", "limitLow": "0.7nF", "measV": "964p F", "limitHigh": "1.3nF"},
        ],
    }


def test_parser_preserves_raw_fields_empty_null_unknown_and_order() -> None:
    payload = _payload()
    payload["extraField"] = {"keep": True}
    payload["ictResultDetail"][0]["measV"] = "*****(Skip)"
    raw_json = json.dumps(payload)
    parsed = parse_ict_result_data(
        raw_json,
        row_metadata={"order_no": "1031151", "part_no": "01858230", "barcode": payload["barcode"]},
    )
    assert parsed["identity"]["ict_name"] == ""
    assert parsed["program"]["revision"] is None
    assert parsed["test_steps"][0]["step_index"] == 0
    assert parsed["test_steps"][0]["measV"] == "*****(Skip)"
    assert parsed["top_level_unknown_fields"] == {"extraField": {"keep": True}}
    assert parsed["raw_json"] == raw_json


@pytest.mark.parametrize("payload", ["[]", "null", "{bad json", {"ictResultDetail": {}}])
def test_parser_rejects_invalid_root_or_arrays(payload: object) -> None:
    with pytest.raises(ICTPayloadError):
        parse_ict_result_data(payload)  # type: ignore[arg-type]


def test_parser_preserves_unknown_step_and_failure_fields() -> None:
    payload = _payload()
    payload["ictResultDetail"][0]["newField"] = "raw"
    payload["openFail"][0]["extra"] = "raw"
    parsed = parse_ict_result_data(payload)
    assert parsed["test_steps"][0]["unknown_fields"] == {"newField": "raw"}
    assert parsed["open_failures"][0]["unknown_fields"] == {"extra": "raw"}


def test_program_catalog_is_scoped_by_board_and_version_and_detects_variants() -> None:
    first = parse_ict_result_data(_payload())
    second_payload = _payload()
    second_payload["ictResultDetail"][0]["limitHigh"] = "6.1 O"
    second = parse_ict_result_data(second_payload)
    other_payload = _payload()
    other_payload["ver"] = "5.0.0"
    other = parse_ict_result_data(other_payload)
    catalog = build_ict_program_catalog([first, second, other])
    assert catalog["15.0310-01-01::4.0.0"]["sample_run_count"] == 2
    assert catalog["15.0310-01-01::4.0.0"]["catalog_status"] == "VARIANTS_OR_LENGTH_DIFFERENCES_OBSERVED"
    assert catalog["15.0310-01-01::5.0.0"]["catalog_status"] == "CONSISTENT_IN_SAMPLE"


def test_failure_analyzer_requires_explicit_status_map_and_marks_step_link_candidate() -> None:
    parsed = parse_ict_result_data(
        _payload(),
        row_metadata={
            "order_no": "1031151", "part_no": "01858230",
            "barcode": "01858230-0000567-1031151-101", "status": 0, "idx": 10,
        },
    )
    unmapped = analyze_ict_failure(parsed)
    assert unmapped["interpreted_status"] == "UNMAPPED"
    assert unmapped["status_open_fail_consistency"] == "NOT_EVALUATED"
    mapped = analyze_ict_failure(parsed, status_map={"0": "FAIL", "1": "PASS"})
    assert mapped["interpreted_status"] == "FAIL"
    assert mapped["status_open_fail_consistency"] == "CONSISTENT"
    assert mapped["open_failures"][0]["step_link"]["status"] == "UNVERIFIED_CANDIDATE"
    assert mapped["open_failures"][0]["step_link"]["match_type"] == "EXACT_STEP_AND_PART_RAW_MATCH"
    assert mapped["open_failures"][0]["step_link"]["matching_step_part_indexes"] == [0]


def test_failure_analyzer_reports_open_fail_status_contradiction() -> None:
    payload = _payload(status=1)
    payload["openFail"] = [{"openFailHeader": "Step Part No. MeaVal", "openFailBody": "804 R60 5.87 O"}]
    parsed = parse_ict_result_data(payload, row_metadata={"status": 1})
    result = analyze_ict_failure(parsed, status_map={"0": "FAIL", "1": "PASS"})
    assert result["status_open_fail_consistency"] == "CONTRADICTION_OPEN_FAIL_PRESENT"


def test_unit_attempt_report_uses_latest_date_then_idx_not_ever_pass() -> None:
    barcode = "01858230-0000914-1031151-101"
    report = build_ict_unit_attempt_report([
        {"order_no": "1031151", "part_no": "01858230", "barcode": barcode, "input_date": "2026-11-25T11:43:41", "idx": 11, "status": 1, "first_time": 0},
        {"order_no": "1031151", "part_no": "01858230", "barcode": barcode, "input_date": "2026-11-25T11:43:43", "idx": 12, "status": 0, "first_time": 0},
        {"order_no": "1031151", "part_no": "01858230", "barcode": barcode, "input_date": "2026-11-25T11:43:42", "idx": 10, "status": 1, "first_time": 0},
    ])
    unit = report["units"][0]
    assert report["status"] == "VERIFIED"
    assert unit["attempt_count"] == 3
    assert unit["latest_status"] == 0
    assert unit["latest_attempt"]["idx"] == 12


def test_unit_attempt_report_marks_incomplete_ordering_partial() -> None:
    report = build_ict_unit_attempt_report([
        {"order_no": "SO1", "part_no": "P1", "barcode": "B1", "input_date": None, "idx": 1, "status": 1},
    ])
    assert report["status"] == "PARTIAL"
    assert report["units"][0]["latest_attempt"] is None


def test_parser_preserves_null_open_fail_separately_from_empty_array() -> None:
    null_payload = _payload(status=1)
    null_payload["openFail"] = None
    null_parsed = parse_ict_result_data(null_payload, row_metadata={"status": 1})
    assert null_parsed["open_failures"] is None
    assert null_parsed["counts"]["open_fail_count"] is None
    null_analysis = analyze_ict_failure(null_parsed, status_map={"1": "PASS"})
    assert null_analysis["open_fail_count"] is None
    assert null_analysis["status_open_fail_consistency"] == "NOT_EVALUATED"

    empty_payload = _payload(status=1)
    empty_payload["openFail"] = []
    empty_parsed = parse_ict_result_data(empty_payload, row_metadata={"status": 1})
    assert empty_parsed["open_failures"] == []
    assert empty_parsed["counts"]["open_fail_count"] == 0
    empty_analysis = analyze_ict_failure(empty_parsed, status_map={"1": "PASS"})
    assert empty_analysis["status_open_fail_consistency"] == "CONSISTENT"


def test_parser_wraps_invalid_utf8_bytes_as_payload_error() -> None:
    with pytest.raises(ICTPayloadError, match="UTF-8"):
        parse_ict_result_data(b"\\xff")


def test_program_catalog_separates_raw_label_variants_from_structural_variants() -> None:
    first = parse_ict_result_data(_payload())
    second_payload = _payload()
    second_payload["ictResultDetail"][0]["step"] = "804(Not exsit in detail file output)"
    second = parse_ict_result_data(second_payload)
    catalog = build_ict_program_catalog([first, second])
    program = catalog["15.0310-01-01::4.0.0"]
    assert program["catalog_status"] == "CONSISTENT_STRUCTURE_WITH_RAW_LABEL_VARIANTS"
    first_step = program["step_dictionary"][0]
    assert first_step["variant_count"] == 1
    assert first_step["label_variant_count"] == 2
    assert {item["label_raw"] for item in first_step["raw_step_labels"]} == {
        "804", "804(Not exsit in detail file output)"
    }
