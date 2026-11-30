#!/usr/bin/env python3
"""Mine one exact EKKN PO-item scope through authenticated Local Cline only.

This is a bounded, read-only SAP source query. Rows are indexed in the EKKN
Elasticsearch stream; no direct Oracle, SAP client, or ES source bypass exists.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts" / "material-readiness-mining"))

import runner  # noqa: E402

from mes_mcp.mining.worker import MinerWorker  # noqa: E402
from mes_mcp.mr_pagination import make_scope_id  # noqa: E402

MANDT = "500"
EBELN = "4500094817"
EBELP = "00030"
PAGE_SIZE = 100
SOURCE = "SAPSR3.EKKN@S4"
CURSOR = ("ZEKKN",)
SCHEMA_EVIDENCE_ID = (
    "SAP_MATERIAL_READINESS.md records live EKKN source metadata verification; "
    "field set MANDT,EBELN,EBELP,ZEKKN,AUFNR,PS_PSP_PNR,KOSTL,SAKTO,MENGE,VPROZ"
)


def main() -> int:
    snapshot_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    scan_id = int(datetime.now(timezone.utc).timestamp())
    fields = (
        "MANDT, EBELN, EBELP, ZEKKN, AUFNR, PS_PSP_PNR, "
        "KOSTL, SAKTO, MENGE, VPROZ"
    )
    base_where = "MANDT = :client AND EBELN = :ebeln AND EBELP = :ebelp"
    base_binds = {"client": MANDT, "ebeln": EBELN, "ebelp": EBELP}

    def builder(after: tuple[Any, ...] | None, size: int):
        return runner._build_lexicographic_query(
            source=SOURCE,
            fields=fields,
            base_where=base_where,
            base_binds=base_binds,
            cursor_columns=CURSOR,
            after=after,
        )

    template, _ = builder(("__cursor_0__",), PAGE_SIZE)
    scope_id = make_scope_id(
        source=SOURCE,
        query_template=template,
        base_binds=base_binds,
        cursor_columns=CURSOR,
        schema_evidence_id=SCHEMA_EVIDENCE_ID,
    )
    snapshot_scope = f"{scope_id}:{snapshot_id}"

    # Authenticated bridge is the only source adapter. No direct DB/ES source query.
    caller = runner._get_authenticated_tool_caller()
    fetcher = runner.make_fetcher(
        caller,
        source=SOURCE,
        columns=CURSOR,
        directions=("ASC",),
        schema_id=SCHEMA_EVIDENCE_ID,
        builder=builder,
        page_size=PAGE_SIZE,
    )
    indexer = runner.SyncESIndexer()
    indexer.ensure_index("EKKN")
    worker = MinerWorker()
    store = runner.DurablePaginationStore(runner.STORE_PATH)
    result = worker.run_scope(
        object_name="EKKN",
        scan_id=scan_id,
        page_fetcher=fetcher,
        store=store,
        scope_id=snapshot_scope,
        cursor_columns=CURSOR,
        cursor_directions=("ASC",),
        page_size=PAGE_SIZE,
        es_client=indexer,
        index_scope_id=scope_id,
        snapshot_id=snapshot_id,
    )
    rows = store.read_rows(snapshot_scope)
    evidence: dict[str, Any] = {
        "source": SOURCE,
        "read_path": "authenticated Local Cline -> mes_read_only_query -> oracle_mes_read_only_query",
        "read_only": True,
        "client": MANDT,
        "po": EBELN,
        "po_item": EBELP,
        "cursor": list(CURSOR),
        "page_size": PAGE_SIZE,
        "schema_evidence_id": SCHEMA_EVIDENCE_ID,
        "scope_id": scope_id,
        "snapshot_id": snapshot_id,
        "scan_id": scan_id,
        "worker_result": result,
        "rows": rows,
        "row_count": len(rows),
        "indexed": bool(result.get("es_indexed")),
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
    output_dir = ROOT / "outputs" / "knowledge-discovery" / "material-readiness-live-mining"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"ekkn-po-{EBELN}-{EBELP}-{snapshot_id}.json"
    output_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({
        "status": result.get("status"),
        "scope_complete": result.get("scope_complete"),
        "rows": len(rows),
        "pages": result.get("pages_fetched"),
        "indexed": result.get("es_indexed"),
        "artifact": str(output_path),
        "sample": rows[:5],
    }, ensure_ascii=False, default=str), flush=True)
    return 0 if result.get("scope_complete") and result.get("es_indexed") else 2


if __name__ == "__main__":
    raise SystemExit(main())
