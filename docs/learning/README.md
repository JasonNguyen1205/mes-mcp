# MES Real-Data Learning Loop

The learning loop is deliberately separate from the live Oracle connector and from curated RAG.

## Flow

```text
schedule
  -> bounded live MES query
  -> evidence normalization
  -> compare with MES RAG/known rules
  -> detect gap or contradiction
       |                         |
       v                         v
MES logic question        learning candidate
       |                         |
user clarification        curated knowledge update
```

## Evidence policy

1. Live Oracle data proves current facts; RAG provides semantics and prior knowledge.
2. A `PART_NO`-only match is never sufficient to prove SO genealogy.
3. Prefer the four evidence layers already established in the MES knowledge base: order master, planning, actual production, and finished/packing.
4. A planned order is not automatically a production-active order.
5. Undocumented plant logic must become an explicit question rather than an inferred rule.
6. Learning artifacts are local runtime outputs and must not be committed as raw production data.

## Operational evaluation and supervised learning

- The guarded MES Anything chat evaluates each completed answer with deterministic checks for non-empty output, public-output safety, source coverage, and live-evidence status.
- Database-domain questions additionally require a recognizable Oracle SQL/PLSQL/schema knowledge source; a miss creates a review candidate for retrieval coverage.
- Evaluation records are appended under `/home/jason_nguyen/mes-anything/outputs/mes-learning/` as `evaluations.jsonl`, `feedback.jsonl`, and `review-queue.jsonl`.
- Logs store hashes and bounded metadata instead of raw questions/answers by default. Explicit feedback comments are bounded and sanitized.
- Low scores and negative feedback enter `pending_review`; they are not automatically promoted to RAG or treated as verified knowledge.
- A candidate must be checked against live read-only metadata/data, cross-case evidence, regression tests, human approval and retrieval tests before promotion.
- Evaluation scores are process signals, not proof of factual correctness. Failed telemetry writes must not fail an otherwise valid chat answer.

## Database engineering coverage

- `rag/mes/ORACLE_SQL_PLSQL_ENGINEERING.md` is the canonical guide for schema/table metadata, Oracle SQL semantics, PL/SQL program comprehension, execution plans and query optimization.
- `mes_rag_search` includes this guide and the existing schema/view/materialized-view dependency analyses.
- Use only unified MES MCP read-only Oracle tools for live evidence; production mutation, MV refresh and optimizer-statistics changes are excluded from self-learning.

## Initial learning topics

- SO <-> PART/Model resolution
- MES routing and station sequence
- MI vs BB order genealogy
- station/test semantics
- WIP and remaining quantity
- FPY/rework semantics
- finished-good and packing lifecycle

## Artifact locations

Runtime artifacts are written under `outputs/mes-learning/` (ignored by Git). Curated, reviewed rules belong in `rag/mes/`, not in raw runtime output.
