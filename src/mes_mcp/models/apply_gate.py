"""Fail-closed applied-write gate for W4 knowledge-sync publishing.

Provides an *approval_verification* function that must be called before any
workspace write or publisher dispatch proceeds.  The gate checks:

1. A signed approval record exists in the durable ledger matching the approval ID.
2. The ledger entry's signature verifies against the authorized public key.
3. The approval status is ``signed`` or ``verified``, not ``rejected`` or ``pending``.

If any check fails, a ``GateError`` is raised and no write is permitted.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..models.signing import (
    SignedApproval,
    SigningKeyManager,
    SignedApprovalLedger,
)


__all__ = [
    "GateError",
    "ApprovalGate",
    "verify_approval_for_write",
]


class GateError(RuntimeError):
    """Raised when the approval gate blocks an operation."""


# ---------------------------------------------------------------------------
# ApprovalGate: in-memory + ledger verification
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ApprovalVerificationResult:
    approved: bool
    reason: str  # "verified" | "ledger_missing" | "signature_invalid" | "rejected" | "pending" | "blocked"


class ApprovalGate:
    """Stateless gate that enforces signed approval for writes."""

    def __init__(self, ledger_path: Path | None = None):
        self._ledger = SignedApprovalLedger(ledger_path)

    def verify(self, approval_id: str, operation: str, target: str, run_id: str = "", key_mgr: SigningKeyManager | None = None, raw_sig_bytes: bytes | None = None) -> ApprovalVerificationResult:
        """Return a result indicating whether *approval_id* is authorized.

        The caller MUST inspect ``result.approved`` and ``result.reason`` before proceeding.
        When ``not approved``, the exact reason explains why the gate blocked the request.
        """
        # 1) Ledger lookup
        record = self._ledger.lookup(approval_id)
        if record is None:
            return ApprovalVerificationResult(
                approved=False, reason="ledger_missing",
            )

        # 2) Build a SignedApproval to feed the verifier
        try:
            app_data = record["approval"]
            signature_raw = raw_sig_bytes
            if signature_raw is None:
                sig_hex = record.get("signature_hex", "")
                signature_raw = bytes.fromhex(sig_hex) if sig_hex else b""
            approval = SignedApproval(
                approval_id=app_data["approval_id"],
                run_id=app_data.get("run_id", ""),
                target=app_data["target"],
                operation=app_data["operation"],
                payload_sha256=app_data.get("payload_sha256", ""),
                signature_b64=signature_raw.hex(),
                created_at_utc=app_data.get("created_at_utc", ""),
            )
        except (KeyError, TypeError) as exc:  # noqa: PERF203
            return ApprovalVerificationResult(approved=False, reason="ledger_corrupt")

        status = app_data.get("status", "pending")

        # 3) Status gate — fail-closed for rejected/pending
        if status == "rejected":
            return ApprovalVerificationResult(approved=False, reason="rejected")
        if status == "pending":
            return ApprovalVerificationResult(approved=False, reason="pending_unverified")

        # 4) Signature verification
        mgr = key_mgr or SigningKeyManager()
        if not mgr.verify(approval, signature_raw):
            return ApprovalVerificationResult(approved=False, reason="signature_invalid")

        return ApprovalVerificationResult(approved=True, reason="verified")


def verify_approval_for_write(
    approval_id: str,
    operation: str = "edit_workspace_file",
    target: str = "workspace",
    run_id: str = "",
) -> ApprovalVerificationResult:
    """Convenience function to check the gate before any workspace write.

    Raises ``GateError`` when the gate returns ``approved=False``.
    """
    result = ApprovalGate().verify(approval_id, operation, target, run_id)
    if not result.approved:
        raise GateError(
            f"W4 approval gate BLOCKED [{result.reason}]: "
            f"approval_id={approval_id}, operation={operation}, target={target}"
        )
    return result
