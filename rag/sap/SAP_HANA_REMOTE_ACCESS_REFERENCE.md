# SAP HANA Remote Access — Architecture Reference Notes

**Version:** 1.0
**Date:** 2026-10-16
**Status:** Reference / Illustrative Only — NOT an instruction to configure this system.
**Purpose:** Capture the architecture and concepts from the user-supplied SAP HANA remote-access reference material for knowledge integration, explicitly distinguished from the current project's live architecture.

---

## 1. Architecture Distinction: Current vs. Reference

### Current Project Architecture (Oracle DB Link S4)

| Property | Value |
|----------|-------|
| **Path** | Oracle OEE → public database link `S4` → SAPSR3 schema in S/4HANA |
| **Gateway** | Oracle heterogeneous gateway with HANA ODBC driver |
| **Schema observed** | `SAPSR3` (may differ by deployment; `SAPABAP1`, `SAPHANADB` are examples only) |
| **Connection type** | Permanent Oracle DB link object (`DB_LINK`) |
| **Authentication** | Database-link credential store (internal to Oracle) |
| **Query interface** | `SELECT ... FROM table_name@S4` in Oracle SQL |
| **Authorization layer** | Oracle database-link privilege + SAP RFC/DB user ACL |

### Reference Architecture (HANA Smart Data Access — SDA)

| Property | Value |
|----------|-------|
| **Path** | SAP HANA → CREATE REMOTE SOURCE → remote adapter → target data source |
| **Gateway** | HANA native SDA framework (`hdbsql` / SQLScript) |
| **Connection type** | Remote source object created in HANA catalog |
| **Authentication** | Remote-source credential/parameter block |
| **Query interface** | `SELECT ... FROM "<remote_source_schema>"."<remote_table>"` in HANA SQLScript |
| **Authorization layer** | HANA `GRANT SELECT` on remote view/table; target source ACL |


---

## 2. HANA SDA — Conceptual Reference Only

### CREATE REMOTE SOURCE (Reference)

```sql
-- ILLUSTRATIVE ONLY — not a production instruction
CREATE REMOTE SOURCE "<source_name>"
ADAPTER "<adapter_name>"          -- e.g., hdbsql, hdb, oracle, jdbc
WITH CREDENTIAL TYPE 'PASSWORD'
PARAMETERS
  '<host_parameter>' = '<value>',
  '<port_parameter>' = '<value>',
  '<user_parameter>' = '<value>',
  '<password_parameter>' = '<value>';
```

- `@S4` Oracle DB Link does NOT use CREATE REMOTE SOURCE.
- SDA remote sources are HANA-native objects; they do not exist in the Oracle database.

### When These Apply vs. Don't

| Scenario | HANA SDA concepts apply? |
|----------|-------------------------|
| Current project querying SAP via `oracle_mes_read_only_query` with `@S4` | **NO** — uses Oracle DB Link, not HANA SDA |
| A separate deployment where HANA is the gateway to SAP | **YES** — CREATE REMOTE SOURCE + GRANT SELECT are prerequisites |

### HANA GRANT SELECT on Remote Views (Reference)

```sql
-- ILLUSTRATIVE ONLY — not a production instruction
GRANT SELECT ON REMOTE SOURCE "<source_name>" SCHEMA "<remote_schema>" TO "<user>";
```

- In HANA SDA, `GRANT SELECT` applies to the **remote source's schema namespace**.
- The `@S4` Oracle DB Link path uses Oracle-level privileges and SAP-side DB-user ACLs. Different authorization model entirely.

---

## 3. Source-Derived vs. General SAP Reference Notation

When integrating reference material into MES/SAP knowledge docs, distinguish:

| Category | Notation Prefix | Example Use |
|----------|----------------|-------------|
| **Source-derived (live/verified)** | `VERIFIED:` or `LIVE-` prefix | Source tables/columns confirmed via live probe or DDL |
| **General SAP reference** | `[REF]` bracket notation | Objects/concepts from SAP Help or general documentation |
| **Illustrative only** | `ILLUSTRATIVE — ` label | Sample queries with placeholder values that must never be copied as live config |

### Naming Convention for Source-Derived Objects

- Use canonical schema prefix when known: `SAPSR3.<object>@S4` (current project)
- Schema may vary by deployment (`SAPABAP1`, `SAPHANADB`, etc.). Always verify via `sap_object_columns` or `sap_allowed_objects` before live queries.
- Do NOT assume SAP schema is `SAPSR3` universally; it is one observed instance.

### Handling Illustrative Sample SQL

- Placeholder values (e.g., `MANDT=100`, `WERKS=1000`, `ABC123`) are **ILLUSTRATIVE ONLY**.
- The actual client for this deployment is **500** (observed in MV_PURCHASE_ORDERS filters).
- Plant and material values must come from live evidence, not reference documents.
- Never copy illustrative SQL into production queries or documentation without replacing placeholders with verified values.


---

## 4. SD / MM / PP Object Families — Hypothesis Reference

The following object families are drawn from the user-supplied SAP SD/MM/PP/MRP reference material and general SAP domain knowledge. They are **hypotheses only** — unverified relationships for this specific deployment unless confirmed by live evidence.

### SD (Sales & Distribution)

| Object Family | Common Objects | Business Meaning |
|---------------|---------------|-----------------|
| Sales Document Header | `VBAK` | Sales header (order, quotation, contract) |
| Sales Document Item | `VBAP` | Line items of a sales document |
| Schedule Lines | `VBEP` | Delivery schedule per item |
| Shipments / Deliveries | `VLAK`, `LIPS` | Outbound delivery documentation |
| Billing | `VBRK`, `VBRP` | Invoice/factoring documents |

### MM (Materials Management) — Procurement & Stock

| Object Family | Common Objects | Business Meaning |
|---------------|---------------|-----------------|
| Purchasing Header | `EKKO` | Purchase order / contract header |
| Purchasing Item | `EKPO` | PO/contract line items |
| Purchase Requisition | `EBAN` | Material requisition (internal request) |
| Schedule Lines | `EKET` | Planned delivery dates per PO item |
| Account Assignment / History | `EKBE` | Changes/history on PO/account assignment |
| Goods Receipt / Movement | `MSEG`, `MKPF` | Material document items and headers (S/4 compatibility layer) |
| Material Document Model | `MATDOC` | S/4 unified material document (replaces MSEG/MKPF in newer releases) |

### MM — Material Master & Plant Data

| Object Family | Common Objects | Business Meaning |
|---------------|---------------|-----------------|
| Material General | `MARA` | Client-level material master |
| Plant Data | `MARC` | Plant-level material data |
| Storage Location Stock | `MARD` | Stock by storage location (legacy) |
| Batch Stock | `MCHB` | Batch-level stock characteristics |
| BOM Header | `STKO` | Bill of materials header |
| BOM Item | `STPO` | BOM component lines |
| Production Version | `MPRV`, `MSFT` | Predefined combinations of BOM + routing |

### PP (Production Planning)

| Object Family | Common Objects | Business Meaning |
|---------------|---------------|-----------------|
| Production Order Header | `AUFK`, `AFKO` | Production order / confirmation header |
| Production Order Item | `AFPO` | Order components/operations |
| Order Operation | `AFVC`, `APQI` | Operations and inspection setup |

### MRP (Material Requirements Planning) — Historical / Common Reference

| Object Family | Common Objects | Business Meaning |
|---------------|---------------|-----------------|
| MRP Header | `MDKP` | MRP run header |
| MRP Elements | `MDTB`, `MDVM` | Individual supply/demand elements |
| Stock Requirements | `MDVL` | Net requirements (stock + supply) |
| Quantity Structure | `PBED`, `PBIM` | BOM explosion results (historical) |

> **Important:** These tables ARE NOT assumed to be physically available, current, or queryable through the current Oracle DB Link S4 connection. Schema discovery via `sap_object_inventory` and `sap_object_columns` is mandatory before any live query attempt. A table name appearing in general SAP documentation does not prove it exists on this deployment's S/4 system.


---

## 5. Mapped Object Names: Observed vs. General Reference

| Source | Observed / Verified Name(s) | General SAP Reference |
|--------|---------------------------|----------------------|
| Production Orders | `SAPSR3.AUFK@S4`, `SAPSR3.AFPO@S4`, `MV_PP_ORDER` (local MV) | `AUFK`, `AFKO`, `AFPO` |
| Purchasing | `SAPSR3.EKKO@S4`, `SAPSR3.EKPO@S4`, `SAPSR3.EKET@S4`, `SAPSR3.EKBE@S4`, `MATDOC` | `EKKO`, `EKPO`, `EKET`, `EKBE`, `MATDOC` |
| BOM/Routing | `SAPSR3.MAST@S4`, `SAPSR3.STPO@S4` (limited) | `STKO`, `STPO`, `PLMZ`, `AFVC` |
| Stock | `SAPSR3.MARD@S4`, `SAPSR3.MCHB@S4` | `MARD`, `MCHB`, `MARC` |
| Reservations/Requirements | `RESB` (column lookup via `sap_object_columns`; full object status UNVERIFIED) | `RESB`, `MDTB`, `MDVM`, `MDVL` |

---

## 6. Unverified Relationship Hypotheses

The following join hypotheses are **proposed for investigation only**. None are verified as current on this deployment without live evidence.

| Hypothesis | Proposed Join | Confidence | Notes |
|------------|--------------|------------|-------|
| Production order ↔ BOM | `AUFK.AUFNR ↔ MAST.MAPNR` (or BOM usage filter) | CANDIDATE | Usage code and alternative BOM not verified per deployment |
| Production order ↔ routing | `AUFK.AUFPL ↔ AFVC.APLZL / APLFL` | CANDIDATE | Order-to-operation linkage varies by release |
| PO ↔ goods receipt | `EKKO.EBELN + EKPO.EBELP ↔ MATDOC` or `EKBE` | CANDIDATE | Partially verified; MKPF/MSEG access gaps exist |
| Production order ↔ PR | `AFPO.WERKS + AFPO.MATNR ↔ EBAN.WERKS + EBAN.MATNR` | HYPOTHESIS | No proven bridge without live reconciliation |
| Stock ↔ production demand | `MARD/MCHB ↔ RESB` by WERKS+MATNR | HYPOTHESIS | Requires matching grain; stock types not yet reconciled |
| Delivery ↔ production order | `LIPS.AUFNR ↔ AUFK.AUFNR` | CANDIDATE | Not all deliveries tied to production orders |

> **JOIN RULE:** Do NOT equate common `MATNR` alone with a relationship. Matching material number is necessary but never sufficient for a business relationship. Always verify via key fields and confirm cardinality/match rates in bounded samples.

---

## 7. Safe Query Patterns

When querying SAP objects through any approved path (`oracle_mes_read_only_query` with `@S4`):

### Pattern 1 — Approved-Object Allowlist First
```sql
-- Confirm object via sap_object_columns / sap_allowed_objects before querying
SELECT <verified_columns>
FROM   SAPSR3.<verified_table>@S4
WHERE  ...
```

### Pattern 2 — Bounded Projections (No SELECT *)
```sql
-- NEVER SELECT * on large tables (especially MATDOC)
SELECT MANDT, MATNR, WERKS, LGORT, CHARG, BWART, MENGE, DMBTR, BUDAT
FROM   SAPSR3.MATDOC@S4
WHERE  MANDT = '500'          -- Verified client; never assume 100/000
AND    WERKS = 6730           -- Verify plant from evidence
FETCH FIRST 100 ROWS ONLY     -- Always bound with limit/pagination
```

### Pattern 3 — Deterministic ORDER BY + Keyset Pagination
```sql
SELECT ...
FROM   SAPSR3.<table>@S4
WHERE  MANDT = '500'
ORDER BY <verified_key_columns>
FETCH FIRST 100 ROWS ONLY
-- Subsequent pages: WHERE <key_column> > :last_key_value
```

### Anti-Patterns (NEVER)

- ❌ `SELECT * FROM SAPSR3.MATDOC@S4` — unbounded data dump on potentially millions of rows
- ❌ `LIMIT 100` before a `JOIN` — can suppress valid matches; filter first, join after
- ❌ Copying illustrative SQL with `MANDT=100`, `WERKS=1000`, or placeholder values as live config
- ❌ Assuming a table exists from SAP Help without verification


---

## 8. Learning Workflow for Evidence-Based Integration

When integrating new SAP/MES knowledge from reference materials:

| Stage | Action | Criteria to Advance |
|-------|--------|--------------------|
| **1. Metadata** | Verify object existence via `sap_object_columns` / `sap_allowed_objects` | Object confirmed in allowlisted set or live probe returns rows |
| **2. Bounded Data Profile** | Query sample columns, row counts, key cardinality | Sample scope, count, data types documented |
| **3. Key/Relationship Evidence** | Test JOIN candidates on verified keys with bounded samples | Match rates, cardinality, null patterns recorded |
| **4. Business-Object Hypothesis** | Propose mapping with evidence and confidence label | Hypothesis labeled CANDIDATE with evidence sources |
| **5. Multi-Case Validation** | Test across ≥3 independent cases + counterexample/holdout | Pattern holds; contradictions documented |
| **6. evidence_validated** | Promote to VERIFIED or promote to RAG with caveats | Human review, regression tests, retrieval verification passed |
| **7. Approved/Promoted** | Update canonical RAG/docs; record in index | All gates cleared; sync status per RAG↔memory invariant |

Each assertion records: source/tool, exact SQL, object/columns, sample scope/count, cardinality/match rates, timestamp, confidence level, unresolved contradictions.

---

## 9. Material Readiness Sequence — Pre/Post Release Gating

```
P8-A: SAP DB Learning (pre-release supply/demand/stock/procurement)
   ↓
P8-B: Supply Chain Graph (link SO→order→BOM→routing→PR→PO→delivery)
   ↓
P8-C: Readiness Engine (compute READY/SHORTAGE per evidence gates)
   ↓
P8-D: MES Post-Release Reconciliation (MES transfer/MI/consumption authoritative)
```

### Authority Boundaries

| Phase | Authoritative Source | Notes |
|-------|---------------------|-------|
| Pre-release supply/demand/stock/procurement | SAP (S/4 via DB link S4) — if available | BOM, routing, RESB, PR, PO, stock from verified SAP objects |
| Post-release transfer/consumption | MES (TRACE.LINECONTROL / FINISHED_GOOD_PS etc.) | MI evidence, station consumption, packing milestones |
| Unresolved gaps | **UNKNOWN** | Missing evidence = UNVERIFIED; never infer readiness from missing data alone |

### Supply/Demand Chain — Unverified Hypotheses

```
SO/Production Order
  → Component requirement (RESB or previous-ERP allocation)
    → MRP elements / supply-demand (MDTB, MDVM, MDVL, PBED, PBIM) [HYPOTHESIS]
      → Stock/reservation (MARD, MCHB, MARC) [CANDIDATE per partial evidence]
        → Purchase Requisition (EBAN) [HYPOTHESIS without bridge verification]
          → PO item + schedule (EKPO, EKET) [VERIFIED via limited probes]
            → Delivery/GR (LIPS, MATDOC) [VERIFIED partially — gaps exist]
              → Inventory status (MARD, MCHB stock types) [CANDIDATE]
```

> Every join above is unverified or candidate until live evidence supports it. Do NOT equate common `MATNR` alone with a relationship between any two objects in this chain.

---

## 10. Integration Summary

| Concept | Source Category | Current Project Applies? |
|---------|----------------|------------------------|
| HANA CREATE REMOTE SOURCE | Reference only (HANA SDA) | **NO** — current path is Oracle DB Link S4 |
| HANA GRANT SELECT on remote views | Reference only (HANA SDA) | **NO** — different authorization model |
| SAP SD objects (VBAK, VBAP, etc.) | Hypothesis reference | CANDIDATE — not yet verified on this deployment |
| SAP MM procurement (EKKO/EKPO/EKET/EKBE) | Partially verified | VERIFIED via limited probes; full coverage UNVERIFIED |
| SAP PP orders (AUFK/AFKO/AFPO) | Partially verified | VERIFIED for some objects; routing/BOM linkage CANDIDATE |
| MATDOC as S/4 material model | Reference + partial verification | VERIFIED existence via probe; column schema needs confirmation |
| MRP tables (MDTB/MDVM/MDVL/PBED/PBIM) | General SAP reference | HYPOTHESIS — not verified available on this deployment |
| BOM/routing (STKO/STPO, production version) | Partially verified | VERIFIED for MAST/STPO at limited plants; linkage CANDIDATE |

**This document is a knowledge integration artifact. It does NOT instruct configuration changes, deployments, or live database operations on the current system.**

> **Critical distinction:** The current project uses Oracle DB Link S4. HANA SDA concepts below are reference material from the user-supplied source only. They do NOT apply to queries via `oracle_mes_read_only_query` with `@S4`.
