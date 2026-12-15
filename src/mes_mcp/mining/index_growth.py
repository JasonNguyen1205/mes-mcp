from __future__ import annotations

import ipaddress
import json
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STATS_PATH = "/_stats/docs,store?level=indices"
DEFAULT_TIMEOUT_SECONDS = 20
DEFAULT_OUTPUT_PATH = (
    Path(__file__).resolve().parents[3]
    / "docs"
    / "operations"
    / "evidence"
    / "elasticsearch-index-growth-hourly.jsonl"
)


def _non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"Expected a non-negative integer for {field}")
    return value


def build_sample(
    payload: dict[str, Any],
    *,
    captured_at: datetime | None = None,
    hostname: str | None = None,
) -> dict[str, Any]:
    indices = payload.get("indices")
    if not isinstance(indices, dict) or not indices:
        raise ValueError("Elasticsearch stats response has no indices")

    aggregate = payload.get("_all", {}).get("primaries", {})
    aggregate_docs = _non_negative_int(
        aggregate.get("docs", {}).get("count"), "_all.primaries.docs.count"
    )
    aggregate_store = _non_negative_int(
        aggregate.get("store", {}).get("size_in_bytes"),
        "_all.primaries.store.size_in_bytes",
    )

    rows: list[dict[str, Any]] = []
    for name, values in sorted(indices.items()):
        if not isinstance(name, str) or not isinstance(values, dict):
            raise ValueError("Malformed index entry in Elasticsearch stats response")
        primary = values.get("primaries", {})
        total = values.get("total", {})
        rows.append(
            {
                "index": name,
                "primary_docs": _non_negative_int(
                    primary.get("docs", {}).get("count"), f"{name}.primary_docs"
                ),
                "primary_store_bytes": _non_negative_int(
                    primary.get("store", {}).get("size_in_bytes"),
                    f"{name}.primary_store_bytes",
                ),
                "total_docs": _non_negative_int(
                    total.get("docs", {}).get("count"), f"{name}.total_docs"
                ),
                "total_store_bytes": _non_negative_int(
                    total.get("store", {}).get("size_in_bytes"),
                    f"{name}.total_store_bytes",
                ),
            }
        )

    timestamp = captured_at or datetime.now(timezone.utc).astimezone()
    if timestamp.tzinfo is None:
        raise ValueError("captured_at must be timezone-aware")

    return {
        "captured_at": timestamp.isoformat(),
        "device": hostname or socket.gethostname(),
        "http_method": "GET",
        "endpoint": STATS_PATH,
        "read_only": True,
        "aggregate_primary_docs": aggregate_docs,
        "aggregate_primary_store_bytes": aggregate_store,
        "index_count": len(rows),
        "indices": rows,
    }


def fetch_stats(es_url: str, timeout: int = DEFAULT_TIMEOUT_SECONDS) -> dict[str, Any]:
    parsed = urllib.parse.urlsplit(es_url)
    try:
        is_loopback = ipaddress.ip_address(parsed.hostname or "").is_loopback
    except ValueError:
        is_loopback = False
    if (
        parsed.scheme != "http"
        or not is_loopback
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("ES_URL must be a plain HTTP numeric loopback URL without credentials")

    url = es_url.rstrip("/") + STATS_PATH
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json"},
        method="GET",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(f"Elasticsearch stats request returned HTTP {response.status}")
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Elasticsearch stats request returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Elasticsearch stats endpoint is unavailable: {exc.reason}") from exc

    if not isinstance(payload, dict):
        raise ValueError("Elasticsearch stats response must be a JSON object")
    return payload


def append_sample(
    output_path: Path,
    sample: dict[str, Any],
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(sample, ensure_ascii=True, separators=(",", ":")) + "\n"
    descriptor = os.open(output_path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(descriptor, "a", encoding="utf-8") as stream:
            stream.write(line)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        raise


def collect(
    *,
    es_url: str,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    payload = fetch_stats(es_url, timeout=timeout)
    sample = build_sample(payload)
    append_sample(output_path, sample)
    return sample


def main() -> int:
    es_url = os.environ.get("ES_URL", "http://127.0.0.1:9200")
    output_path = Path(os.environ.get("ES_GROWTH_OUTPUT", str(DEFAULT_OUTPUT_PATH)))
    try:
        sample = collect(es_url=es_url, output_path=output_path)
    except Exception as exc:
        print(f"ERROR: Elasticsearch growth collection failed: {exc}", flush=True)
        return 1

    print(
        "COLLECTED "
        f"captured_at={sample['captured_at']} "
        f"indices={sample['index_count']} "
        f"primary_docs={sample['aggregate_primary_docs']} "
        f"primary_store_bytes={sample['aggregate_primary_store_bytes']} "
        f"output={output_path}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
