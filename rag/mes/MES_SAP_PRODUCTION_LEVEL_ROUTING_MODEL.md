---
is_current: true
category: routing_rule
---

# MES / SAP Production-Level, Routing and Execution Model

**Canonical status:** User-confirmed business rule + evidence-gated implementation contract  
**Last reviewed:** 2026-11-27  
**Applies to:** ChatGPT, Local Cline and child agents, MES MCP tools, SAP-domain reasoning, Copilot, Codex, AnythingLLM and future MES Anything agents.

## 1. Core business rule — five separate evidence dimensions
MES and SAP routing are different systems and must never be treated as one route.

| # | Dimension | What it is | What it does not prove |
|---|-----------|------------|----------------------|
| 1 | **Production-level classification (SAP Work Center)** | MES uses the SAP Work Center associated with the SAP Production Order to identify the production level, for example SMD/SMT, MI, or Final Assembly. This is a user-confirmed MES business rule. | MES station sequence or actual execution |
| 2 | **SAP operation / routing context** | SAP production-order operations, task-list/routing identifiers and operation-specific Work Centers. This describes SAP's operation context; it is not the MES station sequence. | Expected MES route or actual station execution |
| 3 | **Part-level shared/standard MES Routing** | `TRACE.ROUTING` filtered by exact PART_NO defines the Part-level shared/standard routing baseline for that part when rows exist. Multiple SOs with the same Part may reuse it. It does NOT prove that a particular SO was planned to follow it or actually traversed it. | Execution of any specific SO; SO-level planning evidence |
| 4 | **SO-level planned MES route** | `TRACE.V_PRODUCTION_PLAN` by exact ORDER_NO defines the order-specific planned station sequence. This defines what this order was planned to follow; it does NOT prove actual execution. No fallback to the previous ERP production-plan source. | Actual station execution; Part-level planning |
| 5 | **Actual execution** | observed station events, tests, rework, material handling and finished/packing evidence. A plan or route never proves execution. | Complete route closure unless all required gates/population are covered |

Canonical model:

```text
MES Shop Order (ORDER_NO / SO)
       |
       | same production-order identity after safe zero-padding normalization
       v
SAP Production Order (AUFNR)
       |
       +--> SAP operation rows
       |       |
       |       +--> SAP Work Center(s)
       |               |
       |               v
       |         Production-level classification
       |         (SMD/SMT / MI / Final Assembly / ...)
       |
       +--> SAP routing/task-list context (separate dimension)

MES Shop Order / resolved MES product and revision
       |
       v
TRACE.ROUTING by exact PART_NO  ← Part-level shared/standard MES Routing baseline
       |
       v
TRACE.V_PRODUCTION_PLAN by exact ORDER_NO  ← SO-level planned route
       
MES Shop Order / verified genealogy / Unit Serial
       |
       v
Actual station events, test results, rework, material and packing
```

Do not:
- classify the production level from MES Routing;
- infer actual MES station execution from SAP operations or Work Centers;
- use SAP routing as a substitute for MES Routing;
- use MES Routing as a substitute for SAP Work Center classification;
- flatten multiple operation Work Centers into one guessed Work Center;
- infer a Work Center-to-level code mapping from a description, code prefix or similar name without evidence.

## 2. Identity and order scope

- MES SO / `ORDER_NO` and SAP `AUFNR` identify the same production order; formatting may differ through leading zeroes.
- Normalize leading zeroes only for comparison. Preserve original values and source provenance. Handle NULL and all-zero values explicitly.
- Do not require `TRACE.SAP_SHOP_ORDERS` or another bridge row as a prerequisite for SO/AUFNR identity.
- `TRACE.MV_PP_ORDER` is the confirmed source for production-order date milestones:
  - `GSTRP`: Basic Start Date
  - `GLTRP`: Basic Finish Date
  - `GSTRS`: Scheduled Start Date
  - `GLTRS`: Scheduled Finish Date
- Preserve `CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO` internally wherever the source exposes them. Follow the Admin Rule on suppressing RELEASE_NO/SEQUENCE_NO in ordinary user-facing output unless explicitly requested.
- Do not use `PART_NO` alone to establish an SO relationship.

## 3. Verified source metadata and current evidence boundary

### TRACE.V_PRODUCTION_PLAN

Previously verified dictionary metadata includes:
ORDER_NO, PART_NO, CONTRACT, RELEASE_NO, SEQUENCE_NO, OPERATION_NO, WORK_CENTER_NO, WORK_CENTER_DESCRIPTION, PLAN_START_TIME, PLAN_FINISHED_TIME, PROD_ORDER, AUFNR, AUFPL, WERKS, PLNBEZ.

Historical bounded query:
- A bounded live query for test orders 1031101 and 1031102 returned an empty result at that time. That empty result does not prove that the SAP Production Order has no operations, no Work Center or no production-level classification.
- Do not treat V_PRODUCTION_PLAN as the universal or sole SAP Work Center classification source.

Live exact-order evidence — 2026-11-26:
- Sequential direct read-only probes for ORDER_NO 1023944 and 1030247 each returned 4 rows; every SOURCE_ORDER_NO matched its requested ORDER_NO bind.
- Both orders mapped to PART_NO 20003377 and CONTRACT=7, RELEASE_NO='*', SEQUENCE_NO='*'. Operations 10/20/30/40 used Work Centers 90007 Testing, 90013 ATE, 90006 Final Assembly and 90008 Packing.
- AUFNR values were 000001023944 and 000001030247 respectively; AUFPL values were 0000026569 and 0000032988 respectively.
- The direct probes were sequential and cache misses. A prior resolver event showed an order-scope mismatch, but a sequential resolver re-run matched 1030247; the anomaly was not reproducible and its root cause remains unknown.

### TRACE.ROUTING / TRACE.ROUTING_STATION

Live exact Part-level evidence — 2026-11-26:
- Exact PART_NO 20003377 returned 7 Part-level route rows with CONTRACT=0, REVISION=1, ORDER_STATION 1..7 and IDX 68118..68124.
- The observed STATION_ID sequence was 1, 41, 7, 8, 10, 20, 11.
- The original direct ROUTING result did not include the joined station labels. The later correct dictionary join is TRACE.ROUTING.STATION_ID = TRACE.ROUTING_STATION.IDX (not contract + route index); the bounded eight-Part join returned 78 rows, exhausted, with no unmatched station dictionary rows or duplicate route-row keys. Station dictionary resolution is therefore verified for that bounded scope.
- This is the Part-level shared/standard baseline. It is not the SO-level VPP plan and does not prove actual execution. The SO-specific route effectivity and the Work Center-to-production-level mapping remain separate UNVERIFIED questions.

### TRACE.SAP_OPERATION_LIST

A successful schema-only read on 2026-11-16 verified 21 columns. Relevant fields:

| Column | Verified type / nullability | Interpretation boundary |
|---|---|---|
| WERKS | NVARCHAR2(8), NOT NULL | Plant field |
| AUFNR | NVARCHAR2(24), NOT NULL | SAP Production Order |
| MATNR | NVARCHAR2(80), NOT NULL | Material field |
| PLNNR | NVARCHAR2(16), NULLABLE | Task-list group field |
| VORNR | NVARCHAR2(8), NOT NULL | Operation number |
| LTXA1 | NVARCHAR2(80), NOT NULL | Operation short text |
| ARBID | NVARCHAR2(16), NOT NULL | Work-center object identifier field |
| ARBPL | NVARCHAR2(16), NOT NULL | Work-center code field |
| KTEXT | NVARCHAR2(80), NOT NULL | Work-center text field |
| STEUS | NVARCHAR2(8), NOT NULL | Control-key field |
| AUFPL | NVARCHAR2(20), NOT NULL | Operation/routing sequence identifier |
| CONTRACT | VARCHAR2(1), NULLABLE | MES context field |
| ORDER_NO | NVARCHAR2(14), NULLABLE | MES context field |
| PART_NO | NVARCHAR2(16), NULLABLE | MES context field |
| OPERATION_NO | NVARCHAR2(8), NULLABLE | MES context field |
| WORK_CENTER_NO | NVARCHAR2(16), NOT NULL | Work Center field used by the MES production-level rule |

The remaining verified fields are MACHINE NUMBER(9,3), MACHINE_UNIT NVARCHAR2(6), LABOR NUMBER(9,3), and LABOR_UNIT NVARCHAR2(6).

Live business-row evidence — 2026-11-26:
- The approved read-only semantic resolver returned 4 operation rows for SO 1023944 and 4 for SO 1030247, both for PART_NO 20003377 and WERKS=6730.
- Both orders showed PLNNR=50011283 and the same four Work Centers: 90007 Testing, 90013 ATE, 90006 Final Assembly and 90008 Packing. Their AUFPL values remained order-specific.
- The resolver's production-level classification remained UNVERIFIED because no verified Work Center-to-level mapping was returned.
- Do not claim ARBPL, ARBID and WORK_CENTER_NO are equivalent aliases. Their relationship, row-level values, cardinality and the authoritative field for the local classification mapping remain to be verified.

### Work Center-to-production-level mapping

- The business rule that SAP Work Center determines the MES production level is user-confirmed.
- The actual local code-to-level mapping table/rule has not yet been established from business rows.
- `SAP_WORK_CENTER`, `SAP_OPERATION_LIST` and other candidates must be schema- and row-verified before use.
- Until mapping evidence is available, return the Work Center values and operations with classification status `UNVERIFIED`; do not guess SMD/SMT, MI or Final Assembly.
- Preserve all Work Centers per AUFNR / operation. If an order has multiple Work Centers, report the full set and classify at the appropriate operation grain.

## 4. Routing resolution contract

### SAP Work Center / production level
Resolve the SAP Production Order from the canonical SO/AUFNR identity, then retrieve its SAP operation rows and Work Center values from verified sources. Use the locally verified Work Center mapping to assign the production level. Preserve AUFNR, WERKS, AUFPL, VORNR / OPERATION_NO, WORK_CENTER_NO, ARBPL, ARBID and their source provenance when available.

### SAP routing / operation context
Retain SAP task-list and operation identifiers (for example PLNNR, AUFPL and VORNR) as SAP context. They are not MES station sequence identifiers.

### MES Routing (Part-level shared standard by PART_NO — USER_CONFIRMED_RULE, 2026-11-25)

TRACE.ROUTING filtered by exact PART_NO is the Part-level standard/expected MES route and station sequence for that part number. Multiple SOs with the same PART_NO share this definition as the authoritative Part-level baseline. When rows exist, the route is the confirmed expected routing; it does not prove a particular SO was planned to follow it or actually traversed it. This is not a candidate — it is the authoritative Part-level baseline for the returned source revision. If multiple revisions exist, report each revision and its sequence; applicability/effectivity for a particular SO is a separate evidence-gated question and must not be inferred. For FA/Finished-Goods routing, resolve the FA part/order through verified genealogy; do not substitute an MI/PCBA input part automatically.

### Actual execution
Resolve actual production through verified genealogy / Unit Serial populations and station/test/rework event sources. Direct-order and genealogy-derived evidence must be labelled separately. Empty results mean NOT_FOUND_IN_THIS_SOURCE_SCOPE, not DID_NOT_RUN.

## 5. Rejected / superseded interpretations

The following historical guidance is superseded for current agent behavior:

1. **Superseded:** `TRACE.V_PRODUCTION_PLAN` is the sole/authoritative entry point for identifying the order's production level or all SAP operation Work Centers.  
   **Correct:** it is one planning projection with verified columns; a bounded query may be empty. SAP Work Center classification must be resolved from the SAP Production Order's operation/Work Center evidence.
2. **Superseded:** use the excluded legacy-named production-plan view as a fallback when `V_PRODUCTION_PLAN` is empty.  
   **Correct:** that fallback proposal is withdrawn. Do not switch to excluded legacy-named objects; follow the approved source/allowlist policy.
3. **Superseded:** SAP routing and MES routing can be compared as if both define the same station path.  
   **Correct:** Work Center classification, SAP operation/routing context, Part-level shared/standard MES Routing, SO-level planned route and actual execution are five separate evidence layers.
4. **Not established:** ARBPL, ARBID and WORK_CENTER_NO are interchangeable. Schema presence alone does not prove equivalence.
5. **Not established:** any specific Work Center code maps to SMD/SMT, MI or Final Assembly. No local code mapping is approved until business-row and reference evidence is captured.

Historical documents may remain for audit, but agents must follow this document when conflicts exist.

## 6. Evidence labels

Use these labels consistently:

- `USER_CONFIRMED_RULE`: business rule explicitly confirmed by the user.
- `SCHEMA_VERIFIED`: metadata/column existence verified; does not prove business rows or semantics.
- `LIVE_ROWS_VERIFIED_FOR_SCOPE`: bounded live rows observed with exact filters, grain, timestamp and completeness.
- `MAPPING_VERIFIED`: Work Center-to-production-level mapping supported by source rows and independent validation.
- `MES_ROUTE_VERIFIED`: applicable MES route/revision and station sequence verified.
- `EXECUTION_VERIFIED_FOR_SCOPE`: actual station/test/rework events verified through the correct order/unit scope.
- SCOPE_MISMATCH: returned rows do not match the exact requested ORDER_NO; reject them and expose no foreign rows as the SO plan.
- CANDIDATE, UNVERIFIED, NOT_FOUND_IN_THIS_SCOPE, TIMEOUT, BLOCKED: retain uncertainty; never silently promote.

## 7. Code and agent contract

- Keep SAP Work Center classification separate from SAP operation routing context and MES Routing in tool outputs, typed models, reports and tests.
- Prefer one canonical resolver/service for the shared classification contract; do not duplicate Work Center mapping rules in prompts, tool descriptions and independent agents.
- Agents should consume this canonical policy and call semantic tools; they must not independently invent SQL joins or local mappings.
- The SAP operation/work-center resolver must preserve multiple rows and operation grain. It must not collapse a production order to one Work Center without a verified business rule.
- The SO-level V_PRODUCTION_PLAN resolver must post-validate every returned ORDER_NO against the exact requested order after safe zero-padding normalization. Missing or foreign ORDER_NO rows are rejected with status SCOPE_MISMATCH; they are not exposed as planned-route rows and are not reported as query errors or empty results.
- Do not implement a production-level mapping table or hard-code Work Center prefixes until the local mapping is verified.
- All production reads remain read-only through the approved unified MES MCP query path. SAP ES discovery must use the registered MES MCP ES search tool and its declared snapshot/scope. Never access Oracle, SAP or Elasticsearch through direct clients.

## 8. Next evidence required

1. ~~Verify the schema and bounded rows of TRACE.SAP_WORK_CENTER and any mapping/reference objects.~~ **COMPLETE** — schema verified (9 cols, WORK_CENTER_NO PK), 4 bounded rows returned for WERKS=6730. No level-code column; requires plant reference data.
2. ~~Extend bounded live operation/Work Center evidence to SO 1030248 / Part 20007381, using exact AUFNR and WERKS and the approved read-only MCP path.~~ **COMPLETE** — 6 operations VERIFIED-LIVE, matching VPP scope guard (0 mismatches).
3. ~~Reconcile AUFNR, operation, WERKS, WORK_CENTER_NO, ARBPL, ARBID and KTEXT without assuming aliases.~~ **COMPLETE** — AUFNR=000001030248, WERKS=6730 confirmed across SAP_OPERATION_LIST and VPP.
4. Verify the local Work Center-to-production-level mapping from reference data or user-confirmed plant configuration. — **UNVERIFIED**: no explicit level-code column in TRACE.SAP_WORK_CENTER; descriptions only (Final Assembly 0, Testing 0, Packing 0, ATE 0).
5. ~~Resolve the station-name dictionary for STATION_ID 1, 41, 7, 8, 10, 20 and 11 using verified metadata and exact identifiers.~~ **COMPLETE** — TRACE.STATION NOT_FOUND for requested IDs; ROUTING_STATION lacks STATION_ID FK (structural gap).
6. ~~Verify whether any SO-specific route revision/effectivity relationship exists between Part-level ROUTING (CONTRACT=0, REVISION=1) and the VPP plan (CONTRACT=7); do not infer equivalence from the current rows.~~ **COMPLETE** — confirmed mismatch: ROUTING CONTRACT='0' vs VPP CONTRACT='7'; no structural link established between them.
7. ~~Add further canonical resolver behavior and tests only after the data grain and mapping semantics are established.~~ Pending.
8. ~~Independently resolve actual station execution for the same order/genealogy population.~~ Pending (out of scope for this task — actual execution events not queried).

### Evidence closure summary (2026-11-26)

- **Gap 1** (Work Center mapping): VERIFIED rows but UNVERIFIED mapping — no level-code column in TRACE.SAP_WORK_CENTER.
- **Gap 2** (Station names): NOT_FOUND in TRACE.STATION; ROUTING_STATION lacks STATION_ID FK — structural gap identified.
- **Gap 3** (SO caller vs FG route): VERIFIED as separate; VPP scope guard passed with 0 mismatches.
- **Gap 4** (Revision/effectivity): CONTRACT mismatch confirmed (0 vs 7); no structural link established.

### Historical production-row access gate — superseded 2026-11-25

At the 2026-11-16 code review, TRACE.SAP_OPERATION_LIST was not present in the then-current ALLOWED_TABLE_PREFIXES, and only schema metadata had been verified. That was the policy/evidence state at that time.

The blanket hold was superseded by the user's 2026-11-25 project-wide re-enablement of live SAP/S/4 read-only access and the approved live MES MCP read-only workflow. On 2026-11-26, bounded SAP_OPERATION_LIST, V_PRODUCTION_PLAN and TRACE.ROUTING business rows were returned through approved semantic/read-only MCP tools for exact SO/Part scopes documented above. Do not use the 2026-11-16 gate as a current prohibition.

Current restrictions remain: no direct DB/SQL*Plus/SAP/ES clients, no MCP bypass, no DML/DDL or production writes, no unbounded queries, and no service/configuration/credential changes without separate authorization. Work Center-to-level mapping and SO-specific route effectivity remain UNVERIFIED.
