"""Error classification, retry strategy, and idempotent recovery.

Classifies MCP tool-call errors into typed categories with specific retry
strategies. Supports exponential backoff, max-retry limits, and idempotent
re-execution where the operation is safe to re-run.
"""

from __future__ import annotations

import enum
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone


# ---------------------------------------------------------------------------
# Error classification
# ---------------------------------------------------------------------------

class ErrorCategory(str, enum.Enum):
    """Broad error category."""
    VALIDATION = "validation"         # schema/input validation failure (no retry)
    TIMEOUT = "timeout"               # call or query timeout
    CONNECTION = "connection"          # Oracle/MCP connection lost
    RESOURCE = "resource"             # pool exhausted, OOM
    PERMISSION = "permission"         # access denied
    PARTIAL = "partial_result"        # some results returned, may need retry
    TRANSIENT = "transient"           # network glitch, 5xx equivalent
    GUARDRAIL = "guardrail"          # guardrail violation (no retry)
    INCOMPATIBLE = "incompatible"     # tool not available in this session
    UNKNOWN = "unknown"


class RetryPolicy(str, enum.Enum):
    """Whether and how to retry."""
    NO_RETRY = "no_retry"
    IMMEDIATE = "immediate"
    EXPONENTIAL_BACKOFF = "exponential_backoff"
    JITTERED_BACKOFF = "jittered_backoff"


# ---------------------------------------------------------------------------
# Typed error model
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class ClassifiedError:
    """A classified MCP tool-call error."""
    category: ErrorCategory
    message: str
    original_exception: str | None = None
    retry_policy: RetryPolicy = RetryPolicy.NO_RETRY
    max_retries: int = 0
    base_delay_ms: int = 100
    timeout_ms: int = 30_000
    source_table: str | None = None
    tool_name: str | None = None
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def as_dict(self) -> dict:
        return {
            "category": self.category.value,
            "message": self.message,
            "original_exception": self.original_exception,
            "retry_policy": self.retry_policy.value,
            "max_retries": self.max_retries,
            "base_delay_ms": self.base_delay_ms,
            "timeout_ms": self.timeout_ms,
            "source_table": self.source_table,
            "tool_name": self.tool_name,
        }


def classify_error(exc: Exception, tool_name: str | None = None) -> ClassifiedError:
    """Classify a Python exception into a typed MCP error."""
    exc_type = type(exc).__name__

    # Validation errors — never retry
    if exc_type in ("ValueError", "TypeError", "AssertionError") or \
       any(keyword in str(exc).lower() for keyword in (
           "validation", "invalid input", "missing required",
           "must be", "not allowed", "forbidden tool"
       )):
        return ClassifiedError(
            category=ErrorCategory.VALIDATION,
            message=str(exc),
            original_exception=exc_type,
            retry_policy=RetryPolicy.NO_RETRY,
            max_retries=0,
            tool_name=tool_name,
        )

    # Guardrail violations — never retry
    if "guardrail" in str(exc).lower() or "forbidden tool" in str(exc).lower():
        return ClassifiedError(
            category=ErrorCategory.GUARDRAIL,
            message=str(exc),
            original_exception=exc_type,
            retry_policy=RetryPolicy.NO_RETRY,
            max_retries=0,
            tool_name=tool_name,
        )

    # Timeout
    if "timeout" in str(exc).lower() or exc_type in ("TimeoutError", "ConnectTimeout"):
        return ClassifiedError(
            category=ErrorCategory.TIMEOUT,
            message=str(exc),
            original_exception=exc_type,
            retry_policy=RetryPolicy.EXPONENTIAL_BACKOFF,
            max_retries=3,
            base_delay_ms=200,
            timeout_ms=60_000,
        )

    # Connection errors
    if "connection" in str(exc).lower() or exc_type in ("ConnectionError", "OSError"):
        return ClassifiedError(
            category=ErrorCategory.CONNECTION,
            message=str(exc),
            original_exception=exc_type,
            retry_policy=RetryPolicy.JITTERED_BACKOFF,
            max_retries=3,
            base_delay_ms=500,
        )

    # Resource exhaustion
    if "pool" in str(exc).lower() or "exhaust" in str(exc).lower() or \
       exc_type in ("MemoryError", "ResourceExhausted"):
        return ClassifiedError(
            category=ErrorCategory.RESOURCE,
            message=str(exc),
            original_exception=exc_type,
            retry_policy=RetryPolicy.EXPONENTIAL_BACKOFF,
            max_retries=2,
            base_delay_ms=1000,
        )

    # Permission / access denied
    if "permission" in str(exc).lower() or "denied" in str(exc).lower() or \
       exc_type in ("PermissionError", "Unauthorized", "ORA-01031"):
        return ClassifiedError(
            category=ErrorCategory.PERMISSION,
            message=str(exc),
            original_exception=exc_type,
            retry_policy=RetryPolicy.NO_RETRY,
            max_retries=0,
        )

    # Oracle-specific — check for known ORA codes via string matching
    if "ora-" in str(exc).lower():
        if "timed out" in str(exc).lower() or "snapshot too old" in str(exc).lower():
            return ClassifiedError(
                category=ErrorCategory.TIMEOUT,
                message=str(exc),
                original_exception=exc_type,
                retry_policy=RetryPolicy.EXPONENTIAL_BACKOFF,
                max_retries=2,
                base_delay_ms=300,
            )
        if "no data found" in str(exc).lower():
            return ClassifiedError(
                category=ErrorCategory.PARTIAL,
                message=str(exc),
                original_exception=exc_type,
                retry_policy=RetryPolicy.NO_RETRY,
                max_retries=0,
            )

    # Default — unknown
    return ClassifiedError(
        category=ErrorCategory.UNKNOWN,
        message=f"Unclassified error: {str(exc)}",
        original_exception=exc_type,
        retry_policy=RetryPolicy.IMMEDIATE,
        max_retries=1,
        tool_name=tool_name,
    )


# ---------------------------------------------------------------------------
# Retry helper
# ---------------------------------------------------------------------------

def compute_delay_ms(retry_index: int, base_delay_ms: int, jittered: bool = False) -> float:
    """Compute delay in milliseconds for a given retry attempt."""
    import random
    if jittered:
        exponential = base_delay_ms * (2 ** min(retry_index, 5))
        jitter = random.uniform(0, exponential * 0.25)
        return exponential + jitter
    return base_delay_ms * (2 ** min(retry_index, 7))


@dataclass(frozen=True, slots=True)
class RetryContext:
    """Tracks retry state for a single tool call chain."""
    tool_name: str
    max_retries: int
    attempts: int = 0
    last_error: ClassifiedError | None = None
    total_delay_ms: float = 0.0

    @property
    def can_retry(self) -> bool:
        if self.last_error is None:
            return False
        return self.attempts < self.max_retries and \
               self.last_error.retry_policy != RetryPolicy.NO_RETRY

    @property
    def next_delay_ms(self) -> float:
        import random
        if self.last_error is None or self.can_retry is False:
            return 0.0
        jittered = (self.last_error.retry_policy == RetryPolicy.JITTERED_BACKOFF)
        delay = compute_delay_ms(
            self.attempts, self.last_error.base_delay_ms, jittered
        )
        return delay

    def record_result(self, success: bool, error: ClassifiedError | None = None):
        """Record a result and advance retry state."""
        self.attempts += 1
        if not success:
            self.last_error = error or ClassifiedError(
                category=ErrorCategory.UNKNOWN, message="No error provided"
            )
        # Update accumulated delay
        self.total_delay_ms += (self.next_delay_ms if not success else 0)


# ---------------------------------------------------------------------------
# Idempotent execution helper
# ---------------------------------------------------------------------------

def is_idempotent_error(error: ClassifiedError) -> bool:
    """Determine if the error allows safe re-execution without side effects.

    An idempotent retry is safe when re-running the same call produces
    an equivalent result (or no result if nothing was produced).
    """
    safe_categories = frozenset((
        ErrorCategory.TIMEOUT, ErrorCategory.CONNECTION,
        ErrorCategory.RESOURCE, ErrorCategory.TRANSIENT,
    ))
    return error.category in safe_categories


def build_recovery_plan(error: ClassifiedError) -> dict[str, Any]:
    """Build a recovery plan for the given classified error."""
    plans = {
        ErrorCategory.VALIDATION: {"action": "fix_input", "description": "Correct input parameters"},
        ErrorCategory.GUARDRAIL: {"action": "reroute", "description": "Use alternative tool path through guardrail-compliant channel"},
        ErrorCategory.TIMEOUT: {"action": "retry_with_timeout", "description": "Retry with expanded timeout"},
        ErrorCategory.CONNECTION: {"action": "retry_with_backoff", "description": "Retry with jittered exponential backoff"},
        ErrorCategory.RESOURCE: {"action": "reduce_scope", "description": "Reduce batch size or row limits"},
        ErrorCategory.PERMISSION: {"action": "escalate", "description": "Requires permissions review; no auto-retry"},
        ErrorCategory.PARTIAL: {"action": "inspect_partial", "description": "Inspect what was returned and decide next step"},
        ErrorCategory.INCOMPATIBLE: {"action": "fallback", "description": "Use alternative tool with equivalent capability"},
        ErrorCategory.UNKNOWN: {"action": "retry_once", "description": "Single immediate retry; escalate if fails again"},
    }
    plan = plans.get(error.category, {"action": "inspect_manually", "description": "Manual inspection required"})
    return {**plan, "category": error.category.value, "original_message": error.message}
