---
is_current: true
category: canonical_relationship_rule
---

# Production-order genealogy and join rules

Status: administrator-confirmed N:N order relationship; physical mappings remain evidence-gated.

- FA, MI/PCBA, and SMT production orders are distinct process-level orders. Preserve their order type/role and part number.
- Relationships may be many-to-many. Retrieve and retain the complete verified link set; do not assume one FA↔one MI↔one SMT.
- Do not join or attribute material, station events, or packaging by PART_NO alone.
- Use validated order-link keys and preserve source table, direction, link type, contract, and evidence status.
- For a target FA order's ICT, resolve all verified linked PCBA/MI orders and query ICT against those orders. Keep per-linked-SO results separate.
- When using serial scope, resolve the exact verified serial set first; do not expand to all serials on linked orders implicitly.
- Prevent N:N fan-out: measure row counts before/after joins, use distinct keys only where the metric definition requires them, and retain native event grain.
- A candidate relationship or sample overlap is not a verified join. Validate cardinality and coverage against live records before promoting it.
