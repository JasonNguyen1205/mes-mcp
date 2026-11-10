# Material Readiness mining systemd templates

These templates are prepared but are **not installed, enabled, or started**.

The existing user service invokes `runner.py` without an explicit order, defaults to plant `6730`, and has a 600-second start timeout. The runner's legacy implicit `V_PRODUCTION_PLAN`/random-order selection is now fail-closed unless explicitly opted into. Do not re-enable the old unit as-is.

The replacement service invokes the resumable ZP01 queue runner. It processes the configured order list in one shared snapshot, persists per-order progress, and yields after a 55-minute work budget so an hourly timer can resume the same snapshot.

Installation and activation require an explicit operator approval after the current one-off 10-order batch and its ES-only review have completed.
