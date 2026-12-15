"""Elasticsearch client for MES MCP — connection management, mapping generation, and indexing helpers."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from pydantic_settings import BaseSettings, SettingsConfigDict

# Ensure .env is loaded before any Pydantic Settings reads from os.environ.
# This fixes the Pydantic Settings v2 boolean-parsing bug where string 'true'
# would not be recognized as True; we bypass by pre-loading env vars first.
try:
    from dotenv import load_dotenv  # type: ignore[import-untyped]

    _dotenv_loaded = False
    for _path in (
        os.path.join(os.path.dirname(__file__), '..', '.env'),          # project root
        '/home/jason_nguyen/mes-mcp/.env',                              # explicit fallback
    ):
        if not _dotenv_loaded and os.path.isfile(_path):
            load_dotenv(_path, override=False)
            _dotenv_loaded = True
except ImportError:  # dotenv may be optional in some environments
    pass

logger = logging.getLogger(__name__)

# Business keys used to make retries within one scan idempotent while preserving
# separate snapshots across scans. Unknown objects fall back to a canonical row hash.
_INDEX_ROW_KEY_FIELDS: dict[str, tuple[str, ...]] = {
    "AFPO": ("MANDT", "AUFNR", "POSNR"),
    "AFKO": ("MANDT", "AUFNR"),
    "PLAF": ("MANDT", "PLNUM"),
    "T438T": ("MANDT", "SPRAS", "DISMM"),
    "AUFK": ("MANDT", "AUFNR"),
    "RESB": ("MANDT", "RSNUM", "RSPOS", "RSART"),
    "MARC": ("MANDT", "MATNR", "WERKS"),
    "MARD": ("MANDT", "MATNR", "WERKS", "LGORT"),
    "MCHB": ("MANDT", "MATNR", "WERKS", "LGORT", "CHARG"),
    "EBAN": ("MANDT", "BANFN", "BNFPO"),
    "EKKO": ("MANDT", "EBELN"),
    "EKPO": ("MANDT", "EBELN", "EBELP"),
    "EKKN": ("MANDT", "EBELN", "EBELP", "ZEKKN"),
    "EKET": ("MANDT", "EBELN", "EBELP", "ETENR"),
    "EKBE": ("MANDT", "EBELN", "EBELP", "ZEKKN", "VGABE", "GJAHR", "BELNR", "BUZEI"),
    # MATDOC may contain complementary MDOC/MDOC_CP rows for the same document item.
    # Include all verified sub-item identity fields so one record type cannot overwrite another.
    "MATDOC": ("MANDT", "KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6"),
    "MSEG": ("MANDT", "MBLNR", "MJAHR", "ZEILE"),
    "MARM": ("MANDT", "MATNR", "MEINH"),
    "MKAL": ("MANDT", "MATNR", "WERKS", "VERID"),
    "MSKU": ("MANDT", "MATNR", "WERKS", "KUNNR", "CHARG", "SOBKZ"),
    "MSLB": ("MANDT", "MATNR", "WERKS", "LIFNR", "CHARG", "SOBKZ"),
    "T006": ("MANDT", "MSEHI"),
    "T460A": ("MANDT", "WERKS", "SOBSL"),
    "T460T": ("MANDT", "SPRAS", "WERKS", "SOBSL"),
    "QALS": ("MANDANT", "PRUEFLOS"),
    "QAVE": ("MANDANT", "PRUEFLOS", "KZART", "ZAEHLER"),
    "QAMB": ("MANDANT", "PRUEFLOS", "ZAEHLER"),
    "QPAC": ("MANDT", "WERKS", "KATALOGART", "AUSWAHLMGE", "CODEGRUPPE", "CODE", "VERSIONAM"),
    "QPAM": ("MANDT", "WERKS", "KATALOGART", "AUSWAHLMGE"),
    "QPCT": ("MANDT", "KATALOGART", "CODEGRUPPE", "CODE", "SPRACHE", "VERSION"),
    "QPGT": ("MANDANT", "KATALOGART", "CODEGRUPPE", "SPRACHE"),
    "TQ07": ("MANDT", "FOLGEAKTI"),
    "MARA": ("MANDT", "MATNR"),
    "EKES": ("MANDT", "EBELN", "EBELP", "ETENS"),
    "MAST": ("MANDT", "MATNR", "WERKS", "STLAN", "STLNR", "STLAL"),
    "STKO": ("MANDT", "STLTY", "STLNR", "STLAL", "STKOZ"),
    "STPO": ("MANDT", "STLTY", "STLNR", "STLKN", "STPOZ"),
    "STAS": ("MANDT", "STLTY", "STLNR", "STLAL", "STLKN", "STASZ"),
    "AENR": ("MANDT", "AENNR"),
    "AEOI": ("MANDT", "AENNR", "AETYP", "OBJKT"),
    "T415S": ("MANDT", "STLST"),
    "T415T": ("MANDT", "SPRAS", "STLST"),
    "T419S": ("MANDT", "AENST"),
    "T419T": ("MANDT", "SPRAS", "AENST"),
    "TCC01": ("AETYP",),
}


@dataclass(frozen=True)
class MappingField:
    """Single mapping field definition for an index."""
    name: str
    type: str  # keyword | text | integer | long | date | float | boolean
    store: bool = True
    index: bool = True
    properties: Optional[Dict[str, Any]] = None  # nested objects


@dataclass(frozen=True)
class MappingConfig:
    """Mapping configuration for a single SAP object type."""
    search_fields: Sequence[str]
    fields: List[MappingField]
    analyzer: str = "standard"


# ---------------------------------------------------------------------------
# Config — environment-driven, no hard-coded defaults beyond ES URL.
# ---------------------------------------------------------------------------


class ESSettings(BaseSettings):
    """Elasticsearch connection settings for MES MCP mining."""

    es_url: str = "http://localhost:9200"
    enabled: bool = False  # off by default; activate via MES_MCP_ES_ENABLED=1
    index_prefix: str = "mining"
    replica_shards: int = 0  # single-node dev — no replicas needed
    primary_shards: int = 1
    timeout_ms: int = 30_000
    model_config = SettingsConfigDict(env_prefix="MES_MCP_ES_", extra="ignore")

    def __init__(self, **values: Any) -> None:
        # Keep deployment overrides explicit and deterministic across the
        # installed pydantic-settings versions used by the MCP runtime.
        environment_fields = {
            "es_url": "MES_MCP_ES_URL",
            "enabled": "MES_MCP_ES_ENABLED",
            "index_prefix": "MES_MCP_ES_INDEX_PREFIX",
            "replica_shards": "MES_MCP_ES_REPLICA_SHARDS",
            "primary_shards": "MES_MCP_ES_PRIMARY_SHARDS",
            "timeout_ms": "MES_MCP_ES_TIMEOUT_MS",
        }
        for field_name, environment_name in environment_fields.items():
            if field_name not in values and environment_name in os.environ:
                values[field_name] = os.environ[environment_name]
        super().__init__(**values)

    @classmethod
    def is_enabled(cls) -> bool:
        """Return True if MES mining to Elasticsearch is enabled."""
        raw = os.environ.get("MES_MCP_ES_ENABLED", "false")
        return raw.strip().lower() in ("true", "1", "yes")

    @classmethod
    def preserve_snapshot_history_enabled(cls) -> bool:
        """Return the explicit opt-in for append-only snapshot IDs.

        Read directly from os.environ, matching is_enabled(), because the existing
        deployment loads these safety-critical toggles outside Pydantic Settings.
        """
        raw = os.environ.get("MES_MCP_ES_PRESERVE_SNAPSHOT_HISTORY", "false")
        return raw.strip().lower() in ("true", "1", "yes")




# ---------------------------------------------------------------------------
# Client wrapper around the async ES client.
# ---------------------------------------------------------------------------

def _exact_keyword_field_path(mapping_properties: Dict[str, Any], field_name: str) -> str:
    """Resolve a field path that has exact, non-analyzed keyword semantics."""
    definition = mapping_properties.get(field_name)
    if not isinstance(definition, dict):
        raise ValueError(f"Elasticsearch mapping does not define required field {field_name}")
    if definition.get("type") in {"keyword", "constant_keyword", "wildcard"}:
        return field_name
    keyword = (definition.get("fields") or {}).get("keyword")
    if isinstance(keyword, dict) and keyword.get("type") in {"keyword", "constant_keyword", "wildcard"}:
        return f"{field_name}.keyword"
    raise ValueError(f"Elasticsearch field {field_name} has no exact keyword mapping")


class MiningElasticsearchClient:
    """Thin wrapper around the async ES client with bounded, explicit search results."""

    def __init__(self, es_client: Any | None = None):
        self._client = es_client
        self._initialized: Dict[str, bool] = {}
        self._settings = ESSettings()

    @property
    def settings(self) -> ESSettings:
        return self._settings

    async def connect(self) -> None:
        """Create the async Elasticsearch client."""
        from elasticsearch import AsyncElasticsearch  # type: ignore[import-untyped]
        self._client = AsyncElasticsearch(
            self._settings.es_url,
            request_timeout=self._settings.timeout_ms / 1000.0,
            retry_on_timeout=True,
        )
        logger.info("Connected to Elasticsearch at %s", self._settings.es_url)

    async def close(self) -> None:
        """Close the transport; any continuation PIT remains server-side until TTL."""
        if self._client is not None:
            await self._client.close()

    def _index_name_for_object_type(self, object_type: str) -> str:
        return f"{self._settings.index_prefix}_{object_type.lower()}"

    async def _resolve_index(self, object_type: str | None) -> str:
        """Resolve configured/legacy index names or raise a typed scope error.

        If the preferred (configured) index exists but is empty, continue scanning
        to legacy / exact-match candidates so an empty placeholder cannot mask
        indexed data.  If all candidates are empty, return the first one deterministically
        so a fully exhausted query still reports zero hits for that index scope.
        """
        assert self._client is not None
        if not object_type:
            return "mining_*,mes-sap-mining-*"

        async def _count(index_name: str) -> int | None:
            try:
                # Count is a document API on Elasticsearch, not an indices-admin API.
                resp = await self._client.count(index=index_name)
                raw_count = resp.get("count", 0) if isinstance(resp, dict) or hasattr(resp, "get") else getattr(resp, "count", 0)
                return int(raw_count or 0)
            except Exception as exc:
                logger.warning("ES count failed for %s; trying bounded search fallback", index_name, exc_info=exc)
                nonlocal _last_count_exc
                _last_count_exc = exc
                return None

        candidates = [
            self._index_name_for_object_type(object_type),
            f"mes-sap-mining-{object_type.lower()}",
            object_type.upper(),
        ]

        existing_candidates: list[str] = []
        confirmed_empty: list[str] = []
        count_errors: list[tuple[str, Exception]] = []
        _last_count_exc: Exception | None = None  # captured from last failed _count call

        for candidate in candidates:
            try:
                exists = await self._client.indices.exists(index=candidate)
            except Exception as exc:
                raise ES_UNAVAILABLE(exc, object_type) from exc

            if not exists:
                continue
            existing_candidates.append(candidate)

            doc_count = await _count(candidate)
            if doc_count is None:
                # Transport / count error — record and keep scanning.
                if _last_count_exc is not None:
                    count_errors.append((candidate, _last_count_exc))
                continue
            if doc_count > 0:
                return candidate  # first populated wins, preserving preferred-then-legacy order
            confirmed_empty.append(candidate)

        # If count failed, try a bounded match_all search on each affected candidate.
        # A successful zero-hit fallback is authoritative evidence that the index is
        # empty; it must not be converted into ES_UNAVAILABLE. If any existing candidate
        # remains unverified, keep the result fail-closed.
        if count_errors:
            fallback_failures: list[tuple[str, Exception]] = []
            for idx_name, _exc in count_errors:
                try:
                    resp = await self._client.search(
                        index=idx_name,
                        body={"query": {"match_all": {}}, "size": 0, "track_total_hits": True},
                        timeout="5s",
                    )
                    total = (resp.get("hits") or {}).get("total", {})
                    if isinstance(total, dict):
                        doc_count = int(total.get("value", 0) or 0)
                    else:
                        doc_count = int(total) if total is not None else 0
                    if doc_count > 0:
                        return idx_name
                    confirmed_empty.append(idx_name)
                except Exception as search_exc:
                    fallback_failures.append((idx_name, search_exc))
                    logger.warning(
                        "Fallback match_all search also failed for %s (count was already failing): %s",
                        idx_name, search_exc,
                    )

            if existing_candidates and len(confirmed_empty) == len(existing_candidates):
                return existing_candidates[0]

            idx_name, exc = count_errors[0]
            detail = f"count failed for {idx_name}; one or more existing candidates could not be verified"
            if fallback_failures:
                detail += f"; fallback search failed for {fallback_failures[0][0]}"
            raise ES_UNAVAILABLE(detail, object_type) from exc

        # Every existing candidate was counted successfully and found empty.
        if existing_candidates:
            return existing_candidates[0]

        # No candidate was found to exist — propagate the original scope error.
        raise NOT_FOUND_IN_INDEX_SCOPE(object_type)

    async def ensure_index(self, object_type: str, mapping_config: MappingConfig) -> bool:
        """Create an index if missing. This method is not used by search."""
        if self._initialized.get(object_type):
            return True
        assert self._client is not None
        idx = self._index_name_for_object_type(object_type)
        properties: Dict[str, Any] = {}
        for f in mapping_config.fields:
            if f.properties:
                properties[f.name] = {"type": "nested", "properties": f.properties}
            else:
                properties[f.name] = {"type": f.type, "store": f.store, "index": f.index}
        body = {
            "settings": {
                "number_of_shards": self._settings.primary_shards,
                "number_of_replicas": self._settings.replica_shards,
            },
            "mappings": {"properties": properties},
        }
        if not await self._client.indices.exists(index=idx):
            try:
                await self._client.indices.create(index=idx, body=body)
            except Exception as exc:
                error_body = getattr(exc, "body", None)
                error = error_body.get("error") if isinstance(error_body, Mapping) else None
                error_type = error.get("type") if isinstance(error, Mapping) else None
                is_create_race = (
                    error_type == "resource_already_exists_exception"
                    or "resource_already_exists_exception" in str(exc)
                )
                if not is_create_race or not await self._client.indices.exists(index=idx):
                    raise
                logger.info(
                    "Elasticsearch index %s was created concurrently; reusing it",
                    idx,
                )
        self._initialized[object_type] = True
        return True

    async def index_rows(
        self,
        object_type: str,
        scan_id: int,
        rows: Sequence[Dict[str, Any]],
        *,
        idempotency_scope: str | None = None,
        snapshot_id: str | None = None,
    ) -> int:
        """Bulk-index a batch idempotently and fail on any partial bulk error.

        By default, stable business keys overwrite the same scope's prior snapshot.
        When MES_MCP_ES_PRESERVE_SNAPSHOT_HISTORY is enabled and snapshot_id is
        supplied, snapshot_id is included in the document ID so completed runs
        coexist. In that mode stale-scope pruning is disabled; retention must be
        designed and approved separately before enabling it in a live service.
        """
        if not self._client or not ESSettings.is_enabled() or not rows:
            return 0
        object_name = object_type.upper()
        idx = self._index_name_for_object_type(object_name)
        key_fields = _INDEX_ROW_KEY_FIELDS.get(object_name, ())
        actions: list[dict[str, Any]] = []
        for row in rows:
            enriched = dict(row)
            enriched["_scan_id"] = scan_id
            enriched["_object_type"] = object_name
            enriched["source_object"] = object_name
            source_client = row.get("MANDT", row.get("MANDANT"))
            if source_client is not None:
                enriched["source_client"] = str(source_client)
            enriched["_indexed_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
            if idempotency_scope:
                enriched["_index_scope_id"] = idempotency_scope
            if snapshot_id:
                enriched["_snapshot_id"] = snapshot_id
            if key_fields and all(field in row and row[field] is not None for field in key_fields):
                identity: Any = [row[field] for field in key_fields]
            else:
                identity = row
            id_payload = json.dumps(
                {
                    "object_type": object_name,
                    "scope": idempotency_scope if idempotency_scope else None,
                    "scan_id": None if idempotency_scope else scan_id,
                    "snapshot_id": snapshot_id if ESSettings.preserve_snapshot_history_enabled() else None,
                    "identity": identity,
                },
                sort_keys=True, separators=(",", ":"), default=str,
            )
            document_id = hashlib.sha256(id_payload.encode("utf-8")).hexdigest()
            actions.extend(({"index": {"_index": idx, "_id": document_id}}, enriched))
        try:
            result = await self._client.bulk(operations=actions, refresh=True)
        except Exception as exc:
            logger.error("ES bulk index failed for %s (scan=%d): %s", object_name, scan_id, exc)
            raise ES_ERROR(exc) from exc

        items = result.get("items", [])
        failures = []
        for item in items:
            operation = next(iter(item.values()), {}) if isinstance(item, dict) else {}
            if operation.get("error") or not 200 <= int(operation.get("status", 0)) < 300:
                failures.append(operation.get("error") or {"status": operation.get("status")})
        if len(items) != len(rows) or failures:
            raise ES_ERROR(
                f"Bulk indexing incomplete for {object_name} scan {scan_id}: "
                f"expected={len(rows)} returned={len(items)} failures={failures[:3]}"
            )
        return len(rows)

    async def index_scope_status(
        self,
        *,
        source_object: str,
        scope_id: str,
        snapshot_id: str,
        scan_id: int,
        status: str,
        rows_seen: int,
        pages_completed: int,
        source: str,
        client: str | None = None,
        plant: str | None = None,
        order_no: str | None = None,
        material_no: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        storage_location: str | None = None,
        batch: str | None = None,
        schema_evidence_id: str | None = None,
    ) -> str:
        """Persist verified scope completion, including empty results, separately from business rows.

        This is pipeline metadata only. It must only be called after the page fetcher
        confirms scope exhaustion; errors and incomplete scopes must never be encoded
        as completed-empty evidence.
        """
        if not self._client or not ESSettings.is_enabled():
            raise ES_UNAVAILABLE(object_type="SCOPE_STATUS")
        if status not in {"COMPLETED_EMPTY", "COMPLETED_WITH_ROWS"}:
            raise ValueError("scope status must describe a verified completed scope")
        if not scope_id or not snapshot_id or rows_seen < 0 or pages_completed < 0:
            raise ValueError("scope identity and non-negative counters are required")
        await self.ensure_index("SCOPE_STATUS", mapping_config_for_object("SCOPE_STATUS"))
        idx = self._index_name_for_object_type("SCOPE_STATUS")
        identity = json.dumps(
            {"source_object": source_object.upper(), "scope_id": scope_id, "snapshot_id": snapshot_id},
            sort_keys=True, separators=(",", ":"),
        )
        document_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        document = {
            "_object_type": "SCOPE_STATUS",
            "source_object": source_object.upper(),
            # Public alias plus internal cache key make scope metadata addressable to discovery.
            "scope_id": scope_id,
            "_index_scope_id": scope_id,
            "_snapshot_id": snapshot_id,
            "_scan_id": scan_id,
            "scope_status": status,
            "rows_seen": rows_seen,
            "pages_completed": pages_completed,
            "source": source,
            "source_client": client,
            "plant": plant,
            "order_no": order_no,
            "material_no": material_no,
            "date_from": date_from,
            "date_to": date_to,
            "storage_location": storage_location,
            "batch": batch,
            "schema_evidence_id": schema_evidence_id,
            "_indexed_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        try:
            await self._client.index(index=idx, id=document_id, document=document, refresh=True)
        except Exception as exc:
            logger.error("ES scope-status indexing failed for %s (%s): %s", source_object, scope_id, exc)
            raise ES_ERROR(exc, "SCOPE_STATUS") from exc
        return document_id

    async def prune_stale_scope_docs(self, object_type: str, scope_id: str, snapshot_id: str) -> int:
        """Remove prior snapshots only within one runner-owned local index scope.

        This is cache hygiene for Elasticsearch-derived evidence only; it never
        touches SAP/MES source data. The current snapshot is retained, and an
        empty verified snapshot intentionally removes stale documents in scope.
        """
        if not self._client or not ESSettings.is_enabled():
            raise ES_UNAVAILABLE(object_type=object_type)
        if not scope_id or not snapshot_id:
            raise ValueError("scope_id and snapshot_id are required for scoped cache pruning")
        if ESSettings.preserve_snapshot_history_enabled():
            logger.info(
                "Skipping stale-scope pruning because snapshot history preservation is enabled: object=%s scope=%s",
                object_type.upper(), scope_id,
            )
            return 0
        idx = self._index_name_for_object_type(object_type.upper())
        try:
            if not await self._client.indices.exists(index=idx):
                return 0
            mappings_response = await self._client.indices.get_mapping(index=idx)
            # elasticsearch-py 8 returns ObjectApiResponse, not a dict. Its body
            # contains the mapping dictionary; normalize before inspecting fields.
            mappings = getattr(mappings_response, "body", mappings_response)
            index_mapping = next(iter(mappings.values()), {}) if isinstance(mappings, Mapping) else {}
            mapping_properties = (index_mapping.get("mappings") or {}).get("properties") or {}
            try:
                scope_field = _exact_keyword_field_path(mapping_properties, "_index_scope_id")
                snapshot_field = _exact_keyword_field_path(mapping_properties, "_snapshot_id")
            except ValueError as mapping_exc:
                count_result = await self._client.count(index=idx)
                document_count = int(count_result.get("count", 0) or 0)
                if document_count == 0:
                    return 0
                raise ES_ERROR(
                    f"Cannot safely prune {object_type}: {mapping_exc}; index contains {document_count} documents"
                ) from mapping_exc
            request_timeout = max(30, self._settings.timeout_ms / 1000.0)
            delete_client = self._client
            options = getattr(self._client, "options", None)
            if callable(options):
                delete_client = options(request_timeout=request_timeout)
            result = await delete_client.delete_by_query(
                index=idx,
                body={"query": {"bool": {
                    "filter": [{"term": {scope_field: scope_id}}],
                    "must_not": [{"term": {snapshot_field: snapshot_id}}],
                }}},
                conflicts="proceed",
                refresh=True,
                wait_for_completion=True,
            )
        except Exception as exc:
            logger.error("Scoped stale snapshot cleanup failed for %s: %s", object_type, exc)
            raise ES_ERROR(f"Scoped stale snapshot cleanup failed for {object_type}: {exc}") from exc
        return int(result.get("deleted", 0))

    @staticmethod
    def _query_body(query_text: str | None, filters: Dict[str, Any] | None) -> dict[str, Any]:
        must_clauses: list[dict[str, Any]] = []
        filter_clauses: list[dict[str, Any]] = []
        if query_text:
            must_clauses.append({"multi_match": {
                "query": query_text, "type": "best_fields", "fields": ["*"],
            }})
        for key, value in (filters or {}).items():
            filter_clauses.append({"term": {key: value}})
        return {"bool": {"must": must_clauses, "filter": filter_clauses}}

    async def search_page(
        self,
        *,
        object_type: str | None = None,
        query_text: str | None = None,
        filters: Dict[str, Any] | None = None,
        sort_by: str | None = None,
        sort_order: str = "asc",
        size: int = 100,
        cursor_json: str | None = None,
    ) -> dict[str, Any]:
        """Fetch one bounded ES page using PIT + search_after when a cursor is used."""
        if not self._client or not ESSettings.is_enabled():
            return {"status": "ES_UNAVAILABLE", "hits": [], "hits_count": 0, "has_more": False}
        if isinstance(size, bool) or not isinstance(size, int) or size < 1:
            return {"status": "INVALID_SIZE", "error": "size must be a positive integer", "hits": [], "hits_count": 0}
        if cursor_json and size > 1000:
            return {"status": "INVALID_SIZE", "error": "cursor pagination is capped at size <= 1000", "hits": [], "hits_count": 0}
        if size > 10_000:
            size = 10_000
        if sort_order not in ("asc", "desc"):
            return {"status": "INVALID_SORT", "error": "sort_order must be asc or desc", "hits": [], "hits_count": 0}
        if sort_by and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", sort_by):
            return {"status": "INVALID_SORT", "error": "sort_by contains unsupported characters", "hits": [], "hits_count": 0}

        filters = dict(filters or {})
        context = {
            "object_type": object_type.upper() if object_type else None,
            "query_text": query_text or None,
            "filters": filters,
            "sort_by": sort_by or None,
            "sort_order": sort_order,
            "size": size,
        }
        context_hash = hashlib.sha256(json.dumps(context, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        pit_id: str | None = None
        search_after: list[Any] | None = None
        consumed_before = 0
        index_name: str | None = None
        try:
            if cursor_json:
                try:
                    cursor = json.loads(cursor_json)
                except (TypeError, ValueError):
                    return {"status": "INVALID_CURSOR", "error": "cursor_json must be valid JSON", "hits": [], "hits_count": 0}
                if not isinstance(cursor, dict) or cursor.get("v") != 1 or not cursor.get("pit_id") or not isinstance(cursor.get("search_after"), list):
                    return {"status": "INVALID_CURSOR", "error": "cursor payload is missing required fields", "hits": [], "hits_count": 0}
                if cursor.get("context_hash") != context_hash:
                    return {"status": "CURSOR_CONTEXT_MISMATCH", "error": "query/filter/object/sort/page size must match the original request", "hits": [], "hits_count": 0}
                pit_id = cursor["pit_id"]
                search_after = cursor["search_after"]
                consumed_before = cursor.get("consumed", 0)
                if isinstance(consumed_before, bool) or not isinstance(consumed_before, int) or consumed_before < 0:
                    return {"status": "INVALID_CURSOR", "error": "cursor consumed count is invalid", "hits": [], "hits_count": 0}
                index_name = cursor.get("index_name")
            else:
                index_name = await self._resolve_index(object_type)
                opened = await self._client.open_point_in_time(index=index_name, keep_alive="2m")
                pit_id = opened["id"]

            sort_clause: list[dict[str, Any]]
            if sort_by:
                sort_clause = [{sort_by: {"order": sort_order, "unmapped_type": "keyword"}}, {"_shard_doc": "asc"}]
            else:
                sort_clause = [{"_shard_doc": "asc"}]
            body: dict[str, Any] = {
                "pit": {"id": pit_id, "keep_alive": "2m"},
                "query": self._query_body(query_text, filters),
                "size": size,
                "sort": sort_clause,
                "track_total_hits": True,
            }
            if search_after is not None:
                body["search_after"] = search_after
            response = await self._client.search(body=body)
            pit_id = response.get("pit_id", pit_id)
            raw_hits = response.get("hits", {}).get("hits", [])
            hits: list[dict[str, Any]] = []
            for hit in raw_hits:
                doc = dict(hit.get("_source", {}))
                doc["_id"] = hit.get("_id", "")
                doc["_score"] = hit.get("_score", 0.0)
                hits.append(doc)
            total = response.get("hits", {}).get("total", 0)
            total_hits = int(total.get("value", 0)) if isinstance(total, dict) else int(total)
            total_relation = total.get("relation", "eq") if isinstance(total, dict) else "eq"
            next_after = raw_hits[-1].get("sort") if raw_hits else None
            consumed_after = consumed_before + len(raw_hits)
            has_more = bool(raw_hits) and (
                total_hits > consumed_after if total_relation == "eq" else len(raw_hits) == size
            )
            next_cursor = None
            if has_more and next_after is not None:
                next_cursor = json.dumps({
                    "v": 1, "pit_id": pit_id, "search_after": next_after,
                    "consumed": consumed_after, "context_hash": context_hash, "index_name": index_name,
                }, separators=(",", ":"))
            else:
                try:
                    await self._client.close_point_in_time(id=pit_id)
                except Exception:
                    logger.debug("Best-effort PIT close failed", exc_info=True)
            max_indexed_at = max(
                (
                    str(
                        hit.get("indexed_at")
                        or hit.get("_indexed_at")
                        or hit.get("_indexed_at_utc")
                        or ""
                    )
                    for hit in hits
                ),
                default="",
            ) or None
            return {
                "status": "OK", "query_text": query_text, "filters": filters,
                "object_type": object_type, "index_name": index_name,
                "hits_count": len(hits), "total_hits": total_hits, "total_relation": total_relation, "hits": hits,
                "has_more": has_more, "next_cursor": next_cursor,
                "completeness": "INCOMPLETE" if has_more else "COMPLETE",
                "freshness": {
                    "max_indexed_at_in_page": max_indexed_at,
                    "source_updated_at_available": False,
                    "note": "indexed_at is ingestion time, not a source-update timestamp",
                },
            }
        except NOT_FOUND_IN_INDEX_SCOPE as exc:
            return {"status": "NOT_FOUND_IN_INDEX_SCOPE", "error": str(exc), "object_type": object_type, "index_name": None, "hits": [], "hits_count": 0, "has_more": False}
        except ES_UNAVAILABLE as exc:
            return {"status": "ES_UNAVAILABLE", "error": str(exc), "object_type": object_type, "index_name": index_name, "hits": [], "hits_count": 0, "has_more": False}
        except Exception as exc:
            logger.exception("ES search failed for index %s", index_name)
            if pit_id:
                try:
                    await self._client.close_point_in_time(id=pit_id)
                except Exception:
                    pass
            error_text = f"{type(exc).__name__}: {exc}"
            lowered = error_text.lower()
            if "index_not_found_exception" in lowered or "no such index" in lowered:
                status = "NOT_FOUND_IN_INDEX_SCOPE"
            else:
                unavailable_markers = (
                    "connectionerror", "connectiontimeout", "timeout", "unavailable",
                    "connection refused", "connection reset",
                )
                status = "ES_UNAVAILABLE" if any(marker in lowered for marker in unavailable_markers) else "ES_ERROR"
            return {"status": status, "error": error_text, "object_type": object_type, "index_name": index_name, "hits": [], "hits_count": 0, "has_more": False}

    async def search(
        self,
        object_type: str | None = None,
        query_text: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        sort_by: Optional[str] = None,
        size: int = 100,
    ) -> List[Dict[str, Any]]:
        """Backward-compatible list API. Errors are raised, never mapped to empty hits."""
        result = await self.search_page(
            object_type=object_type, query_text=query_text, filters=filters,
            sort_by=sort_by, sort_order="asc", size=size,
        )
        if result.get("status") != "OK":
            raise ES_ERROR(result.get("error") or result.get("status"))
        return result["hits"]

    async def inventory(self) -> dict[str, Any]:
        """Return bounded inventory/freshness for existing mining indices only.

        This method is read-only and never creates indices or queries SAP/MES.
        A missing index means no indexed stream was found in this scope, not that
        the corresponding source contains no business records.
        """
        if not self._client or not ESSettings.is_enabled():
            return {"status": "ES_UNAVAILABLE", "indices": [], "index_count": 0}

        pattern = "mining_*,mes-sap-mining-*"
        try:
            raw_indices = await self._client.cat.indices(
                index=pattern,
                format="json",
                h="index,health,status,docs.count,store.size,creation.date.string",
                s="index",
            )
        except Exception as exc:
            logger.exception("Mining index inventory failed")
            return {"status": "ES_ERROR", "error": f"{type(exc).__name__}: {exc}", "indices": [], "index_count": 0}

        inventory: list[dict[str, Any]] = []
        control_indices: list[dict[str, Any]] = []
        discovered_objects: set[str] = set()
        scope_status_index = self._index_name_for_object_type("SCOPE_STATUS")
        for item in raw_indices or []:
            index_name = str(item.get("index") or "")
            if not index_name:
                continue
            if index_name == scope_status_index:
                # Report pipeline control metadata separately so it is visible without
                # inflating SAP business-object coverage or document counts.
                control_indices.append({
                    "index": index_name,
                    "index_kind": "pipeline_control",
                    "health": item.get("health"),
                    "status": item.get("status"),
                    "documents": int(item.get("docs.count") or 0),
                    "store_size": item.get("store.size"),
                    "created_at": item.get("creation.date.string"),
                    "metadata_status": "CONTROL_INDEX",
                })
                continue
            entry: dict[str, Any] = {
                "index": index_name,
                "health": item.get("health"),
                "status": item.get("status"),
                "documents": int(item.get("docs.count") or 0),
                "store_size": item.get("store.size"),
                "created_at": item.get("creation.date.string"),
                "metadata_status": "PENDING",
            }
            try:
                response = await self._client.search(
                    index=index_name,
                    body={
                        "size": 0,
                        "aggs": {
                            "latest_indexed_at": {"max": {"field": "indexed_at"}},
                            "latest_underscore_indexed_at": {"max": {"field": "_indexed_at"}},
                            "latest_indexed_at_utc": {"max": {"field": "_indexed_at_utc"}},
                            "source_objects": {"terms": {"field": "source_object.keyword", "size": 30}},
                            "source_clients": {"terms": {"field": "source_client.keyword", "size": 10}},
                            "underscore_source_objects": {"terms": {"field": "_source_object", "size": 30}},
                            "underscore_source_clients": {"terms": {"field": "_source_client", "size": 10}},
                        },
                    },
                )
                aggs = response.get("aggregations", {})
                latest_values = [
                    aggs.get(key, {}).get("value_as_string")
                    for key in (
                        "latest_indexed_at",
                        "latest_underscore_indexed_at",
                        "latest_indexed_at_utc",
                    )
                    if aggs.get(key, {}).get("value_as_string")
                ]
                objects = sorted({
                    str(bucket.get("key"))
                    for agg_name in ("source_objects", "underscore_source_objects")
                    for bucket in aggs.get(agg_name, {}).get("buckets", [])
                    if bucket.get("key")
                })
                clients = sorted({
                    str(bucket.get("key"))
                    for agg_name in ("source_clients", "underscore_source_clients")
                    for bucket in aggs.get(agg_name, {}).get("buckets", [])
                    if bucket.get("key")
                })
                discovered_objects.update(obj.upper() for obj in objects)
                # Preserve the full SAP object suffix (e.g. ZTB_PPDS_HISTORY).
                if index_name.startswith("mes-sap-mining-"):
                    suffix = index_name.removeprefix("mes-sap-mining-")
                elif index_name.startswith("mining_"):
                    suffix = index_name.removeprefix("mining_")
                else:
                    suffix = ""
                if suffix and suffix.upper() not in ("MINING", "SAP"):
                    discovered_objects.add(suffix.upper())
                entry.update({
                    "latest_indexed_at": max(latest_values) if latest_values else None,
                    "source_objects": objects,
                    "source_clients": clients,
                    "metadata_status": "VERIFIED" if objects or clients else "PARTIAL_METADATA",
                })
            except Exception as exc:
                entry.update({"metadata_status": "PARTIAL_METADATA", "metadata_error": f"{type(exc).__name__}: {exc}"})
            inventory.append(entry)

        priority_streams = {
            "RESB": "order component demand and need dates",
            "MARA": "material master and base unit",
            "MARC": "plant procurement and planning settings",
            "PLAF": "planned-order supply candidates for in-house materials",
            "MARD": "storage-location stock buckets",
            "MCHB": "batch stock buckets",
            "MSKU": "customer special stock",
            "MSLB": "vendor special stock",
            "EBAN": "purchase requisitions",
            "EKKO": "purchase order headers",
            "EKPO": "purchase order items",
            "EKKN": "PO account assignment to production-order allocation",
            "EKET": "purchase order schedule lines",
            "EKES": "supplier confirmations and inbound supply",
            "EKBE": "purchase order history / GR-IR movements",
            "MATDOC": "material-document lifecycle and reversals",
            "QALS": "inspection lots",
            "QAVE": "quality usage decisions",
            "QAMB": "QM-to-material-document links",
            "MAST": "material-to-BOM assignment",
            "STKO": "BOM header and validity",
            "STPO": "BOM component items",
            "STAS": "BOM alternative/item selection and status",
        }
        missing = [{"object_type": name, "purpose": purpose, "status": "NOT_FOUND_IN_INDEX_SCOPE"}
                   for name, purpose in priority_streams.items() if name not in discovered_objects]
        return {
            "status": "OK" if inventory else "NO_INDEX_IN_SCOPE",
            "index_pattern": pattern,
            "index_count": len(inventory),
            "all_index_count": len(inventory) + len(control_indices),
            "total_indexed_documents": sum(item["documents"] for item in inventory),
            "discovered_source_objects": sorted(discovered_objects),
            "indices": inventory,
            "control_index_count": len(control_indices),
            "control_index_documents": sum(item["documents"] for item in control_indices),
            "control_indices": control_indices,
            "priority_streams_missing_from_index": missing,
            "evidence_note": "Inventory describes Elasticsearch index coverage only. Missing index is not evidence of missing source records. indexed_at is ingestion time, not source-update time.",
            "activation_gate": "Only reviewed bounded read-only scopes routed through oracle_mes_read_only_query are active. The generic sap_mine_object tool remains fail-closed until its own scope registration and acceptance tests are complete; no SAP/MES source writes are enabled.",
        }

    async def scan_exists(self, object_type: str, scan_id: int) -> bool:
        """Check whether a specific scan ID exists; propagate ES failures."""
        if not self._client or not ESSettings.is_enabled():
            raise ES_UNAVAILABLE(object_type=object_type)
        idx = await self._resolve_index(object_type)
        resp = await self._client.search(index=idx, body={"query": {"term": {"_scan_id": scan_id}}, "size": 1})
        total = resp.get("hits", {}).get("total", 0)
        return (total.get("value", 0) if isinstance(total, dict) else total) > 0

    async def count(self, object_type: str | None = None, filters: Optional[Dict[str, Any]] = None) -> int:
        """Count documents; propagate ES failures instead of returning a false zero."""
        if not self._client or not ESSettings.is_enabled():
            raise ES_UNAVAILABLE(object_type=object_type)
        idx = await self._resolve_index(object_type)
        body = {"query": self._query_body(None, filters)}
        response = await self._client.count(index=idx, body=body)
        return int(response["count"])


class ES_UNAVAILABLE(Exception):
    """Elasticsearch connection or availability failure."""

    def __init__(self, cause: Exception | None = None, object_type: str | None = None):
        self.cause = cause
        self.object_type = object_type
        super().__init__(f"ES_UNAVAILABLE(object_type={object_type}): {cause or 'client unavailable'}")


class ES_ERROR(Exception):
    """Elasticsearch operation failed; do not treat it as an empty result."""


class NOT_FOUND_IN_INDEX_SCOPE(Exception):
    """The requested object has no matching index in the configured mining scope."""

    def __init__(self, object_type: str | None = None):
        self.object_type = object_type
        super().__init__(f"NOT_FOUND_IN_INDEX_SCOPE(object_type={object_type})")


# Mapping helpers — generate MappingConfig from known SAP object types.# ---------------------------------------------------------------------------
# Mapping helpers — generate MappingConfig from known SAP object types.
# ---------------------------------------------------------------------------

def _default_fields_for_object(object_type: str) -> List[MappingField]:
    """Return a default set of fields for common SAP objects."""
    by_name = {
        "T460A": [
            MappingField("MANDT", "keyword"), MappingField("WERKS", "keyword"), MappingField("SOBSL", "keyword"),
            MappingField("BESKZ", "keyword"), MappingField("SOBES", "keyword"), MappingField("DUMPS", "keyword"),
        ],
        "T460T": [
            MappingField("MANDT", "keyword"), MappingField("WERKS", "keyword"), MappingField("SOBSL", "keyword"),
            MappingField("SPRAS", "keyword"), MappingField("LTEXT", "text"),
        ],
        "AFPO": [
            *[MappingField(name, "keyword") for name in ("MANDT", "AUFNR", "POSNR", "MATNR", "DWERK", "MEINS", "ELIKZ", "VERID")],
            MappingField("PSMNG", "float"), MappingField("WEMNG", "float"),
            MappingField("_indexed_at", "date"),
        ],
        "MKAL": [
            MappingField("MANDT", "keyword"), MappingField("MATNR", "keyword"), MappingField("WERKS", "keyword"),
            MappingField("VERID", "keyword"), MappingField("ADATU", "keyword"), MappingField("BDATU", "keyword"),
            MappingField("BSTMI", "float"), MappingField("BSTMA", "float"),
            MappingField("STLAN", "keyword"), MappingField("STLAL", "keyword"), MappingField("_indexed_at", "date"),
        ],
        "MAST": [
            *[MappingField(name, "keyword") for name in ("MANDT", "MATNR", "WERKS", "STLAN", "STLNR", "STLAL")],
            MappingField("LOSVN", "float"), MappingField("LOSBS", "float"), MappingField("_indexed_at", "date"),
        ],
        "STKO": [
            *[MappingField(name, "keyword") for name in ("MANDT", "STLTY", "STLNR", "STLAL", "STKOZ", "DATUV", "AENNR", "LKENZ", "LOEKZ", "BMEIN", "STLST")],
            MappingField("BMENG", "float"), MappingField("_indexed_at", "date"),
        ],
        "STAS": [
            *[MappingField(name, "keyword") for name in ("MANDT", "STLTY", "STLNR", "STLAL", "STLKN", "STASZ", "DATUV", "AENNR", "LKENZ")],
            MappingField("_indexed_at", "date"),
        ],
        "STPO": [
            *[MappingField(name, "keyword") for name in ("MANDT", "STLTY", "STLNR", "STLKN", "STPOZ", "DATUV", "AENNR", "LKENZ", "IDNRK", "MEINS", "POSTP", "POSNR")],
            MappingField("MENGE", "float"), MappingField("_indexed_at", "date"),
        ],
        "AENR": [
            *[MappingField(name, "keyword") for name in ("MANDT", "AENNR", "AENST", "DATUV", "LVORM", "ERLED", "TEREL", "NACHT", "FLUSE", "AERNG", "RLKEY", "CCART")],
            MappingField("AETXT", "text"), MappingField("_indexed_at", "date"),
        ],
        "AEOI": [
            *[MappingField(name, "keyword") for name in ("MANDT", "AENNR", "AETYP", "OBJKT", "USOBJ", "CCVMS", "OBJDT", "OBJNM", "CCLCK", "AEOST", "REVLV")],
            MappingField("OITXT", "text"), MappingField("_indexed_at", "date"),
        ],
        "T415S": [
            *[MappingField(name, "keyword") for name in ("MANDT", "STLST", "KZBDP", "KZPAF", "KZKLF", "KZAPF", "KZAUF", "KZSME", "KZRVA", "KZAMS", "DLOCK", "AUPRF")],
            MappingField("_indexed_at", "date"),
        ],
        "T415T": [
            *[MappingField(name, "keyword") for name in ("MANDT", "SPRAS", "STLST")],
            MappingField("STTXT", "text"), MappingField("_indexed_at", "date"),
        ],
        "T419S": [
            *[MappingField(name, "keyword") for name in ("MANDT", "AENST", "AEFLG", "DTFLG", "DLOCK")],
            MappingField("_indexed_at", "date"),
        ],
        "T419T": [
            *[MappingField(name, "keyword") for name in ("MANDT", "SPRAS", "AENST")],
            MappingField("AESTX", "text"), MappingField("_indexed_at", "date"),
        ],
        "TCC01": [
            *[MappingField(name, "keyword") for name in ("AETYP", "AEOBJ", "CCMAT", "CCEQU", "PLNTY", "STLTY", "PVSTY", "CCDOK", "SWO_OBJTYP", "OBJACT", "AETYP_PARENT")],
            MappingField("_indexed_at", "date"),
        ],
        "MSKU": [
            MappingField("MANDT", "keyword"), MappingField("MATNR", "keyword"), MappingField("WERKS", "keyword"),
            MappingField("KUNNR", "keyword"), MappingField("CHARG", "keyword"), MappingField("SOBKZ", "keyword"),
            MappingField("LFGJA", "keyword"), MappingField("LFMON", "keyword"),
            *[MappingField(name, "float") for name in ("KULAB", "KUINS", "KUSPR")],
            MappingField("_indexed_at", "date"),
        ],
        "MSLB": [
            MappingField("MANDT", "keyword"), MappingField("MATNR", "keyword"), MappingField("WERKS", "keyword"),
            MappingField("LIFNR", "keyword"), MappingField("CHARG", "keyword"), MappingField("SOBKZ", "keyword"),
            MappingField("LFGJA", "keyword"), MappingField("LFMON", "keyword"),
            *[MappingField(name, "float") for name in ("LBLAB", "LBINS", "LBSPR")],
            MappingField("_indexed_at", "date"),
        ],
        "QPAC": [
            *[MappingField(name, "keyword") for name in ("MANDT", "WERKS", "KATALOGART", "AUSWAHLMGE", "CODEGRUPPE", "CODE", "VERSIONAM", "VERSIONCD", "GUELTIGAB", "BEWERTUNG", "FOLGEAKTI", "FEHLKLASSE", "GELOESCHT")],
            MappingField("MASSNAHME", "text"), MappingField("AUSWIRKUNG", "text"),
            MappingField("FKOSTEN", "float"), MappingField("QKENNZAHL", "integer"), MappingField("_indexed_at", "date"),
        ],
        "QPAM": [
            *[MappingField(name, "keyword") for name in ("MANDT", "WERKS", "KATALOGART", "AUSWAHLMGE", "KSP01", "VERWENDUNG", "STATUS", "DEFAULTCODEGR", "DEFAULTCODE")],
            MappingField("KTX01", "text"), MappingField("_indexed_at", "date"),
        ],
        "QPCT": [
            *[MappingField(name, "keyword") for name in ("MANDT", "KATALOGART", "CODEGRUPPE", "CODE", "SPRACHE", "VERSION", "GUELTIGAB", "INAKTIV", "GELOESCHT")],
            MappingField("KURZTEXT", "text"), MappingField("_indexed_at", "date"),
        ],
        "QPGT": [
            *[MappingField(name, "keyword") for name in ("MANDANT", "KATALOGART", "CODEGRUPPE", "SPRACHE", "INAKTIV")],
            MappingField("KURZTEXT", "text"), MappingField("_indexed_at", "date"),
        ],
        "TQ07": [
            *[MappingField(name, "keyword") for name in ("MANDT", "FOLGEAKTI", "QFOART", "FOLGEAKTI_EWM", "STATUS", "BASE_FOA_FOR_VH")],
            MappingField("_indexed_at", "date"),
        ],
        "AUFK": [
            MappingField("MANDT", "keyword"), MappingField("AUFNR", "keyword"), MappingField("AUART", "keyword"),
            MappingField("WERKS", "keyword"), MappingField("OBJNR", "keyword"), MappingField("ERDAT", "keyword"),
            MappingField("LOEKZ", "keyword"), MappingField("KTEXT", "text"), MappingField("KDAUF", "keyword"),
            MappingField("KDPOS", "keyword"),
        ],
        "MV_PP_ORDER": [
            MappingField("AUFNR", "keyword"), MappingField("OBJNR", "keyword"), MappingField("AUART", "keyword"),
            MappingField("ERDAT", "keyword"), MappingField("DISPO", "keyword"), MappingField("FEVOR", "keyword"),
            MappingField("GAMNG", "float"), MappingField("GMEIN", "keyword"), MappingField("ZZ_BA_ST", "keyword"),
            MappingField("GSTRP", "keyword"), MappingField("GLTRP", "keyword"), MappingField("GSTRS", "keyword"),
            MappingField("GLTRS", "keyword"), MappingField("AUFPL", "keyword"),
        ],
        "RESB": [
            MappingField("MANDT", "keyword"), MappingField("RSNUM", "keyword"), MappingField("RSPOS", "keyword"),
            MappingField("RSART", "keyword"), MappingField("AUFNR", "keyword"), MappingField("MATNR", "keyword"),
            MappingField("WERKS", "keyword"), MappingField("LGORT", "keyword"), MappingField("CHARG", "keyword"),
            MappingField("BDMNG", "float"), MappingField("ENMNG", "float"), MappingField("MEINS", "keyword"),
            MappingField("BDTER", "keyword"), MappingField("XLOEK", "keyword"), MappingField("KZEAR", "keyword"),
            MappingField("XFEHL", "keyword"), MappingField("EBELN", "keyword"), MappingField("EBELP", "keyword"),
            MappingField("BANFN", "keyword"), MappingField("BNFPO", "keyword"), MappingField("SOBKZ", "keyword"),
        ],
        "MSEG": [
            MappingField("MANDT", "keyword"),
            MappingField("MBLNR", "keyword"),
            MappingField("MJAHR", "integer"),
            MappingField("ZEILE", "integer"),
            MappingField("BWART", "keyword"),
            MappingField("CHARG", "keyword"),
            MappingField("MATNR", "text"),
            MappingField("WERKS", "keyword"),
            MappingField("LGORT", "keyword"),
            MappingField("MENGE", "float"),
            MappingField("MEINS", "keyword"),
        ],
        "PLAF": [
            MappingField("MANDT", "keyword"),
            MappingField("PLNUM", "keyword"),
            MappingField("MATNR", "keyword"),
            MappingField("PLWRK", "keyword"),
            MappingField("PWWRK", "keyword"),
            MappingField("GSMNG", "float"),
            MappingField("PSTTR", "keyword"),
            MappingField("PEDTR", "keyword"),
            MappingField("DISPO", "keyword"),
            MappingField("RSNUM", "keyword"),
        ],
        "T438T": [
            MappingField("MANDT", "keyword"),
            MappingField("SPRAS", "keyword"),
            MappingField("DISMM", "keyword"),
            MappingField("DIBEZ", "text"),
        ],
        "SCOPE_STATUS": [
            MappingField("_object_type", "keyword"), MappingField("source_object", "keyword"),
            MappingField("scope_id", "keyword"), MappingField("_scan_id", "long"),
            MappingField("scope_status", "keyword"), MappingField("rows_seen", "long"),
            MappingField("pages_completed", "long"), MappingField("source", "keyword"),
            MappingField("source_client", "keyword"), MappingField("plant", "keyword"),
            MappingField("order_no", "keyword"), MappingField("material_no", "keyword"),
            MappingField("date_from", "keyword"), MappingField("date_to", "keyword"),
            MappingField("storage_location", "keyword"), MappingField("batch", "keyword"),
            MappingField("schema_evidence_id", "keyword"), MappingField("_indexed_at", "date"),
        ],
        "MATDOC": [
            MappingField("MANDT", "keyword"), MappingField("KEY1", "keyword"), MappingField("KEY2", "keyword"),
            MappingField("KEY3", "keyword"), MappingField("KEY4", "keyword"), MappingField("KEY5", "keyword"),
            MappingField("KEY6", "keyword"), MappingField("MATNR", "keyword"), MappingField("WERKS", "keyword"),
            MappingField("LGORT", "keyword"), MappingField("CHARG", "keyword"), MappingField("BUDAT", "keyword"),
            MappingField("MBLNR", "keyword"), MappingField("MJAHR", "keyword"), MappingField("ZEILE", "keyword"),
            MappingField("LINE_ID", "keyword"), MappingField("PARENT_ID", "keyword"), MappingField("RECORD_TYPE", "keyword"),
            MappingField("BWART", "keyword"), MappingField("SHKZG", "keyword"), MappingField("MENGE", "float"),
            MappingField("STOCK_QTY", "float"), MappingField("MEINS", "keyword"), MappingField("SJAHR", "keyword"),
            MappingField("SMBLN", "keyword"), MappingField("SMBLP", "keyword"), MappingField("XSTOR", "keyword"),
            MappingField("CANCELLED", "keyword"), MappingField("CANCELLATION_TYPE", "keyword"),
            MappingField("REVERSAL_MOVEMENT", "keyword"), MappingField("INSMK", "keyword"), MappingField("BESTQ", "keyword"),
            MappingField("SOBKZ", "keyword"), MappingField("QINSPST", "keyword"), MappingField("EBELN", "keyword"),
            MappingField("EBELP", "keyword"), MappingField("AUFNR", "keyword"), MappingField("RSNUM", "keyword"),
            MappingField("RSPOS", "keyword"), MappingField("_indexed_at", "date"),
        ],
        "MCHB": [
            MappingField("MANDT", "keyword"), MappingField("MATNR", "keyword"), MappingField("WERKS", "keyword"),
            MappingField("LGORT", "keyword"), MappingField("CHARG", "keyword"), MappingField("CLABS", "float"),
            MappingField("CINSM", "float"), MappingField("CSPEM", "float"), MappingField("CUMLM", "float"),
            MappingField("CEINM", "float"), MappingField("CRETM", "float"), MappingField("LVORM", "keyword"),
            MappingField("_indexed_at", "date"),
        ],
        "QALS": [
            MappingField("MANDANT", "keyword"), MappingField("PRUEFLOS", "keyword"), MappingField("MATNR", "keyword"),
            MappingField("WERK", "keyword"), MappingField("CHARG", "keyword"), MappingField("ART", "keyword"),
            MappingField("AUFNR", "keyword"), MappingField("EBELN", "keyword"), MappingField("EBELP", "keyword"),
            MappingField("INSMK", "keyword"), MappingField("ERSTELDAT", "keyword"), MappingField("ENSTEHDAT", "keyword"),
            MappingField("_indexed_at", "date"),
        ],
        "QAVE": [
            MappingField("MANDANT", "keyword"), MappingField("PRUEFLOS", "keyword"),
            MappingField("KZART", "keyword"), MappingField("ZAEHLER", "keyword"), MappingField("VKATART", "keyword"), MappingField("VWERKS", "keyword"),
            MappingField("VAUSWAHLMG", "keyword"), MappingField("VCODEGRP", "keyword"), MappingField("VCODE", "keyword"),
            MappingField("VBEWERTUNG", "keyword"), MappingField("DBEWERTUNG", "keyword"), MappingField("VFOLGEAKTI", "keyword"),
            MappingField("VDATUM", "keyword"), MappingField("QFOL_UP_EXE", "keyword"),
            MappingField("_indexed_at", "date"),
        ],
        "QAMB": [
            MappingField("MANDANT", "keyword"), MappingField("PRUEFLOS", "keyword"), MappingField("ZAEHLER", "keyword"),
            MappingField("MBLNR", "keyword"), MappingField("MJAHR", "keyword"), MappingField("ZEILE", "keyword"),
            MappingField("CPUDT", "keyword"), MappingField("CPUTM", "keyword"), MappingField("TYP", "keyword"),
            MappingField("_indexed_at", "date"),
        ],
        "EBAN": [
            MappingField("MANDT", "keyword"), MappingField("BANFN", "keyword"), MappingField("BNFPO", "keyword"),
            MappingField("MATNR", "keyword"), MappingField("WERKS", "keyword"), MappingField("LGORT", "keyword"),
            MappingField("MENGE", "float"), MappingField("BSMNG", "float"), MappingField("MEINS", "keyword"),
            MappingField("BADAT", "keyword"), MappingField("LFDAT", "keyword"), MappingField("LOEKZ", "keyword"),
            MappingField("EBAKZ", "keyword"), MappingField("STATU", "keyword"), MappingField("FRGKZ", "keyword"),
            MappingField("FRGZU", "keyword"), MappingField("FRGST", "keyword"), MappingField("BANPR", "keyword"), MappingField("BLCKD", "keyword"),
            MappingField("EBELN", "keyword"), MappingField("EBELP", "keyword"), MappingField("_indexed_at", "date"),
        ],
        "EKPO": [
            MappingField("MANDT", "keyword"), MappingField("EBELN", "keyword"), MappingField("EBELP", "keyword"),
            MappingField("MATNR", "keyword"), MappingField("WERKS", "keyword"), MappingField("LGORT", "keyword"),
            MappingField("MENGE", "float"), MappingField("MEINS", "keyword"), MappingField("LOEKZ", "keyword"),
            MappingField("ELIKZ", "keyword"), MappingField("EREKZ", "keyword"), MappingField("WEPOS", "keyword"),
            MappingField("REPOS", "keyword"), MappingField("RETPO", "keyword"), MappingField("PSTYP", "keyword"),
            MappingField("BANFN", "keyword"), MappingField("BNFPO", "keyword"), MappingField("KNTTP", "keyword"),
            MappingField("INSMK", "keyword"), MappingField("_indexed_at", "date"),
        ],
        "EKKN": [
            MappingField("MANDT", "keyword"), MappingField("EBELN", "keyword"),
            MappingField("EBELP", "keyword"), MappingField("ZEKKN", "keyword"),
            MappingField("AUFNR", "keyword"), MappingField("PS_PSP_PNR", "keyword"),
            MappingField("KOSTL", "keyword"), MappingField("SAKTO", "keyword"),
            MappingField("MENGE", "float"), MappingField("VPROZ", "float"),
            MappingField("_indexed_at", "date"),
        ],
        "EKKO": [
            MappingField("MANDT", "keyword"), MappingField("EBELN", "keyword"), MappingField("BUKRS", "keyword"),
            MappingField("BSTYP", "keyword"), MappingField("BSART", "keyword"), MappingField("LOEKZ", "keyword"),
            MappingField("LIFNR", "keyword"), MappingField("BEDAT", "keyword"), MappingField("WAERS", "keyword"),
            MappingField("PROCSTAT", "keyword"), MappingField("FRGSX", "keyword"), MappingField("FRGKE", "keyword"),
            MappingField("FRGZU", "keyword"), MappingField("FRGGR", "keyword"), MappingField("FRGRL", "keyword"),
            MappingField("_indexed_at", "date"),
        ],
        "EKET": [
            MappingField("MANDT", "keyword"), MappingField("EBELN", "keyword"), MappingField("EBELP", "keyword"),
            MappingField("ETENR", "keyword"), MappingField("EINDT", "keyword"), MappingField("MENGE", "float"),
            MappingField("WEMNG", "float"), MappingField("GLMNG", "float"), MappingField("DABMG", "float"),
            MappingField("BANFN", "keyword"), MappingField("BNFPO", "keyword"), MappingField("CHARG", "keyword"),
            MappingField("ELDAT", "keyword"),
            MappingField("_indexed_at", "date"),
        ],
        "EKES": [
            MappingField("MANDT", "keyword"), MappingField("EBELN", "keyword"), MappingField("EBELP", "keyword"),
            MappingField("ETENS", "keyword"), MappingField("EBTYP", "keyword"), MappingField("EINDT", "keyword"),
            MappingField("MENGE", "float"), MappingField("DABMG", "float"), MappingField("ESTKZ", "keyword"),
            MappingField("_indexed_at", "date"),
        ],
        "EKBE": [
            MappingField("MANDT", "keyword"), MappingField("EBELN", "keyword"), MappingField("EBELP", "keyword"),
            MappingField("ZEKKN", "keyword"), MappingField("VGABE", "keyword"), MappingField("GJAHR", "keyword"),
            MappingField("BELNR", "keyword"), MappingField("BUZEI", "keyword"), MappingField("BUDAT", "keyword"),
            MappingField("BWART", "keyword"), MappingField("MENGE", "float"), MappingField("DMBTR", "float"),
            MappingField("SHKZG", "keyword"), MappingField("WRBTR", "float"), MappingField("WAERS", "keyword"),
            MappingField("LFBNR", "keyword"), MappingField("LFPOS", "keyword"), MappingField("LFGJA", "keyword"),
            MappingField("MATNR", "keyword"), MappingField("WERKS", "keyword"), MappingField("CHARG", "keyword"),
            MappingField("LFBJA", "keyword"), MappingField("STBLG", "keyword"),
            MappingField("STJAH", "keyword"), MappingField("AWTYP", "keyword"), MappingField("AWKEY", "keyword"),
            MappingField("_indexed_at", "date"),
        ],
        "MARM": [
            MappingField("MANDT", "keyword"), MappingField("MATNR", "keyword"), MappingField("MEINH", "keyword"),
            MappingField("UMREZ", "float"), MappingField("UMREN", "float"), MappingField("_indexed_at", "date"),
        ],
        "T006": [
            MappingField("MANDT", "keyword"), MappingField("MSEHI", "keyword"), MappingField("DIMID", "keyword"), MappingField("EXP10", "integer"),
            MappingField("ZAEHL", "integer"), MappingField("NENNR", "integer"), MappingField("ANDEC", "integer"),
            MappingField("_indexed_at", "date"),
        ],
    }
    return by_name.get(object_type.upper(), [])


def mapping_config_for_object(
    object_type: str,
    search_fields: Optional[Sequence[str]] = None,
) -> MappingConfig:
    """Build a MappingConfig for an SAP object type.

    Falls back to default field set if no explicit fields provided.
    """
    all_fields = _default_fields_for_object(object_type)
    if not all_fields and search_fields:
        all_fields = [MappingField(f, "text") for f in search_fields]
    elif not all_fields:
        # Generic fallback — store everything as text.
        all_fields = [MappingField("ALL", "text")]

    indexed_names = [f.name for f in all_fields]
    searchable = list(search_fields or indexed_names[:10])  # limit to first 10 fields.

    return MappingConfig(
        search_fields=searchable,
        fields=all_fields,
    )


def _is_search_field(name: str) -> bool:
    """Heuristic: is this a good field for full-text search?"""
    text_like = {"MATNR", "CHARG", "AWKEY", "BKTXT", "LTX", "TEXT1", "SRTX"}
    return name.upper() in text_like
