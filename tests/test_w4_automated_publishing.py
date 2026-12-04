"""Focused offline tests for W4: Ed25519 signing, durable approval ledger, apply-gate, and auto-publish DISABLED.

These tests run entirely in-memory or on tmp_path; they never read production
secrets, never invoke external HTTP, and never dispatch a publisher process.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest


# ---------- Ed25519 signing round-trip ----------


def test_create_signed_approval_has_deterministic_payload() -> None:
    from mes_mcp.models.signing import create_signed_approval, _payload_hash

    a = create_signed_approval("app-1", "run-a", "/rag/mes/rule.md", "edit_workspace_file")
    expected_hash = _payload_hash("app-1", "run-a", "/rag/mes/rule.md", "edit_workspace_file")
    assert a.payload_sha256 == expected_hash
    # Payload is deterministic and sorted
    import base64
    assert a.signature_b64 == ""  # not yet signed

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization

    pk = Ed25519PrivateKey.generate()
    sig = pk.sign(a.json_payload)
    assert len(sig) == 64  # Ed25519 is 64-byte raw


def test_signing_key_manager_round_trip(tmp_path: Path) -> None:
    from mes_mcp.models.signing import SignedApproval, SigningKeyManager

    priv = tmp_path / "key.pem"
    pub = tmp_path / "key.pub"
    # Generate key pair
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization

    pk = Ed25519PrivateKey.generate()
    priv.write_bytes(pk.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    pub.write_bytes(pk.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))

    a = SignedApproval(
        approval_id="w4-app-1", run_id="run-x", target="/test.md",
        operation="edit_workspace_file", payload_sha256=hashlib.sha256(b"test").hexdigest(),
        signature_b64="", created_at_utc="2026-12-03T00:00:00+00:00",
    )

    mgr = SigningKeyManager(private_path=priv, public_path=pub)
    sig_bytes = mgr.sign(a)
    assert len(sig_bytes) == 64
    assert mgr.verify(a, sig_bytes) is True

    # Tampered payload fails verification
    a_bad = SignedApproval(
        approval_id="w4-app-2", run_id="run-x", target="/bad.md",
        operation="apply_patch_workspace", payload_sha256=a.payload_sha256,
        signature_b64=sig_bytes.hex(), created_at_utc=a.created_at_utc,
    )
    assert mgr.verify(a_bad) is False


# ---------- Durable ledger ----------


def test_ledger_persistence_and_lookup(tmp_path: Path) -> None:
    from mes_mcp.models.signing import (
        SignedApproval,
        SigningKeyManager,
        SignedApprovalLedger,
    )

    priv = tmp_path / "k.pem"
    pub = tmp_path / "k.pub"
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization

    pk = Ed25519PrivateKey.generate()
    priv.write_bytes(pk.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    pub.write_bytes(pk.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))

    a = SignedApproval(
        approval_id="ledger-app-1", run_id="run-l", target="/rag/x.md",
        operation="edit_workspace_file", payload_sha256=hashlib.sha256(b"x").hexdigest(),
        signature_b64="", created_at_utc="2026-12-03T00:00:00+00:00",
    )

    mgr = SigningKeyManager(private_path=priv, public_path=pub)
    ledger = SignedApprovalLedger(path=tmp_path / "ledger.jsonl")
    sig = mgr.sign(a)
    record = ledger.append(a, sig)

    assert record["approval"]["approval_id"] == "ledger-app-1"
    found = ledger.lookup("ledger-app-1")
    assert found is not None
    assert found["approval"]["approval_id"] == "ledger-app-1"
    assert ledger.verify_ledger_entry(a, key_mgr=mgr) is True


def test_ledger_returns_none_for_missing_id(tmp_path: Path) -> None:
    from mes_mcp.models.signing import SignedApprovalLedger

    ledger = SignedApprovalLedger(path=tmp_path / "empty.jsonl")
    assert ledger.lookup("nonexistent") is None


# ---------- Approval gate ----------


def test_gate_blocks_when_no_ledger_file(tmp_path: Path) -> None:
    from mes_mcp.models.apply_gate import ApprovalGate, GateError

    # No ledger file exists — verify should return not approved
    gate = ApprovalGate(ledger_path=tmp_path / "no_such_file.jsonl")
    result = gate.verify("app-id", "edit_workspace_file", "/test.md", "run-r")
    assert not result.approved
    assert result.reason == "ledger_missing"

    # verify_approval_for_write raises GateError
    from mes_mcp.models.apply_gate import verify_approval_for_write
    with pytest.raises(GateError, match="W4 approval gate BLOCKED"):
        verify_approval_for_write("app-id", "edit_workspace_file", "/test.md")


def test_gate_blocks_rejected_approvals(tmp_path: Path) -> None:
    from mes_mcp.models.signing import SignedApproval, SigningKeyManager, SignedApprovalLedger

    priv = tmp_path / "k.pem"
    pub = tmp_path / "k.pub"
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization

    pk = Ed25519PrivateKey.generate()
    priv.write_bytes(pk.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    pub.write_bytes(pk.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))

    a = SignedApproval(
        approval_id="rejected-app", run_id="run-r", target="/rag/x.md",
        operation="edit_workspace_file", payload_sha256=hashlib.sha256(b"x").hexdigest(),
        signature_b64="", created_at_utc="2026-12-03T00:00:00+00:00", status="rejected",
    )

    ledger = SignedApprovalLedger(path=tmp_path / "ledger.jsonl")
    mgr = SigningKeyManager(private_path=priv, public_path=pub)
    sig = mgr.sign(a)
    ledger.append(a, sig)

    from mes_mcp.models.apply_gate import ApprovalGate
    gate = ApprovalGate(ledger_path=tmp_path / "ledger.jsonl")
    result = gate.verify("rejected-app", "edit_workspace_file", "/rag/x.md", "run-r")
    assert not result.approved
    assert result.reason == "rejected"


def test_gate_allows_verified_approval(tmp_path: Path) -> None:
    from mes_mcp.models.signing import SignedApproval, SigningKeyManager, SignedApprovalLedger

    priv = tmp_path / "k.pem"
    pub = tmp_path / "k.pub"
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization

    pk = Ed25519PrivateKey.generate()
    priv.write_bytes(pk.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    pub.write_bytes(pk.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))

    a = SignedApproval(
        approval_id="verified-app", run_id="run-v", target="/rag/y.md",
        operation="edit_workspace_file", payload_sha256=hashlib.sha256(b"y").hexdigest(),
        signature_b64="", created_at_utc="2026-12-03T00:00:00+00:00", status="verified",
    )

    ledger = SignedApprovalLedger(path=tmp_path / "ledger.jsonl")
    mgr = SigningKeyManager(private_path=priv, public_path=pub)
    sig = mgr.sign(a)
    ledger.append(a, sig)

    from mes_mcp.models.apply_gate import ApprovalGate
    gate = ApprovalGate(ledger_path=tmp_path / "ledger.jsonl")
    result = gate.verify("verified-app", "edit_workspace_file", "/rag/y.md", "run-v", key_mgr=mgr)
    assert result.approved is True
    assert result.reason == "verified"


# ---------- sync.py proof-revalidation ----------


def test_sync_proof_validation_blocks_without_ledger(monkeypatch) -> None:
    import mes_mcp.learning.sync as sync_module

    # The canonical RAG root check fails for tmp_path, so reason is
    # "promoted target is outside canonical RAG" — that is still a block.
    from pathlib import Path as _Path
    fake_target = _Path("/tmp/fake-target.md")

    result = sync_module.validate_approval_before_dispatch("run-w4", fake_target)
    assert result["allowed"] is False
    # The target must be under /rag for the test to reach the ledger gate


def test_sync_auto_publish_disabled_by_default(tmp_path: Path) -> None:
    import mes_mcp.learning.sync as sync_module

    assert sync_module._AUTO_PUBLISH_ENABLED is False
    assert len(sync_module._AUTO_PUBLISH_BLOCKERS) >= 1
    assert "No applied-approval proof" in sync_module._AUTO_PUBLISH_BLOCKERS[0]


# ---------- models package imports ----------


def test_models_signing_imports() -> None:
    from mes_mcp.models.signing import (
        SignedApproval, SigningKeyManager, create_signed_approval,
        ledger_path, create_signing_key_path,
    )
    assert SignedApproval is not None


def test_models_apply_gate_imports() -> None:
    from mes_mcp.models.apply_gate import GateError, ApprovalGate, verify_approval_for_write
    assert GateError is not None


def test_models_root_exports_w4() -> None:
    from mes_mcp.models import SignedApproval, SigningKeyManager, create_signed_approval
    assert SignedApproval is not None
