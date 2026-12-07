# MES MCP Worker Release Gates — 2026-12-07

## Scope

This release gate covers the four governed MES workers and the three evidence collectors, including the RAG freshness classification path touched in the same hardening sequence.

## Required gates

1. Full repository pytest suite.
2. Python bytecode compilation for `src/mes_mcp` and `tests`.
3. Ruff lint on the changed worker/RAG implementation surface using `E4,E7,E9,F`.
4. Ruff format check on the changed worker implementation modules.
5. `git diff --check`.
6. CI dependency installation must use `uv.lock` with `uv sync --locked --all-groups`.

Run locally:

```bash
bash scripts/quality-gates.sh
```

GitHub Actions runs the same script on pushes to `main`, pull requests, and manual dispatch.

## Ruff baseline decision

Ruff 0.17.6 is now a project development dependency. A full-repository exploratory scan found 702 findings under the then-effective broad configuration. With the selected correctness rules `E4,E7,E9,F`, the repository baseline still contained 191 findings, including pre-existing unused imports, test import placement and unused variables.

The hardening work deliberately did not run broad autofixes across unrelated files. The enforced Ruff gate therefore covers the changed implementation surface and the worker regression tests. Expanding lint coverage to all legacy source and test files is a separate cleanup task; the scoped gate must not be described as a clean full-repository Ruff scan.

## Safety boundary

- CI is test/lint/compile only.
- No production database access, SAP/MES live queries, worker activation, deployment, service restart, or production writes are part of this gate.
- Collector page-resume primitives are tested with synthetic keyset pages. The current fixed-purpose SAP/MES bridges do not expose a continuation cursor to the collector caller, so live multi-page resume remains gated on a bridge contract that exposes verified cursors.


### Resume boundary clarification — 2026-12-07
- Stage checkpoint events currently persist progress/provenance/count metadata only. They do not persist source evidence payloads, so a collector cannot yet skip and reuse a completed stage after process loss; stage-level resume/reuse remains incomplete.
- Page checkpoint APIs persist bounded page rows plus cursor state and can rehydrate a synthetic keyset stream after an operator-confirmed orphaned-run claim. This is a generic foundation, not live multi-page resume for the current fixed-purpose bridges.
- Completing live collector resume requires both (a) bridge schemas that expose verified continuation cursors and stable snapshot/scope identity, and (b) an explicit bounded retention policy for stage/page evidence payloads. No live query was used to infer or fabricate those contracts.
