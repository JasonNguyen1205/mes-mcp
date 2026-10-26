from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mes_mcp.research import ResearchInputError, research_sap_metadata


def test_metadata_research_returns_verified_page_and_cursor() -> None:
    calls = []

    def fake_fetch(**kwargs):
        calls.append(kwargs)
        return [
            {"COLUMN_ID": 1, "COLUMN_NAME": "MANDT"},
            {"COLUMN_ID": 2, "COLUMN_NAME": "MATNR"},
        ]

    result = research_sap_metadata(
        "matdoc", after_column_id=0, page_size=2, fetch_page=fake_fetch
    )
    assert result["status"] == "VERIFIED_PAGE"
    assert result["object_name"] == "MATDOC"
    assert result["has_more"] is True
    assert result["next_after_column_id"] == 2
    assert result["scope_complete"] is False
    assert calls[0]["metadata_source"] == "ddic"
    assert calls[0]["after_column_id"] == 0


def test_metadata_research_empty_page_is_inconclusive() -> None:
    result = research_sap_metadata("MATDOC", fetch_page=lambda **_: [])
    assert result["status"] == "INCONCLUSIVE_EMPTY_PAGE"
    assert result["scope_complete"] is False
    assert "inconclusive" in result["note"]


def test_metadata_research_rejects_invalid_paging() -> None:
    with pytest.raises(ResearchInputError):
        research_sap_metadata("MATDOC", page_size=0)
    with pytest.raises(ResearchInputError):
        research_sap_metadata("MATDOC", after_column_id=-1)


def test_metadata_research_marks_connector_failure_unverified() -> None:
    result = research_sap_metadata(
        "MATDOC", fetch_page=lambda **_: (_ for _ in ()).throw(TimeoutError("timed out"))
    )
    assert result["status"] == "UNVERIFIED"
    assert result["scope_complete"] is False
    assert result["error_type"] == "TimeoutError"


def test_metadata_research_rejects_nonadvancing_cursor() -> None:
    result = research_sap_metadata(
        "MATDOC",
        after_column_id=10,
        fetch_page=lambda **_: [{"COLUMN_ID": 10, "COLUMN_NAME": "X"}],
    )
    assert result["status"] == "UNVERIFIED"
    assert "did not advance" in result["error_message"]
