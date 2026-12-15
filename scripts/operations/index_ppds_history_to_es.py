#!/usr/bin/env python3
"""Safely index one verified PPDS history snapshot into its dedicated MES ES index."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[2]
CAPTURE = (
    ROOT
    / "outputs/mes-mom-reports/2026-12-15/ppds/next_7_days_gstrp_20261216_to_20261222/ppds_history_capture_20261214T190813Z"
)
INDEX = "mining_ztb_ppds_history"
ES_URL = "http://127.0.0.1:9200"
EXPECTED_ROWS = 185_900
EXPECTED_JSONL_SHA256 = "c890938e8e713875d86caa40e94c0cd37d97cea269cd51cbba2951fdfddedf03"
GRAIN = ("MANDT", "ORDNO", "CREATE_DATE", "CREATE_TIME", "ITEM")
BATCH_SIZE = 500
MIN_WATERMARK_HEADROOM = 2 * 1024**3
STATE_DIR = Path.home() / ".local/state/mes-mcp/ppds-es-index"

KEYWORD_FIELDS = {
    "CATEGORY",
    "CATEGORY_TYPE",
    "CREATE_DATE",
    "CREATE_TIME",
    "DELKZ",
    "FINAL_CONFIRMED",
    "FREI_DAT",
    "MAKTX",
    "MANDT",
    "MATNR",
    "ORDID",
    "ORDNO",
    "PART_CONFIRMED",
    "PEG_ORDNO",
    "PEG_TEXT10",
    "RELEASED",
    "SPERRGRUND",
    "STARTED",
    "WERKS",
}
DOUBLE_FIELDS = {
    "CONF_QUANTITY",
    "DEVQUANTITY",
    "FREI_MNG",
    "NO_PEG_QTY",
    "ORIGINAL_QUANTITY",
    "PEG_QUANTITY",
    "QUANTITY",
    "REAL_QUANTITY",
    "REMAIN_QUANTITY",
}
LONG_FIELDS = {"FIRST_REQ_DATE", "IO_END_TIME", "IO_TIME", "IS_ISSUED", "ITEM", "STATUS"}
OPAQUE_OBJECT_FIELDS = {"ORDTYPE", "TYPE"}
METADATA_FIELDS = {
    "_snapshot_id": {"type": "keyword"},
    "_source_object": {"type": "keyword"},
    "_source_client": {"type": "keyword"},
    "_source_manifest_sha256": {"type": "keyword"},
    "_source_row_sha256": {"type": "keyword"},
    "_indexed_at_utc": {"type": "date"},
}


class IndexingError(RuntimeError):
    pass


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def row_hash(row: dict[str, Any]) -> str:
    return sha256_bytes(canonical_json(row).encode("utf-8"))


def document_id(snapshot_id: str, row: dict[str, Any]) -> str:
    if any(row.get(field) is None or row.get(field) == "" for field in GRAIN):
        raise IndexingError(f"missing PPDS grain field: {GRAIN}")
    payload = {
        "source_object": "ZTB_PPDS_HISTORY",
        "snapshot_id": snapshot_id,
        "grain": [row[field] for field in GRAIN],
    }
    return sha256_bytes(canonical_json(payload).encode("utf-8"))


def build_mapping() -> dict[str, Any]:
    properties: dict[str, Any] = {}
    for field in sorted(KEYWORD_FIELDS):
        properties[field] = (
            {"type": "text", "fields": {"keyword": {"type": "keyword", "ignore_above": 2048}}}
            if field == "MAKTX"
            else {"type": "keyword", "ignore_above": 2048}
        )
    properties.update({field: {"type": "double"} for field in DOUBLE_FIELDS})
    properties.update({field: {"type": "long"} for field in LONG_FIELDS})
    properties.update(
        {field: {"type": "object", "enabled": False} for field in OPAQUE_OBJECT_FIELDS}
    )
    properties.update(METADATA_FIELDS)
    return {
        "dynamic": "strict",
        "_meta": {
            "managed_by": "mes-mcp-ppds-one-shot-indexer",
            "source_object": "SAPSR3.ZTB_PPDS_HISTORY@S4",
            "grain": list(GRAIN),
        },
        "properties": properties,
    }


def request(
    es_url: str,
    method: str,
    path: str,
    payload: Any | None = None,
    *,
    content_type: str = "application/json",
) -> Any:
    body = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = content_type
    req = urllib.request.Request(
        es_url.rstrip("/") + path, data=body, headers=headers, method=method
    )
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                raw = response.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:2000]
            if exc.code in {429, 502, 503, 504} and attempt < 2:
                last_error = IndexingError(f"HTTP {exc.code}: {detail}")
                time.sleep(2**attempt)
                continue
            raise IndexingError(f"{method} {path}: HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2**attempt)
                continue
    raise IndexingError(f"{method} {path} failed after retries: {last_error}")


def manifest_and_source() -> tuple[dict[str, Any], Path, str, list[str]]:
    manifest_path = CAPTURE / "final_manifest.json"
    source_path = CAPTURE / "ppds_history_rows.jsonl"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("status") != "COMPLETE" or manifest.get("production_writes") is not False:
        raise IndexingError("capture manifest is not COMPLETE/read-only")
    if manifest.get("source") != "SAPSR3.ZTB_PPDS_HISTORY@S4" or manifest.get("mandt") != "500":
        raise IndexingError("capture source/client does not match approved PPDS scope")
    if manifest.get("ppds_rows") != EXPECTED_ROWS or manifest.get("completed_orders") != 177:
        raise IndexingError("capture row/order totals differ from verified cohort")
    if not source_path.is_file():
        raise IndexingError("PPDS JSONL capture is missing")
    source_hash = sha256_bytes(source_path.read_bytes())
    if source_hash != EXPECTED_JSONL_SHA256:
        raise IndexingError("PPDS JSONL SHA-256 differs from verified capture")
    if manifest.get("files", {}).get(source_path.name, {}).get("sha256") != source_hash:
        raise IndexingError("manifest JSONL hash does not match source file")
    preflight = json.loads((CAPTURE / "preflight_used.json").read_text(encoding="utf-8"))
    columns = [str(x).upper() for x in preflight.get("selected_columns", [])]
    mapped = KEYWORD_FIELDS | DOUBLE_FIELDS | LONG_FIELDS | OPAQUE_OBJECT_FIELDS
    if len(columns) != 36 or len(set(columns)) != len(columns) or set(columns) != mapped:
        raise IndexingError(
            "explicit mapping does not cover exactly the 36 verified source columns"
        )
    return manifest, source_path, source_hash, columns


def validated_rows(
    source_path: Path, columns: list[str], snapshot_id: str
) -> Iterator[tuple[dict[str, Any], str, str]]:
    seen: set[str] = set()
    count = 0
    with source_path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise IndexingError(f"invalid JSONL at line {line_number}") from exc
            if not isinstance(row, dict) or set(row) != set(columns):
                raise IndexingError(f"source projection mismatch at line {line_number}")
            if row.get("MANDT") != "500":
                raise IndexingError(f"unexpected SAP client at line {line_number}")
            for field in KEYWORD_FIELDS:
                if row[field] is not None and not isinstance(row[field], str):
                    raise IndexingError(f"non-string keyword field {field} at line {line_number}")
            for field in DOUBLE_FIELDS:
                value = row[field]
                if value is not None and (
                    isinstance(value, bool) or not isinstance(value, (int, float))
                ):
                    raise IndexingError(f"non-numeric quantity field {field} at line {line_number}")
            for field in LONG_FIELDS:
                value = row[field]
                if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                    raise IndexingError(f"non-integer numeric field {field} at line {line_number}")
            for field in OPAQUE_OBJECT_FIELDS:
                if row[field] is not None and not isinstance(row[field], dict):
                    raise IndexingError(f"non-object opaque field {field} at line {line_number}")
            doc_id = document_id(snapshot_id, row)
            if doc_id in seen:
                raise IndexingError(f"duplicate PPDS contract grain at line {line_number}")
            seen.add(doc_id)
            count += 1
            yield row, doc_id, row_hash(row)
    if count != EXPECTED_ROWS:
        raise IndexingError(f"source row count mismatch: {count} != {EXPECTED_ROWS}")


def atomic_state(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    fd, temp_name = tempfile.mkstemp(prefix=".ppds-es-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_name, 0o600)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def capacity_gate(es_url: str) -> dict[str, Any]:
    health = request(es_url, "GET", "/_cluster/health")
    if health.get("status") != "green" or health.get("number_of_data_nodes") != 1:
        raise IndexingError(f"ES cluster is not the verified single-node GREEN target: {health}")
    nodes = request(es_url, "GET", "/_nodes/stats/fs")
    node = next(iter(nodes.get("nodes", {}).values()), None)
    data = node.get("fs", {}).get("data", []) if node else []
    if not data:
        raise IndexingError("ES data filesystem stats unavailable")
    headroom = min(
        int(item["available_in_bytes"]) - int(item["high_watermark_free_space_in_bytes"])
        for item in data
    )
    available = min(int(item["available_in_bytes"]) for item in data)
    high = min(int(item["high_watermark_free_space_in_bytes"]) for item in data)
    if headroom < MIN_WATERMARK_HEADROOM:
        raise IndexingError(f"ES disk headroom {headroom} bytes is below the 2 GiB safety margin")
    return {
        "cluster_status": health["status"],
        "data_nodes": health["number_of_data_nodes"],
        "available_bytes": available,
        "high_watermark_free_bytes": high,
        "high_watermark_headroom_bytes": headroom,
    }


def ensure_dedicated_index(es_url: str, manifest_hash: str, snapshot_id: str) -> None:
    mapping = build_mapping()
    mapping["_meta"].update(
        {"source_snapshot_id": snapshot_id, "source_manifest_sha256": manifest_hash}
    )
    try:
        current = request(es_url, "GET", f"/{INDEX}/_mapping")
    except IndexingError as exc:
        if "HTTP 404" not in str(exc):
            raise
        request(
            es_url,
            "PUT",
            f"/{INDEX}",
            {
                "settings": {
                    "number_of_shards": 1,
                    "number_of_replicas": 0,
                    "refresh_interval": "30s",
                },
                "mappings": mapping,
            },
        )
        return
    actual = current.get(INDEX, {}).get("mappings", {})
    meta = actual.get("_meta", {})
    if (
        meta.get("source_manifest_sha256") != manifest_hash
        or meta.get("source_snapshot_id") != snapshot_id
    ):
        raise IndexingError("target index exists but belongs to another snapshot; refusing reuse")
    if actual.get("dynamic") != "strict" or actual.get("properties") != mapping["properties"]:
        raise IndexingError("existing PPDS index mapping differs; refusing mutation")


def bulk_create(
    es_url: str, rows: list[tuple[dict[str, Any], str, str]], snapshot_id: str, manifest_hash: str
) -> tuple[int, int]:
    operations: list[str] = []
    expected_hashes: dict[str, str] = {}
    for row, doc_id, digest in rows:
        document = dict(row)
        document.update(
            {
                "_snapshot_id": snapshot_id,
                "_source_object": "ZTB_PPDS_HISTORY",
                "_source_client": "500",
                "_source_manifest_sha256": manifest_hash,
                "_source_row_sha256": digest,
                "_indexed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
        )
        operations.append(canonical_json({"create": {"_index": INDEX, "_id": doc_id}}))
        operations.append(canonical_json(document))
        expected_hashes[doc_id] = digest
    body = ("\n".join(operations) + "\n").encode("utf-8")
    result = request(
        es_url, "POST", "/_bulk?refresh=false", body, content_type="application/x-ndjson"
    )
    items = result.get("items", [])
    if len(items) != len(rows):
        raise IndexingError(f"bulk response item count mismatch: {len(items)} != {len(rows)}")
    conflicts: list[str] = []
    created = 0
    failures = []
    for (_row, doc_id, _digest), item in zip(rows, items):
        outcome = item.get("create", {})
        status = int(outcome.get("status", 0))
        if status == 201:
            created += 1
        elif status == 409:
            conflicts.append(doc_id)
        else:
            failures.append({"id": doc_id, "status": status, "error": outcome.get("error")})
    if failures:
        raise IndexingError(f"bulk indexing failed: {failures[:3]}")
    verified_conflicts = 0
    for offset in range(0, len(conflicts), 500):
        group = conflicts[offset : offset + 500]
        found = request(es_url, "POST", f"/{INDEX}/_mget", {"ids": group}).get("docs", [])
        by_id = {item.get("_id"): item for item in found}
        for doc_id in group:
            doc = by_id.get(doc_id, {})
            source = doc.get("_source", {})
            if (
                not doc.get("found")
                or source.get("_source_manifest_sha256") != manifest_hash
                or source.get("_source_row_sha256") != expected_hashes[doc_id]
            ):
                raise IndexingError(f"conflicting document differs from this source row: {doc_id}")
            verified_conflicts += 1
    return created, verified_conflicts


def run(es_url: str, execute: bool) -> dict[str, Any]:
    manifest, source_path, source_hash, columns = manifest_and_source()
    snapshot_id = str(manifest["snapshot_id"])
    manifest_hash = sha256_bytes((CAPTURE / "final_manifest.json").read_bytes())
    gate = capacity_gate(es_url)
    total = sum(1 for _ in validated_rows(source_path, columns, snapshot_id))
    if total != EXPECTED_ROWS:
        raise IndexingError(f"source validation count mismatch: {total}")
    report: dict[str, Any] = {
        "status": "DRY_RUN_VALIDATED" if not execute else "INDEXING",
        "index": INDEX,
        "snapshot_id": snapshot_id,
        "rows_validated": total,
        "source_sha256": source_hash,
        "manifest_sha256": manifest_hash,
        "grain": list(GRAIN),
        "batch_size": BATCH_SIZE,
        "capacity": gate,
    }
    if not execute:
        return report

    ensure_dedicated_index(es_url, manifest_hash, snapshot_id)
    state_path = STATE_DIR / f"{snapshot_id}.json"
    state = {
        "index": INDEX,
        "snapshot_id": snapshot_id,
        "manifest_sha256": manifest_hash,
        "source_sha256": source_hash,
        "batches_completed": 0,
        "created": 0,
        "conflicts_verified": 0,
        "rows_submitted": 0,
    }
    created_total = conflicts_total = batch_count = 0
    batch: list[tuple[dict[str, Any], str, str]] = []
    for item in validated_rows(source_path, columns, snapshot_id):
        batch.append(item)
        if len(batch) < BATCH_SIZE:
            continue
        capacity_gate(es_url)
        created, conflicts = bulk_create(es_url, batch, snapshot_id, manifest_hash)
        created_total += created
        conflicts_total += conflicts
        batch_count += 1
        state.update(
            {
                "batches_completed": batch_count,
                "created": created_total,
                "conflicts_verified": conflicts_total,
                "rows_submitted": batch_count * BATCH_SIZE,
                "last_batch_created": created,
                "last_batch_conflicts": conflicts,
            }
        )
        atomic_state(state_path, state)
        batch = []
    if batch:
        capacity_gate(es_url)
        created, conflicts = bulk_create(es_url, batch, snapshot_id, manifest_hash)
        created_total += created
        conflicts_total += conflicts
        batch_count += 1
        state.update(
            {
                "batches_completed": batch_count,
                "created": created_total,
                "conflicts_verified": conflicts_total,
                "rows_submitted": EXPECTED_ROWS,
                "last_batch_created": created,
                "last_batch_conflicts": conflicts,
            }
        )
        atomic_state(state_path, state)

    request(es_url, "POST", f"/{INDEX}/_refresh")
    count = request(es_url, "GET", f"/{INDEX}/_count").get("count")
    if count != EXPECTED_ROWS:
        raise IndexingError(f"final document count mismatch: {count} != {EXPECTED_ROWS}")
    final_gate = capacity_gate(es_url)
    final_health = request(es_url, "GET", "/_cluster/health")
    if final_health.get("status") != "green":
        raise IndexingError(f"cluster health degraded after indexing: {final_health}")
    state.update(
        {
            "status": "VERIFIED",
            "final_count": count,
            "created": created_total,
            "conflicts_verified": conflicts_total,
            "batches_completed": batch_count,
            "capacity_after": final_gate,
            "cluster_health_after": final_health,
        }
    )
    atomic_state(state_path, state)
    report.update(
        {
            "status": "VERIFIED",
            "documents": count,
            "created": created_total,
            "conflicts_verified": conflicts_total,
            "batches": batch_count,
            "state_file": str(state_path),
            "capacity_after": final_gate,
        }
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--es-url", default=ES_URL)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="create the dedicated index and write the verified capture",
    )
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.es_url, args.execute), indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "BLOCKED", "error": str(exc)}, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
