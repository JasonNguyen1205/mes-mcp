"""Query timeout policy for SAP S/4 DB-link queries.

SAP S/4 DB-link queries may need a longer explicit deadline because of remote
connection latency. Local MES queries retain the 60-minute ceiling. DUAL@S4
connectivity probes and SAP S/4 DB-link queries are capped at 3,960,000 ms
(66 minutes) to keep extended diagnostics bounded.

For explicitly authorized long-running SAP S/4 research: see Admin Rule on
long-running SAP/MES query execution (up to 3,600 seconds end-to-end).
"""
from __future__ import annotations

import re


DEFAULT_QUERY_TIMEOUT_MS = 30_000
MIN_QUERY_TIMEOUT_MS = 5_000
MAX_STANDARD_QUERY_TIMEOUT_MS = 3_600_000
MAX_SAP_DB_LINK_TIMEOUT_MS = 1_800_000
TRANSPORT_CLEANUP_MARGIN_SECONDS = 30
DUAL_S4_CAP_MS = 3_960_000

# Accept unquoted and quoted Oracle database-link identifiers.
_DUAL_S4_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bDUAL\s*@\s*(?:['\"]S4['\"]|S4\b)", re.IGNORECASE),
]


def validate_query_timeout_ms(sql: str, timeout_ms) -> int:
    """Validate *timeout_ms* against the policy ceiling for this query.

    Raises ``ValueError`` when *timeout_ms* is not an integer or falls outside
    the inclusive minimum and source-specific maximum. Returns the validated
    value on success so callers can pass it through unchanged.
    """
    if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int):
        raise ValueError("timeout_ms must be an integer")
    ceiling = max_query_timeout_ms(sql)
    if not MIN_QUERY_TIMEOUT_MS <= timeout_ms <= ceiling:
        raise ValueError(
            f"timeout_ms must be an integer in [{MIN_QUERY_TIMEOUT_MS}, {ceiling}] "
            "for this query source"
        )
    return timeout_ms


def is_dual_s4_query(sql: str) -> bool:
    """True when the statement targets DUAL on the @S4 DB link."""
    return any(pat.search(sql) for pat in _DUAL_S4_PATTERNS)

_SAP_S4_SOURCE = re.compile(
    r"\bSAPSR3\s*\.\s*[A-Z][A-Z0-9_$#]*\s*@\s*['\"]?S4['\"]?\b",
    re.IGNORECASE,
)


def is_sap_s4_db_link_query(sql: str) -> bool:
    """True when the statement targets a SAPSR3 object on @S4."""
    return _SAP_S4_SOURCE.search(sql) is not None


def max_query_timeout_ms(sql: str) -> int:
    """Return the timeout ceiling for the query source domain.

    DUAL@S4 probes are capped at 3,960,000 ms (66 minutes). SAP S/4 DB-link
    queries may use up to MAX_SAP_DB_LINK_TIMEOUT_MS (1,800,000 ms); all others
    default to the standard ceiling (3,600,000 ms).
    """
    if is_dual_s4_query(sql):
        return DUAL_S4_CAP_MS
    if is_sap_s4_db_link_query(sql):
        return MAX_SAP_DB_LINK_TIMEOUT_MS
    return MAX_STANDARD_QUERY_TIMEOUT_MS
