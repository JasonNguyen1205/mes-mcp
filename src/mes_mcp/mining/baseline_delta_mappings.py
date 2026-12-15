"""Strict Elasticsearch mappings for immutable baseline/delta history indices.

This module only returns mapping definitions. It never creates indices, templates,
aliases, settings, or connections.
"""

from __future__ import annotations

import re
from typing import Any

MAPPING_CONTRACT_VERSION = 1


def _keyword() -> dict[str, str]:
    return {"type": "keyword"}


def _date() -> dict[str, str]:
    return {"type": "date", "format": "strict_date_optional_time||epoch_millis"}


def _object(*, dynamic: bool | str = True) -> dict[str, Any]:
    return {"type": "object", "dynamic": dynamic}


def _mapping(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "dynamic": "strict",
        "_meta": {
            "history_contract": "baseline-delta-v1",
            "mapping_contract_version": MAPPING_CONTRACT_VERSION,
        },
        "properties": properties,
    }


def baseline_mapping() -> dict[str, Any]:
    """Return the strict top-level mapping for one source-object baseline index."""
    return _mapping(
        {
            "source_object": _keyword(),
            "scope_id": _keyword(),
            "baseline_id": _keyword(),
            "snapshot_id": _keyword(),
            "business_key_hash": _keyword(),
            "business_key": _object(),
            "row_hash": _keyword(),
            "row": _object(),
            "source_observed_at": _date(),
            "schema_contract_version": _keyword(),
        }
    )


def delta_mapping() -> dict[str, Any]:
    """Return the strict top-level mapping for one source-object delta index."""
    return _mapping(
        {
            "event_id": _keyword(),
            "source_object": _keyword(),
            "scope_id": _keyword(),
            "snapshot_id": _keyword(),
            "previous_snapshot_id": _keyword(),
            "business_key_hash": _keyword(),
            "business_key": _object(),
            "operation": _keyword(),
            "before_hash": _keyword(),
            "after_hash": _keyword(),
            "changed_fields": _keyword(),
            "after_image": _object(),
            "source_observed_at": _date(),
            "schema_contract_version": _keyword(),
        }
    )


def scope_runs_mapping() -> dict[str, Any]:
    """Return the strict top-level mapping for immutable run manifests."""
    return _mapping(
        {
            "source_object": _keyword(),
            "scope_id": _keyword(),
            "snapshot_id": _keyword(),
            "previous_snapshot_id": _keyword(),
            "history_kind": _keyword(),
            "schema_contract_version": _keyword(),
            "source_observed_at": _date(),
            "document_count": {"type": "long"},
            "baseline_id": _keyword(),
            "state": _keyword(),
        }
    )


def scope_heads_mapping() -> dict[str, Any]:
    """Return the strict top-level mapping for the per-scope commit pointer."""
    return _mapping(
        {
            "source_object": _keyword(),
            "scope_id": _keyword(),
            "snapshot_id": _keyword(),
            "baseline_id": _keyword(),
            "schema_contract_version": _keyword(),
            "source_observed_at": _date(),
            "history_manifest_id": _keyword(),
            "history_kind": _keyword(),
        }
    )


def index_mappings(
    source_object: str, *, index_prefix: str = "mining"
) -> dict[str, dict[str, Any]]:
    """Return the four exact index names and their mapping bodies for one object.

    The returned values are fresh dictionaries and may be passed as the ``mappings``
    argument to an explicitly selected non-production Elasticsearch index-create call.
    This function itself performs no I/O.
    """
    if not isinstance(index_prefix, str) or not re.fullmatch(r"[a-z0-9_-]+", index_prefix):
        raise ValueError("index_prefix may contain only lowercase letters, digits, '_' and '-'")
    if not isinstance(source_object, str) or not re.fullmatch(r"[A-Za-z0-9_]+", source_object):
        raise ValueError("source_object must be a simple SAP/MES object identifier")
    obj = source_object.lower()
    return {
        f"{index_prefix}_baseline_{obj}": baseline_mapping(),
        f"{index_prefix}_delta_{obj}": delta_mapping(),
        f"{index_prefix}_scope_runs": scope_runs_mapping(),
        f"{index_prefix}_scope_heads": scope_heads_mapping(),
    }
