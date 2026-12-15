from __future__ import annotations

import pytest

from mes_mcp.mining.baseline_delta_mappings import (
    MAPPING_CONTRACT_VERSION,
    baseline_mapping,
    delta_mapping,
    index_mappings,
    scope_heads_mapping,
    scope_runs_mapping,
)


def test_object_index_mappings_cover_all_four_history_families():
    mappings = index_mappings("AFPO")
    assert set(mappings) == {
        "mining_baseline_afpo",
        "mining_delta_afpo",
        "mining_scope_runs",
        "mining_scope_heads",
    }
    assert all(value["dynamic"] == "strict" for value in mappings.values())
    assert all(
        value["_meta"]["mapping_contract_version"] == MAPPING_CONTRACT_VERSION
        for value in mappings.values()
    )


def test_baseline_and_delta_keep_dynamic_source_images_under_strict_envelopes():
    baseline = baseline_mapping()
    delta = delta_mapping()
    assert baseline["properties"]["row"] == {"type": "object", "dynamic": True}
    assert baseline["properties"]["business_key"]["dynamic"] is True
    assert delta["properties"]["after_image"]["dynamic"] is True
    assert delta["properties"]["changed_fields"]["type"] == "keyword"
    assert delta["properties"]["operation"]["type"] == "keyword"


def test_manifest_and_head_mappings_cover_commit_contract_fields():
    manifest = scope_runs_mapping()["properties"]
    head = scope_heads_mapping()["properties"]
    assert {
        "source_object",
        "scope_id",
        "snapshot_id",
        "previous_snapshot_id",
        "history_kind",
        "schema_contract_version",
        "source_observed_at",
        "document_count",
        "baseline_id",
        "state",
    } == set(manifest)
    assert {
        "source_object",
        "scope_id",
        "snapshot_id",
        "baseline_id",
        "schema_contract_version",
        "source_observed_at",
        "history_manifest_id",
        "history_kind",
    } == set(head)
    assert manifest["document_count"]["type"] == "long"
    assert manifest["source_observed_at"]["type"] == "date"


def test_index_mappings_are_fresh_and_do_not_share_mutable_nested_objects():
    first = index_mappings("AFPO")
    first["mining_baseline_afpo"]["properties"]["row"]["dynamic"] = "strict"
    second = index_mappings("AFPO")
    assert second["mining_baseline_afpo"]["properties"]["row"]["dynamic"] is True


@pytest.mark.parametrize(
    ("source_object", "index_prefix"),
    [("AFPO*", "mining"), ("AFPO", "Mining"), ("", "mining"), ("AFPO", "bad prefix")],
)
def test_index_mappings_reject_untrusted_index_fragments(source_object, index_prefix):
    with pytest.raises(ValueError):
        index_mappings(source_object, index_prefix=index_prefix)
