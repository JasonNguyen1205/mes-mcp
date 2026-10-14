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
