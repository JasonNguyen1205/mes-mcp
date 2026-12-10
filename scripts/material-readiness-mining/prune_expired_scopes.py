from __future__ import annotations

import argparse
import json
from pathlib import Path

from mes_mcp.mr_pagination import DurablePaginationStore


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Manually prune expired completed Material Readiness scopes in bounded batches."
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=Path.home() / ".cache" / "mes-mcp" / "material-readiness" / "snapshots.sqlite",
    )
    parser.add_argument("--max-age-hours", type=int, default=168)
    parser.add_argument("--batch-size", type=int, default=5_000)
    parser.add_argument("--max-batches", type=int, default=10_000)
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()

    if not args.confirm:
        parser.error("refusing cleanup without explicit --confirm")
    if not args.db_path.is_file():
        parser.error(f"database does not exist: {args.db_path}")

    store = DurablePaginationStore(args.db_path)
    result = store.prune_expired_complete_scopes(
        max_age_hours=args.max_age_hours,
        max_rows_per_batch=args.batch_size,
        max_batches=args.max_batches,
        confirmed=True,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["remaining_expired_complete_rows"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
