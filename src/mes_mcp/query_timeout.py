"""Timeout policy for bounded unified MES/SAP read-only queries.

SAP S/4 DB-link queries may need a longer explicit deadline because of remote
connection latency. Local MES queries and DUAL connectivity probes retain the
60-minute ceiling.
"""
from __future__ import annotations

import re

MIN_QUERY_TIMEOUT_MS = 5_000
DEFAULT_QUERY_TIMEOUT_MS = 3_600_000
MAX_STANDARD_QUERY_TIMEOUT_MS = 3_600_000
MAX_SAP_DB_LINK_TIMEOUT_MS = 3_600_000
TRANSPORT_CLEANUP_MARGIN_SECONDS = 30

_SAP_S4_SOURCE = re.compile(
    r"\bSAPSR3\s*\.\s*[A-Z][A-Z0-9_$#]*\s*@\s*\"?S4\"?\b",
    re.IGNORECASE,
)


def is_sap_s4_db_link_query(sql: str) -> bool:
    """True only when the statement references a schema-qualified SAPSR3 object @S4."""
    return bool(_SAP_S4_SOURCE.search(sql))


def max_query_timeout_ms(sql: str) -> int:
    """Return the timeout ceiling for the query source domain."""
    return MAX_SAP_DB_LINK_TIMEOUT_MS if is_sap_s4_db_link_query(sql) else MAX_STANDARD_QUERY_TIMEOUT_MS


def validate_query_timeout_ms(sql: str, timeout_ms: int) -> int:
    """Validate an explicit query timeout and return it unchanged."""
    if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int):
        raise ValueError("timeout_ms must be an integer")
    ceiling = max_query_timeout_ms(sql)
    if not MIN_QUERY_TIMEOUT_MS <= timeout_ms <= ceiling:
        raise ValueError(
            f"timeout_ms must be an integer in [{MIN_QUERY_TIMEOUT_MS}, {ceiling}] "
            "for this query source"
        )
    return timeout_ms
