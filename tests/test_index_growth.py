from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from mes_mcp.mining.index_growth import (
    append_sample,
    build_sample,
    fetch_stats,
)


def _payload() -> dict:
    return {
        "_all": {
            "primaries": {
                "docs": {"count": 12},
                "store": {"size_in_bytes": 4096},
            }
        },
        "indices": {
            "index-b": {
                "primaries": {
                    "docs": {"count": 7},
                    "store": {"size_in_bytes": 3072},
                },
                "total": {
                    "docs": {"count": 7},
                    "store": {"size_in_bytes": 3072},
                },
            },
            "index-a": {
                "primaries": {
                    "docs": {"count": 5},
                    "store": {"size_in_bytes": 1024},
                },
                "total": {
                    "docs": {"count": 5},
                    "store": {"size_in_bytes": 1024},
                },
            },
        },
    }


def test_build_sample_sorts_indices_and_preserves_aggregate_metrics():
    sample = build_sample(
        _payload(),
        captured_at=datetime(2026, 12, 11, tzinfo=timezone.utc),
        hostname="FVN-ML-001",
    )

    assert sample["index_count"] == 2
    assert sample["aggregate_primary_docs"] == 12
    assert sample["aggregate_primary_store_bytes"] == 4096
    assert [item["index"] for item in sample["indices"]] == ["index-a", "index-b"]
    assert sample["read_only"] is True
    assert sample["http_method"] == "GET"


@pytest.mark.parametrize(
    "value",
    [
        {"indices": {}, "_all": {"primaries": {}}},
        {
            "indices": {"index-a": {}},
            "_all": {
                "primaries": {
                    "docs": {"count": -1},
                    "store": {"size_in_bytes": 0},
                }
            },
        },
    ],
)
def test_build_sample_fails_closed_on_empty_or_malformed_response(value):
    with pytest.raises((ValueError, AttributeError)):
        build_sample(value)


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1:9200",
        "http://example.com:9200",
        "http://user:password@127.0.0.1:9200",
        "http://127.0.0.1:9200/other",
    ],
)
def test_fetch_stats_rejects_non_loopback_or_non_plain_urls(url):
    with pytest.raises(ValueError):
        fetch_stats(url)


def test_append_sample_creates_private_jsonl_file(tmp_path: Path):
    output = tmp_path / "evidence" / "samples.jsonl"
    append_sample(output, {"read_only": True, "index_count": 1})

    assert output.read_text(encoding="utf-8") == '{"read_only":true,"index_count":1}\n'
    assert output.stat().st_mode & 0o777 == 0o600
