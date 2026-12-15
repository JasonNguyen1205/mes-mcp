from __future__ import annotations

import importlib.util
import sqlite3
import stat
from pathlib import Path

RUNNER_PATH = Path(__file__).resolve().parents[1] / "scripts" / "ppds-history-mining" / "runner.py"
SPEC = importlib.util.spec_from_file_location("ppds_history_mining_runner", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def test_finalize_sqlite_database_checkpoints_wal_and_stabilizes_hash(tmp_path: Path) -> None:
    database = tmp_path / "capture.sqlite3"
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() == "wal"
        connection.execute("CREATE TABLE captured_rows (row_id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        connection.executemany(
            "INSERT INTO captured_rows(payload) VALUES (?)",
            [("row-1",), ("row-2",), ("row-3",)],
        )
        connection.commit()
    finally:
        connection.close()

    runner.finalize_sqlite_database(database)

    assert not Path(f"{database}-wal").exists()
    assert not Path(f"{database}-shm").exists()
    assert stat.S_IMODE(database.stat().st_mode) == 0o600
    read_only = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    try:
        assert read_only.execute("PRAGMA journal_mode").fetchone()[0].lower() == "delete"
        assert read_only.execute("PRAGMA integrity_check").fetchone()[0].lower() == "ok"
        assert read_only.execute("SELECT COUNT(*) FROM captured_rows").fetchone()[0] == 3
    finally:
        read_only.close()

    stable_hash = runner.sha256(database)
    reopen = sqlite3.connect(database)
    reopen.close()
    assert runner.sha256(database) == stable_hash
