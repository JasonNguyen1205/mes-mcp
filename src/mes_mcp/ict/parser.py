"""Conservative parser and attempt analyzer for TRACE.DATA_ICT RESULT_DATA.

Raw source values are preserved. No unit conversion, marker interpretation, or
global STATUS semantics are inferred by this module.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime
from typing import Any, Iterable

_DETAIL_FIELDS = ("step", "partsN", "limitLow", "measV", "limitHigh")
_OPEN_FAIL_FIELDS = ("openFailHeader", "openFailBody")
_EXPECTED_TOP_LEVEL = (
    "ictName", "userID", "boardName", "ver", "date", "sn", "panel",
    "barcode", "revision", "openFail", "ictResultDetail",
)


class ICTPayloadError(ValueError):
    """Raised when RESULT_DATA is not a structurally valid ICT JSON object."""


def _load_payload(payload: str | bytes | dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    if isinstance(payload, bytes):
        try:
            raw_text = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ICTPayloadError("RESULT_DATA is not valid UTF-8 JSON") from exc
    elif isinstance(payload, str):
        raw_text = payload
    elif isinstance(payload, dict):
        return payload, None
    else:
        raise ICTPayloadError("payload must be JSON text, UTF-8 bytes, or an object")
    try:
        value = json.loads(raw_text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ICTPayloadError("RESULT_DATA is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise ICTPayloadError("RESULT_DATA root must be a JSON object")
    return value, raw_text


def parse_ict_result_data(
    payload: str | bytes | dict[str, Any],
    *,
    row_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Parse one ICT test-run while retaining raw values and array positions."""
    source, raw_json = _load_payload(payload)
    metadata = dict(row_metadata or {})
    details, failures = source.get("ictResultDetail"), source.get("openFail")
    if not isinstance(details, list):
        raise ICTPayloadError("ictResultDetail must be an array")
    if failures is not None and not isinstance(failures, list):
        raise ICTPayloadError("openFail must be an array or null")

    parsed_details = []
    for index, item in enumerate(details):
        if not isinstance(item, dict):
            raise ICTPayloadError(f"ictResultDetail[{index}] must be an object")
        parsed_details.append({
            "step_index": index,
            **{field: item.get(field) for field in _DETAIL_FIELDS},
            "unknown_fields": {key: value for key, value in item.items() if key not in _DETAIL_FIELDS},
            "raw": dict(item),
            "value_types_valid": all(
                item.get(field) is None or isinstance(item.get(field), str)
                for field in _DETAIL_FIELDS
            ),
        })

    parsed_failures = None if failures is None else []
    for index, item in enumerate(failures or []):
        if not isinstance(item, dict):
            raise ICTPayloadError(f"openFail[{index}] must be an object")
        body = item.get("openFailBody")
        header = item.get("openFailHeader")
        has_step_part_header = (
            isinstance(header, str) and "Step" in header and "Part No." in header
        )
        match = (
            re.match(r"^\s*(\S+)\s+(\S+)", body)
            if isinstance(body, str) and has_step_part_header else None
        )
        parsed_failures.append({
            "open_fail_index": index,
            "header_raw": header,
            "body_raw": body,
            "leading_token_candidate": match.group(1) if match else None,
            "leading_part_candidate": match.group(2) if match else None,
            "unknown_fields": {key: value for key, value in item.items() if key not in _OPEN_FAIL_FIELDS},
            "raw": dict(item),
        })

    board_name, program_version = source.get("boardName"), source.get("ver")
    program_key = (
        f"{board_name}::{program_version}"
        if isinstance(board_name, str) and isinstance(program_version, str)
        else None
    )
    row_barcode, payload_barcode = metadata.get("barcode"), source.get("barcode")
    barcode_match = (
        row_barcode == payload_barcode
        if row_barcode is not None and payload_barcode is not None else None
    )
    return {
        "parser_version": "ict-result-data-v1",
        "program": {
            "board_name": board_name, "program_version": program_version,
            "key": program_key, "revision": source.get("revision"),
        },
        "identity": {
            "payload_barcode": payload_barcode, "row_barcode": row_barcode,
            "barcode_match": barcode_match, "ict_name": source.get("ictName"),
            "user_id": source.get("userID"), "date_raw": source.get("date"),
            "serial_number_raw": source.get("sn"), "panel_raw": source.get("panel"),
        },
        "row_metadata": metadata,
        "top_level_unknown_fields": {
            key: value for key, value in source.items() if key not in _EXPECTED_TOP_LEVEL
        },
        "test_steps": parsed_details,
        "open_failures": parsed_failures,
        "counts": {
            "test_step_count": len(parsed_details),
            "open_fail_count": len(parsed_failures) if parsed_failures is not None else None,
        },
        "raw_payload": source,
        "raw_json": raw_json,
    }


def build_ict_program_catalog(parsed_runs: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Build observed step signatures scoped to boardName + program version."""
    programs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for run in parsed_runs:
        key = run.get("program", {}).get("key")
        if key:
            programs[key].append(run)

    catalog = {}
    for key, runs in sorted(programs.items()):
        per_index: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        labels_by_index: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        step_counts = set()
        for run in runs:
            steps = run.get("test_steps", [])
            step_counts.add(len(steps))
            for step in steps:
                index = int(step["step_index"])
                signature = json.dumps(
                    [step.get(field) for field in ("partsN", "limitLow", "limitHigh")],
                    ensure_ascii=False, separators=(",", ":"),
                )
                per_index[index][signature] += 1
                label_signature = json.dumps(step.get("step"), ensure_ascii=False)
                labels_by_index[index][label_signature] += 1

        dictionary = []
        for index, signatures in sorted(per_index.items()):
            variants = []
            for signature, count in sorted(signatures.items()):
                values = json.loads(signature)
                variants.append({
                    "partsN": values[0], "limit_low": values[1],
                    "limit_high": values[2], "observations": count,
                })
            raw_labels = [
                {"label_raw": json.loads(label), "observations": count}
                for label, count in sorted(labels_by_index[index].items())
            ]
            structural_variants = len(variants)
            label_variant_count = len(raw_labels)
            if structural_variants > 1:
                stability = "STRUCTURAL_VARIANTS_OBSERVED"
            elif label_variant_count > 1:
                stability = "CONSISTENT_STRUCTURE_WITH_RAW_LABEL_VARIANTS"
            else:
                stability = "CONSISTENT_IN_SAMPLE"
            dictionary.append({
                "step_index": index,
                "variant_count": structural_variants,
                "variants": variants,
                "raw_step_labels": raw_labels,
                "label_variant_count": label_variant_count,
                "stability": stability,
            })

        fingerprint_source = json.dumps(
            [
                (item["step_index"], item["variants"], item["raw_step_labels"])
                for item in dictionary
            ],
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        structure_consistent = len(step_counts) == 1 and all(
            item["variant_count"] == 1 for item in dictionary
        )
        has_label_variants = any(item["label_variant_count"] > 1 for item in dictionary)
        catalog[key] = {
            "program_key": key,
            "board_name": runs[0]["program"].get("board_name"),
            "program_version": runs[0]["program"].get("program_version"),
            "sample_run_count": len(runs),
            "step_count_values": sorted(step_counts),
            "step_dictionary": dictionary,
            "dictionary_fingerprint": hashlib.sha256(fingerprint_source.encode("utf-8")).hexdigest(),
            "catalog_status": (
                "VARIANTS_OR_LENGTH_DIFFERENCES_OBSERVED" if not structure_consistent else
                "CONSISTENT_STRUCTURE_WITH_RAW_LABEL_VARIANTS" if has_label_variants else
                "CONSISTENT_IN_SAMPLE"
            ),
            "authority": "OBSERVED_SAMPLE_ONLY_NOT_AN_APPROVED_PROGRAM_MASTER",
        }
    return catalog


def analyze_ict_failure(
    parsed_run: dict[str, Any], *, status_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Analyze one run without applying unapproved status/unit/marker rules."""
    status_map = status_map or {}
    metadata = parsed_run.get("row_metadata", {})
    raw_status = metadata.get("status")
    interpreted = status_map.get(str(raw_status)) if raw_status is not None else None
    step_labels: dict[str, list[int]] = defaultdict(list)
    step_parts: dict[tuple[str, str], list[int]] = defaultdict(list)
    for step in parsed_run.get("test_steps", []):
        if isinstance(step.get("step"), str):
            step_labels[step["step"]].append(int(step["step_index"]))
            if isinstance(step.get("partsN"), str):
                step_parts[(step["step"], step["partsN"])].append(int(step["step_index"]))

    raw_failures = parsed_run.get("open_failures")
    failures_known = raw_failures is not None
    failures = []
    for failure in raw_failures or []:
        candidate = failure.get("leading_token_candidate")
        part_candidate = failure.get("leading_part_candidate")
        matches = step_labels.get(candidate, []) if candidate is not None else []
        pair_matches = (
            step_parts.get((candidate, part_candidate), [])
            if candidate is not None and part_candidate is not None else []
        )
        failures.append({
            **failure,
            "step_link": {
                "candidate": candidate,
                "part_candidate": part_candidate,
                "matching_step_indexes": matches,
                "matching_step_part_indexes": pair_matches,
                "match_type": (
                    "EXACT_STEP_AND_PART_RAW_MATCH"
                    if pair_matches else "STEP_ONLY_RAW_MATCH" if matches else "UNRESOLVED"
                ),
                "status": "UNVERIFIED_CANDIDATE" if matches else "UNRESOLVED",
            },
        })

    consistency = "NOT_EVALUATED"
    if failures_known and interpreted == "FAIL":
        consistency = "CONSISTENT" if failures else "CONTRADICTION_NO_OPEN_FAIL"
    elif failures_known and interpreted == "PASS":
        consistency = "CONSISTENT" if not failures else "CONTRADICTION_OPEN_FAIL_PRESENT"
    return {
        "order_no": metadata.get("order_no"), "part_no": metadata.get("part_no"),
        "barcode": metadata.get("barcode") or parsed_run.get("identity", {}).get("payload_barcode"),
        "idx": metadata.get("idx"), "input_date": metadata.get("input_date"),
        "program": parsed_run.get("program"), "raw_status": raw_status,
        "interpreted_status": interpreted or "UNMAPPED",
        "open_fail_count": len(failures) if failures_known else None,
        "open_failures": failures if failures_known else None,
        "status_open_fail_consistency": consistency,
        "measurement_interpretation": "RAW_ONLY — no unit conversion or marker semantics applied",
    }


def _timestamp_key(value: Any) -> tuple[int, str]:
    if value is None:
        return (0, "")
    text = value.isoformat() if isinstance(value, datetime) else str(value).strip()
    if not text:
        return (0, "")
    try:
        return (1, datetime.fromisoformat(text.replace("Z", "+00:00")).isoformat())
    except ValueError:
        return (1, text)


def _idx_key(value: Any) -> tuple[int, int | str]:
    if value is None:
        return (0, 0)
    try:
        return (1, int(value))
    except (TypeError, ValueError):
        return (1, str(value))


def build_ict_unit_attempt_report(events: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Build barcode-scoped attempt sequences and latest event by INPUT_DATE, IDX."""
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    rejected = 0
    for event in events:
        order_no = event.get("order_no") or event.get("ORDER_NO")
        part_no = event.get("part_no") or event.get("PART_NO")
        barcode = event.get("barcode") or event.get("BARCODE")
        if not all(isinstance(value, str) and value for value in (order_no, part_no, barcode)):
            rejected += 1
            continue
        grouped[(order_no, part_no, barcode)].append({
            "order_no": order_no, "part_no": part_no, "barcode": barcode,
            "input_date": event.get("input_date", event.get("INPUT_DATE")),
            "idx": event.get("idx", event.get("IDX")),
            "status": event.get("status", event.get("STATUS")),
            "first_time": event.get("first_time", event.get("FIRST_TIME")),
            "machine_id": event.get("machine_id", event.get("MACHINE_ID")),
            "board_name": event.get("board_name", event.get("BOARD_NAME")),
            "program_version": event.get("program_version", event.get("PROGRAM_VERSION")),
        })

    units = []
    for (order_no, part_no, barcode), attempts in sorted(grouped.items()):
        ordered = sorted(
            attempts, key=lambda item: (_timestamp_key(item["input_date"]), _idx_key(item["idx"]))
        )
        complete = all(item["input_date"] is not None and item["idx"] is not None for item in ordered)
        units.append({
            "order_no": order_no, "part_no": part_no, "barcode": barcode,
            "attempt_count": len(ordered), "ordering_complete": complete,
            "attempts": ordered,
            "latest_attempt": ordered[-1] if complete else None,
            "latest_status": ordered[-1]["status"] if complete else None,
            "latest_selection_basis": "INPUT_DATE ASC, IDX ASC; latest is final ordered row",
        })
    complete = not rejected and all(unit["ordering_complete"] for unit in units)
    return {
        "status": "VERIFIED" if complete else "PARTIAL",
        "unit_count": len(units),
        "event_count": sum(len(unit["attempts"]) for unit in units),
        "rejected_event_count": rejected, "units": units,
        "ordering_rule": "INPUT_DATE then IDX; no ever-pass substitution",
    }
