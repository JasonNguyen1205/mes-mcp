"""Durable event-store backed by SQLite.

Stores RunnerEvents and chain metadata so chains can be replayed from any rung,
resumed after interruption or cancelled safely.
"""
from __future__ import annotations
import json
import time
import sqlite3
import os
import enum as _enum
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(os.getenv(
    "MES_MCP_RUNNER_DB_PATH",
    str(Path.home() / ".local" / "share" / "mes-mcp" / "runner_events.sqlite3"),
))


class RunnerStoreConflict(ValueError):
    pass


def _default_path() -> Path:
    return DEFAULT_DB_PATH


def _json_encode(value):
    """Deterministic JSON encoding for hashes and payloads."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


class DurableEventStore:
    """SQLite-backed store for RunnerEvents and chain state."""

    def __init__(self, db_path=None, *, ephemeral=False):
        import tempfile as tfp
        self._tmpdir = (
            tfp.TemporaryDirectory(prefix="mes-mcp-runner-events-")
            if ephemeral and db_path is None else None
        )
        self.db_path = (
            Path(db_path)
            if db_path
            else (Path(self._tmpdir.name) / "runner_events.sqlite3" if self._tmpdir else DEFAULT_DB_PATH)
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with closing(self._conn()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS chains (
                    chain_id TEXT PRIMARY KEY, label TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at REAL NOT NULL, updated_at REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS events (
                    event_id TEXT PRIMARY KEY, chain_id TEXT REFERENCES chains(chain_id),
                    parent_id TEXT, label TEXT NOT NULL, worker TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending', request_json TEXT,
                    started_at TEXT, completed_at TEXT, result_summary_json TEXT,
                    error TEXT, child_ids_json TEXT,
                    sequence_no INTEGER, retry_config_json TEXT NOT NULL DEFAULT '{}',
                    lease_owner TEXT, lease_token INTEGER NOT NULL DEFAULT 0,
                    lease_expires_at REAL);
                CREATE INDEX IF NOT EXISTS ix_events_chain ON events(chain_id);
                CREATE INDEX IF NOT EXISTS ix_events_parent ON events(parent_id);""")
            self._migrate_schema(db)
        try:
            os.chmod(self.db_path, 0o600)
        except OSError:
            pass

    @staticmethod
    def _migrate_schema(db):
        """Additive, restart-safe schema migration for existing runner databases."""
        columns = {row[1] for row in db.execute("PRAGMA table_info(events)")}
        additions = {
            "sequence_no": "INTEGER",
            "retry_config_json": "TEXT NOT NULL DEFAULT '{}'",
            "lease_owner": "TEXT",
            "lease_token": "INTEGER NOT NULL DEFAULT 0",
            "lease_expires_at": "REAL",
        }
        for name, declaration in additions.items():
            if name not in columns:
                db.execute(f"ALTER TABLE events ADD COLUMN {name} {declaration}")
        # Preserve legacy insertion order using SQLite rowid as the migration source.
        db.execute("""
            UPDATE events SET sequence_no = (
                SELECT COUNT(*) - 1 FROM events earlier
                WHERE earlier.chain_id = events.chain_id AND earlier.rowid <= events.rowid
            ) WHERE sequence_no IS NULL
        """)
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_events_chain_sequence ON events(chain_id, sequence_no)")
        db.execute("CREATE INDEX IF NOT EXISTS ix_events_lease ON events(status, lease_expires_at)")

    # ---- chain CRUD ----

    def create_chain(self, label):
        import uuid
        now = time.time()
        cid = uuid.uuid4().hex
        with closing(self._conn()) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO chains(chain_id,label,status,created_at,updated_at) VALUES(?,?,?,?,?)",
                (cid, label, "pending", now, now),
            )
            db.commit()
        return {"chain_id": cid, "label": label, "status": "pending"}

    def get_chain_events(self, chain_id):
        with closing(self._conn()) as db:
            rows = db.execute(
                "SELECT * FROM events WHERE chain_id=? ORDER BY sequence_no, rowid", (chain_id,),
            ).fetchall()
        return [self._row2d(r) for r in rows]

    def get_chain_status(self, chain_id):
        with closing(self._conn()) as db:
            row = db.execute("SELECT * FROM chains WHERE chain_id=?", (chain_id,)).fetchone()
        return dict(row) if row else None

    def get_chain_label(self, chain_id):
        try:
            return self.get_chain_status(chain_id)["label"]
        except (KeyError, TypeError):
            return chain_id

    def update_chain_status(self, chain_id, status):
        with closing(self._conn()) as db:
            now = time.time()
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE chains SET status=?, updated_at=? WHERE chain_id=?", (status, now, chain_id)
            )
            changed = db.total_changes > 0
            db.commit()
            return changed

    # ---- event CRUD ----

    def insert_event(self, event):
        """Insert once; exact duplicate delivery is a no-op, conflicting reuse is rejected."""
        d = event.to_dict()
        sv = d["status"].value if isinstance(d["status"], _enum.Enum) else d["status"]
        payload = (
            d["chain_id"], d["parent_id"], d["label"], d["worker"],
            _json_encode(d["request"]), _json_encode(d.get("retry_config", {})),
        )
        with closing(self._conn()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM events WHERE event_id=?", (d["event_id"],)).fetchone()
            if existing:
                old = self._row2d(existing)
                old_payload = (
                    old["chain_id"], old["parent_id"], old["label"], old["worker"],
                    _json_encode(old.get("request", {})), _json_encode(old.get("retry_config", {})),
                )
                if old_payload != payload:
                    db.rollback()
                    raise RunnerStoreConflict(f"event_id {d['event_id']} already exists with a different payload")
                db.commit()
                return False
            sequence = db.execute(
                "SELECT COALESCE(MAX(sequence_no), -1) + 1 FROM events WHERE chain_id=?",
                (d["chain_id"],),
            ).fetchone()[0]
            db.execute("""
                INSERT INTO events (
                    event_id, chain_id, parent_id, label, worker, status, request_json,
                    started_at, completed_at, result_summary_json, error, child_ids_json,
                    sequence_no, retry_config_json
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                d["event_id"], d["chain_id"], d["parent_id"], d["label"], d["worker"],
                sv, _json_encode(d["request"]), d.get("started_at"), d.get("completed_at"),
                _json_encode(d.get("result_summary", {})), d.get("error"),
                _json_encode(d.get("child_ids", [])), sequence, _json_encode(d.get("retry_config", {})),
            ))
            db.commit()
            return True

    def get_event(self, event_id):
        with closing(self._conn()) as db:
            row = db.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()
        return self._row2d(row) if row else None

    def update_event_status(
        self, event_id, status, *, error=None, result_summary=None,
        started_at=None, completed_at=None, fencing_token=None,
    ):
        clauses = ["status=?"]
        params = [status]
        if status == "running" and started_at is None:
            started_at = datetime.now(UTC).isoformat()
        for k, v in (("started_at", started_at), ("completed_at", completed_at)):
            if v is not None:
                clauses.append(k + "=?")
                params.append(v)
        if status == "pending":
            clauses.extend(["lease_owner=NULL", "lease_expires_at=NULL", "lease_token=lease_token+1"])
        elif status in {"completed", "partial", "blocked", "failed", "cancelled"}:
            clauses.extend(["lease_owner=NULL", "lease_expires_at=NULL"])
        if result_summary is not None:
            clauses.append("result_summary_json=?")
            params.append(_json_encode(result_summary))
        if error is not None:
            clauses.append("error=?")
            params.append(error)
        where = "event_id=?"
        params.append(event_id)
        if fencing_token is not None:
            where += " AND lease_token=? AND lease_owner IS NOT NULL AND lease_expires_at>?"
            params.extend((fencing_token, time.time()))
        with closing(self._conn()) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE events SET " + ", ".join(clauses) + " WHERE " + where, params)
            changed = db.total_changes > 0
            db.commit()
            return changed

    def update_event_children(self, event_id: str, child_ids: list[str]) -> bool:
        """Atomically replace the child_ids JSON column for an event."""
        cj = _json_encode(child_ids)
        with closing(self._conn()) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE events SET child_ids_json=? WHERE event_id=?", (cj, event_id)
            )
            changed = db.total_changes > 0
            db.commit()
            return changed

    def claim_event(self, event_id: str, owner: str, lease_seconds: float = 300) -> dict[str, Any] | None:
        """Atomically claim pending or expired work and return its fencing token."""
        now = time.time()
        expires = now + max(1.0, lease_seconds)
        with closing(self._conn()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()
            if not row:
                db.rollback()
                return None
            status = row["status"]
            eligible = status == "pending" or (
                status == "running" and (
                    row["lease_owner"] is None or row["lease_expires_at"] is None
                    or row["lease_expires_at"] <= now
                )
            )
            if not eligible:
                db.rollback()
                return None
            token = int(row["lease_token"] or 0) + 1
            db.execute("""
                UPDATE events SET status='running', started_at=?, lease_owner=?,
                    lease_token=?, lease_expires_at=?
                WHERE event_id=?
            """, (datetime.now(UTC).isoformat(), owner, token, expires, event_id))
            claimed = db.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()
            db.commit()
        result = self._row2d(claimed)
        result["fencing_token"] = token
        return result

    def renew_lease(self, event_id: str, owner: str, fencing_token: int, lease_seconds: float = 300) -> bool:
        with closing(self._conn()) as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute("""
                UPDATE events SET lease_expires_at=?
                WHERE event_id=? AND status='running' AND lease_owner=? AND lease_token=?
                    AND lease_expires_at>?
            """, (time.time() + max(1.0, lease_seconds), event_id, owner, fencing_token, time.time()))
            changed = cur.rowcount > 0
            db.commit()
            return changed

    def release_lease(self, event_id: str, owner: str, fencing_token: int) -> bool:
        with closing(self._conn()) as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute("""
                UPDATE events SET lease_owner=NULL, lease_expires_at=NULL
                WHERE event_id=? AND lease_owner=? AND lease_token=?
            """, (event_id, owner, fencing_token))
            changed = cur.rowcount > 0
            db.commit()
            return changed

    def requeue_stale_event(self, event_id: str, max_seconds: float = 300) -> bool:
        """Atomically reclaim an expired running event and fence its previous owner."""
        now = time.time()
        legacy_cutoff = datetime.fromtimestamp(now - max_seconds, tz=UTC).isoformat()
        with closing(self._conn()) as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute("""
                UPDATE events SET status='pending', lease_owner=NULL,
                    lease_expires_at=NULL, lease_token=lease_token+1
                WHERE event_id=? AND status='running'
                  AND ((lease_expires_at IS NULL AND started_at<=?) OR lease_expires_at<=?)
            """, (event_id, legacy_cutoff, now))
            changed = cur.rowcount > 0
            db.commit()
            return changed

    def stale_running_events(self, max_seconds=300):
        cutoff = time.time()
        with closing(self._conn()) as db:
            rows = db.execute("""
                SELECT * FROM events WHERE status='running'
                AND (lease_expires_at IS NULL AND started_at<=? OR lease_expires_at<=?)
                ORDER BY sequence_no
            """, (datetime.fromtimestamp(time.time() - max_seconds, tz=UTC).isoformat(), cutoff)).fetchall()
        return [self._row2d(r) for r in rows]

    # ---- helpers ----

    def _conn(self):
        db = sqlite3.connect(str(self.db_path), timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=5000")
        return db

    @staticmethod
    def _row2d(row):
        """Convert sqlite3.Row to dict, parsing JSON columns."""
        if not row:
            return None
        d = dict(row)
        for k in ("request", "result_summary", "child_ids", "retry_config"):
            rk = k + "_json"
            try:
                raw = d.get(rk)
                d[k] = json.loads(raw) if raw else ([] if k == "child_ids" else {})
            except (json.JSONDecodeError, TypeError):
                d[k] = {} if k == "result_summary" else []
        return d
