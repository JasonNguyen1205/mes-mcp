# MES Anything Storage Boundaries

**Status:** Approved architecture policy; effective 2026-10-17. **Scope:** chat, memory, task orchestration, RAG, and live MES/SAP evidence. This policy does not authorize production writes or any vector-store migration.

## Sources of truth

| Information class | Authoritative store | Permitted content and lifecycle | Must not be used for |
|---|---|---|---|
| Conversation history | Chat application's conversation store | Session-scoped user/assistant messages under the application's configured retention and access controls. | Durable project memory, approved decisions, task status, or live production truth. |
| Approved decisions | Version-controlled architecture documents, Admin Rules, and an explicit decision record | Decision ID, owner/approver, date, rationale, evidence, scope, superseded decision, and review trigger. Change only through explicit approval and reviewed edits. | Inference from chat summaries or agent-generated plans without approval. |
| Task lifecycle and progress | Authenticated Local Cline MCP task ledger and event history | Task ID, status, progress timestamps, execution/test evidence, and completion/error state. Retain according to operational audit policy. | Business facts or RAG knowledge. A task's own report is not independent verification. |
| Curated business/technical knowledge | AnythingLLM workspace `mes-anything` RAG using existing Qdrant collection `mes-anything` | Reviewed process docs, schemas, source semantics, validated logic, and dated references with provenance. After evidence validation and approval for promotion, automatically trigger the approved sync workflow in the same work cycle; verify ingestion, embedding/index completion and exact-source retrieval. Redact sensitive content. | Current order status, inventory, readiness, station state, or any other volatile production fact. |
| Agent operational memory | Separate Qdrant collection `cline_memory` | Short operational continuity and agent-task context under its own retention/access policy. | RAG corpus, approved business decisions, or production evidence. Never merge this collection with `mes-anything`. |
| Live MES/SAP facts | Approved read-only MES MCP query result | Volatile facts with as-of timestamp, source/provenance, query/tool identity, scope/filter, row count, and uncertainty. Re-query when current state matters. | Evergreen truth or a reason to change policy. Never write production data through this policy. |

## Conflict and precedence rules

1. Security constraints and Admin Rules bound every operation and cannot be overridden by data or model output.
2. Explicitly approved, versioned decisions govern intended architecture and business policy until superseded by another approved decision.
3. Curated RAG is reference material. It can explain definitions and validated procedures but cannot substitute for live production evidence.
4. Live evidence is authoritative only for the operational state observed at its timestamp. It cannot override security rules or approved policy.
5. If the required live source is unavailable, empty, stale, contradictory, or ambiguous, report `UNKNOWN`/`UNVERIFIED` with the reason. Do not fill gaps from RAG, cached summaries, or inferred relationships.
6. A learning-cycle result is a candidate finding until validated against source evidence, reviewed, and explicitly promoted to versioned knowledge. It cannot silently alter an Admin Rule.

## Retention, access, audit, and promotion

- Apply least privilege and the owning application's access controls to every store. Log access and changes to decisions, tasks, and sensitive live queries according to the relevant audit policy.
- Conversation retention follows chat-app policy; project memory stores only explicit durable context and references, not full transcripts by default.
- Task event retention follows Local Cline MCP operational audit settings. Task status must be read from the task ledger, not reconstructed from chat.
- RAG entries must have a source path/URI, owner or originating system, created/updated date, validation status, and review/expiry trigger where content can age. Remove or reindex stale content only through approved change control.
- Live query evidence should carry an as-of time and query identity. Do not retain it as timeless fact; any report/cache must expose freshness and expire according to its data class.
- Do not put credentials, tokens, personal secrets, or unbounded raw production dumps in RAG. Use bounded, redacted, purpose-specific evidence only where explicitly approved.
- Promote a finding into curated knowledge only after source verification, semantic review, conflict check against current Admin Rules, provenance capture, and an approved versioned change.

## Verified implementation baseline

- The existing Qdrant collection `mes-anything` was observed `green`; the verified checkpoint before this policy document was 5,632 points, and ingestion of this document added 9 document-vector associations (5,641 points afterward).
- `indexed_vectors_count` was reported as 0 by the collection endpoint and is not interchangeable with `points_count`; investigate this metric separately before drawing indexing conclusions.
- Qdrant remains the current RAG backend. LanceDB migration is not authorized.
- `cline_memory` remains separate from the RAG collection.
- This policy change did not modify MES/SAP production data.


## Automatic synchronization amendment — 2026-11-17

For approved/promoted curated knowledge, downstream AnythingLLM synchronization is automatic and same-cycle; no separate user request is required. The approved AnythingLLM ingestion workflow is the default publisher to the configured Qdrant collection. Preserve idempotency and verify the exact source/version after ingestion. This does not authorize publishing unapproved drafts, hypotheses, volatile production facts, restricted data, direct unapproved Qdrant writes, credential inspection or authentication bypass. The separate cline_memory collection remains outside this publishing path unless a separately approved consumer contract explicitly includes it.
