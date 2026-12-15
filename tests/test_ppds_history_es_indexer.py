from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1] / "scripts" / "operations" / "index_ppds_history_to_es.py"
)
SPEC = importlib.util.spec_from_file_location("ppds_es_indexer", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
indexer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(indexer)


def sample_row() -> dict[str, object]:
    return {
        "CATEGORY": "AU",
        "CATEGORY_TYPE": "2",
        "CONF_QUANTITY": 0.0,
        "CREATE_DATE": "20260925",
        "CREATE_TIME": "235235",
        "DELKZ": "AR",
        "DEVQUANTITY": 0.0,
        "FINAL_CONFIRMED": None,
        "FIRST_REQ_DATE": 0,
        "FREI_DAT": "00000000",
        "FREI_MNG": 0.0,
        "IO_END_TIME": 20261027123536,
        "IO_TIME": 20261027123536,
        "IS_ISSUED": 1,
        "ITEM": 39827,
        "MAKTX": "Screw",
        "MANDT": "500",
        "MATNR": "000000000001823089",
        "NO_PEG_QTY": 0.0,
        "ORDID": "opaque-id",
        "ORDNO": "000001028255",
        "ORDTYPE": {"_blob": {"json_valid": False}},
        "ORIGINAL_QUANTITY": 0.0,
        "PART_CONFIRMED": None,
        "PEG_ORDNO": None,
        "PEG_QUANTITY": 0.0,
        "PEG_TEXT10": None,
        "QUANTITY": 0.0,
        "REAL_QUANTITY": 0.0,
        "RELEASED": None,
        "REMAIN_QUANTITY": 0.0,
        "SPERRGRUND": None,
        "STARTED": None,
        "STATUS": 2,
        "TYPE": {"_blob": {"json_valid": False}},
        "WERKS": "6730",
    }


def test_mapping_is_strict_and_covers_the_exact_verified_projection() -> None:
    mapping = indexer.build_mapping()
    props = mapping["properties"]
    assert mapping["dynamic"] == "strict"
    assert len(props) == 42  # 36 source fields + 6 provenance fields
    assert props["MAKTX"]["type"] == "text"
    assert props["QUANTITY"]["type"] == "double"
    assert props["IO_TIME"]["type"] == "long"
    assert props["CREATE_DATE"]["type"] == "keyword"
    assert props["TYPE"] == {"type": "object", "enabled": False}
    assert props["ORDTYPE"] == {"type": "object", "enabled": False}


def test_document_id_is_deterministic_and_snapshot_scoped() -> None:
    row = sample_row()
    first = indexer.document_id("snapshot-a", row)
    assert first == indexer.document_id("snapshot-a", dict(row))
    assert first != indexer.document_id("snapshot-b", row)


def test_document_id_rejects_missing_grain() -> None:
    row = sample_row()
    row["ORDNO"] = None
    try:
        indexer.document_id("snapshot-a", row)
    except indexer.IndexingError as exc:
        assert "grain" in str(exc)
    else:
        raise AssertionError("missing grain must fail closed")


def test_row_hash_covers_all_source_fields() -> None:
    row = sample_row()
    first = indexer.row_hash(row)
    changed = dict(row)
    changed["QUANTITY"] = 12.5
    assert first != indexer.row_hash(changed)


def test_bulk_conflicts_require_exact_source_row_hash(monkeypatch) -> None:
    row = sample_row()
    doc_id = indexer.document_id("snapshot-a", row)
    digest = indexer.row_hash(row)
    calls = []

    def fake_request(_url, method, path, payload=None, **_kwargs):
        calls.append((method, path, payload))
        if path == "/_bulk?refresh=false":
            return {"items": [{"create": {"status": 409}}]}
        if path == f"/{indexer.INDEX}/_mget":
            return {
                "docs": [
                    {
                        "_id": doc_id,
                        "found": True,
                        "_source": {
                            "_source_manifest_sha256": "manifest-hash",
                            "_source_row_sha256": digest,
                        },
                    }
                ]
            }
        raise AssertionError(path)

    monkeypatch.setattr(indexer, "request", fake_request)
    created, conflicts = indexer.bulk_create(
        "http://unused", [(row, doc_id, digest)], "snapshot-a", "manifest-hash"
    )
    assert (created, conflicts) == (0, 1)
    assert len(calls) == 2
