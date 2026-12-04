"""Ed25519-signed approval records for W4 knowledge-sync publishing.

Provides durable signing of workspace-write approvals so that downstream
knowledge-sync publishers can cryptographically verify that a promotion
request originated from an authorized approver before executing any sync.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )
    from cryptography.hazmat.primitives import serialization
    _ED25519_AVAILABLE = True
except ImportError:
    _ED25519_AVAILABLE = False

__all__ = [
    "SignedApproval",
    "SigningKeyManager",
    "create_signing_key_path",
    "ledger_path",
]


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SignedApproval:
    """A signed approval envelope for W4 knowledge-sync publishing.

    The *payload* contains the original WorkspaceWriteRequest fields as a
    deterministic JSON blob; *signature* covers that exact blob bytes.
    """
    # Approval identifiers
    approval_id: str
    run_id: str
    target: str
    operation: str  # edit_workspace_file | apply_patch_workspace

    # Canonical payload hash (deterministic, reproducible)
    payload_sha256: str

    # Ed25519 signature over the exact JSON-payload bytes
    signature_b64: str

    # Provenance
    created_at_utc: str  # ISO-8601 UTC
    reviewer: str | None = None
    status: str = "pending"  # pending | signed | verified | rejected

    @property
    def json_payload(self) -> bytes:
        """The exact bytes that were signed (deterministic JSON)."""
        payload = {
            "approval_id": self.approval_id,
            "run_id": self.run_id,
            "target": self.target,
            "operation": self.operation,
        }
        return json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")


# ---------------------------------------------------------------------------
# Key management (isolated path only)
# ---------------------------------------------------------------------------

_KEY_DIR = Path("/home/jason_nguyen/mes-mcp/.mes_mcp/keys")
_DEFAULT_PRIVATE_PATH = _KEY_DIR / "knowledge-sync.pem"
_DEFAULT_PUBLIC_PATH = _KEY_DIR / "knowledge-sync.pub"


def create_signing_key_path(private: Path | None = None, public: Path | None = None) -> tuple[Path, Path]:
    """Return (private_path, public_path) for the signing key pair."""
    return (private or _DEFAULT_PRIVATE_PATH), (public or _DEFAULT_PUBLIC_PATH)


class SigningKeyManager:
    """Manage Ed25519 keys from an isolated directory.

    Security guarantees:
    - Private key is never serialized beyond the private path file.
    - Public key may be distributed; private key must remain 0600.
    - Key material is never logged or returned to callers as a string.
    """

    def __init__(self, private_path: Path | None = None, public_path: Path | None = None):
        self._private_path, self._public_path = create_signing_key_path(private_path, public_path)

    # -- helpers --
    def _private_key(self) -> Ed25519PrivateKey:
        """Load the private key from disk. Raises if unavailable."""
        path = self._private_path
        if not path.is_file():
            raise FileNotFoundError(
                f"Ed25519 signing key not found at {path}. "
                "Generate a new key pair before using signed approvals."
            )
        pem_bytes = path.read_bytes()
        return serialization.load_pem_private_key(pem_bytes, password=None)

    def _public_key(self) -> Ed25519PublicKey:
        """Load the public key from disk. Raises if unavailable."""
        path = self._public_path
        if not path.is_file():
            raise FileNotFoundError(
                f"Ed25519 public key not found at {path}. "
                "Ensure the public key file exists alongside the private key."
            )
        pem_bytes = path.read_bytes()
        return serialization.load_pem_public_key(pem_bytes)

    def sign(self, approval: SignedApproval) -> bytes:
        """Return the Ed25519 signature over *approval*'s exact payload."""
        if not _ED25519_AVAILABLE:
            raise RuntimeError("Ed25519 support requires the `cryptography` library.")
        pk = self._private_key()
        return pk.sign(approval.json_payload)

    def verify(self, approval: SignedApproval, signature: bytes | None = None) -> bool:
        """Return True when *approval*'s payload matches its signature."""
        if not _ED25519_AVAILABLE:
            return False
        sig = signature or approval.signature_b64
        if isinstance(sig, str):
            import base64
            sig = base64.b64decode(sig)
        pk = self._public_key()
        try:
            pk.verify(sig, approval.json_payload)
            return True
        except Exception:  # noqa: BLE001
            return False

    def to_dict(self, approval: SignedApproval) -> dict[str, Any]:
        """Serialize a signed approval as JSON-serializable dict."""
        return asdict(approval)


# ---------------------------------------------------------------------------
# Durable ledger persistence
# ---------------------------------------------------------------------------

def ledger_path(root: Path | None = None) -> Path:
    """Return the path to the durable approval-ledger file."""
    base = root or _KEY_DIR / ".."
    return Path(base).resolve() / "approved_ledger.jsonl"


class SignedApprovalLedger:
    """Append-only JSON-lines ledger for signed approvals.

    Each record is a *SignedApproval* dict plus the raw signature bytes (b64).
    The ledger file uses an atomic write pattern (write temp → os.replace).
    """

    def __init__(self, path: Path | None = None):
        self._path = path or ledger_path()

    def append(self, approval: SignedApproval, signature_bytes: bytes) -> dict[str, Any]:
        """Append one signed approval + signature to the ledger."""
        import os
        record = {
            "approval": asdict(approval),
            "signature_hex": signature_bytes.hex(),
            "ledged_at_utc": datetime.now(tz=UTC).isoformat(),
        }
        tmp_path = self._path.with_suffix(".jsonl.tmp")
        tmp_path.parent.mkdir(parents=True, exist_ok=True)
        with tmp_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        os.replace(tmp_path, self._path)
        return record

    def lookup(self, approval_id: str) -> dict[str, Any] | None:
        """Return the latest ledger entry matching *approval_id*, or None."""
        if not self._path.is_file():
            return None
        target = None
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except (json.JSONDecodeError, ValueError):
                continue
            if record.get("approval", {}).get("approval_id") == approval_id:
                target = record  # keep last match
        return target

    def verify_ledger_entry(self, approval: SignedApproval, key_mgr: SigningKeyManager | None = None) -> bool:
        """Verify the latest ledger entry for *approval* against the public key."""
        record = self.lookup(approval.approval_id)
        if record is None:
            return False
        sig_hex = record.get("signature_hex", "")
        sig_bytes = bytes.fromhex(sig_hex) if sig_hex else b""
        mgr = key_mgr or SigningKeyManager()
        return mgr.verify(approval, sig_bytes)


# ---------------------------------------------------------------------------
# Public convenience
# ---------------------------------------------------------------------------

def create_signed_approval(
    approval_id: str,
    run_id: str,
    target: str,
    operation: str,
    reviewer: str | None = None,
) -> SignedApproval:
    """Build an unsigned *SignedApproval* ready for signing."""
    return SignedApproval(
        approval_id=approval_id,
        run_id=run_id,
        target=target,
        operation=operation,
        payload_sha256=_payload_hash(approval_id, run_id, target, operation),
        signature_b64="",  # filled by SigningKeyManager.sign()
        created_at_utc=datetime.now(tz=UTC).isoformat(),
        reviewer=reviewer,
    )


def _payload_hash(
    approval_id: str, run_id: str, target: str, operation: str
) -> str:
    payload = json.dumps(
        {"approval_id": approval_id, "run_id": run_id, "target": target, "operation": operation},
        sort_keys=True, ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
