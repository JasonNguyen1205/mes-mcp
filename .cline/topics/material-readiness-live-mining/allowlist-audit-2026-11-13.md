# Material Readiness SAP Allowlist Coverage Audit — 2026-11-13

Scope: static inspection of src/mes_mcp/guardrails.py::ALLOWED_TABLE_PREFIXES, src/mes_mcp/connectors/sap_oracle.py::SAP_OBJECTS, and the actual validator call in src/mes_mcp/tools/sap.py::oracle_mes_read_only_query_tool. No source access or production data query is performed by this audit.

## Important distinction

- SAP_OBJECTS is the object set passed to _validate_sap_source(..., SAP_OBJECTS) by the unified oracle_mes_read_only_query registration.
- ALLOWED_TABLE_PREFIXES is a separate guardrail/configuration catalog. Repository search found no runtime consumer other than its exposure in the guardrail config/status response; it is not the object set passed to the unified SAP query validator.
- Membership in either list is not proof that the live SAP object exists, that its columns are active, or that a join/field has verified business semantics.
- Do not infer query permission from ALLOWED_TABLE_PREFIXES alone. All SAP reads still require the exact approved Local Cline bridge, unified read-only query path, @S4, binds, bounded scope, and active metadata/column verification.
- The three names below in the prefix catalog but not in SAP_OBJECTS are not automatically authorized for SAP business-row reads.

## Coverage matrix

| Evidence group | Candidate object | SAP_OBJECTS | ALLOWED_TABLE_PREFIXES | Current evidence / decision |
|---|---|---:|---:|---|
| Production order | AFPO | Yes | Yes | Existing candidate; live metadata verified in prior project evidence |
| Production order | AFKO | Yes | Yes | Existing candidate; live metadata verified in prior project evidence |
| Production order | AUFK | Yes | Yes | Existing candidate; identity cross-check only |
| Component demand | RESB | Yes | Yes | Existing candidate; active demand source |
| Component demand | RESBD | No | Yes | Prefix entry is not query authorization; leave outside business query allowlist |
| Material master | MARA | Yes | Yes | Existing candidate |
| Material plant | MARC | Yes | Yes | Existing candidate |
| Storage-location stock | MARD | Yes | Yes | Existing candidate |
| Batch stock | MCHB | Yes | Yes | Existing candidate |
| Customer special stock | MSKU | Yes | Yes | Existing candidate |
| Vendor special stock | MSLB | Yes | Yes | Existing candidate |
| Purchasing info record | EINE | No | Yes | Prefix entry is not query authorization; leave outside business query allowlist |
| Purchase requisition | EBAN | Yes | Yes | Existing candidate |
| PO history | EKBE | Yes | Yes | Existing candidate |
| PO header | EKKO | Yes | Yes | Existing candidate |
| PO item | EKPO | Yes | Yes | Existing candidate |
| PO account assignment | EBKN | Yes | Yes | Existing candidate |
| PO schedule | EKET | Yes | No | Candidate in SAP_OBJECTS; DDIC verification task pending |
| PO confirmation | EKES | Yes | No | Candidate in SAP_OBJECTS; DDIC verification task pending |
| PO account assignment | EKKN | Yes | No | Candidate in SAP_OBJECTS; DDIC verification task pending |
| Order confirmation | AFRU | Yes | Yes | Existing candidate |
| Material documents | MATDOC | Yes | Yes | Existing candidate |
| Compatibility material docs | MSEG | Yes | Yes | Existing candidate; compatibility source |
| Inspection lots | QALS | Yes | Yes | Existing candidate |
| Usage decisions | QAVE | Yes | Yes | Existing candidate |
| QM-material-document link | QAMB | Yes | Yes | Existing candidate |
| Material UOM | MARM | Yes | Yes | Existing candidate |
| Global UOM | T006 | Yes | Yes | Existing candidate |
| UOM text | T006A | Yes | No | Candidate in SAP_OBJECTS; not in required prefix set above |
| Movement-type text | T156T | Yes | Yes | Existing candidate |
| Special procurement | T460A | Yes | Yes | Existing candidate |
| Special procurement text | T460T | Yes | Yes | Existing candidate |
| Client/logical-system reference | T000 | No | Yes | Reference candidate; not SAP_OBJECTS business-row authorization |
| BOM assignment | MAST | Yes | No | Live DD03L active metadata verified in task task-b522cca36dfb; exact fields STLAN/STLAL/LOSVN/LOSBS |
| Production version | MKAL | Yes | No | DD03L active metadata verified in prior project checkpoint; verify current fields before use |
| BOM header | STKO | Yes | No | DD03L active metadata verified in prior project checkpoint; verify current fields before use |
| BOM alternative/node selection | STAS | Yes | No | DD03L active metadata verified in prior project checkpoint; verify current fields before use |
| BOM item | STPO | Yes | No | DD03L active metadata verified in prior project checkpoint; verify current fields before use |

## Static counts

- SAP_OBJECTS: 75 names.
- ALLOWED_TABLE_PREFIXES: 67 prefixes.
- Required candidate set audited above: 38 objects.
- In SAP_OBJECTS: 35/38. Not present: EINE, RESBD, T000.
- Prefix-covered before this change: 30/38. The eight gaps were EKET, EKES, EKKN, MAST, MKAL, STAS, STKO, STPO.
- Prefix-covered after this change: 38/38.
- Prefix-covered but not in SAP_OBJECTS: EINE, RESBD, T000; these remain excluded from the SAP business-row allowlist.

## Live metadata evidence recorded during this run

1. Authenticated Local Cline task task-b522cca36dfb called only local-cline__mes_read_only_query with a bound DD03L query for MAST fields. Four of four requested fields were returned active:
   - STLAN position 4, CHAR(1), data element/domain STLAN.
   - STLAL position 6, CHAR(2), data element ALTNR.
   - LOSVN position 7, QUAN(13,3), data element/domain MENG13.
   - LOSBS position 8, QUAN(13,3), data element/domain MENG13.
2. Authenticated Local Cline task task-5bcd43c95c21 called only local-cline__mes_read_only_query against DD03T for English labels of MAST.LOSVN/LOSBS. It returned zero rows (NOT_FOUND, exact page exhausted, scope_complete=false). This is not evidence that fields are absent and does not change the DD03L result.
3. MAST LOSVN/LOSBS meanings as lower/upper lot-size bounds are supported by SAP field documentation and SAP Help selection documentation. The special meaning of a live MAST value pair 0.000/0.000 in this system remains UNVERIFIED. Do not treat it as unlimited, wildcard, or no restriction.
4. DDIC3VI remains UNVERIFIED after the exact approved path rejected the earlier query with ORA-00942 / ORA-02063. Do not broaden searches or bypass metadata/object allowlists.

## Next allowlist decision

Do not add EINE, RESBD, or T000 to SAP_OBJECTS from this audit. Do not treat prefix coverage as business-row authorization. The eight prefix gaps may be added only after the single bounded DD03L verification task returns active metadata for each object; then add exact names with provenance comments and regression coverage. If any table has no active metadata rows or the query is rejected, leave it out and document the exact result.


## Follow-up: active DDIC aggregate verification and catalog repair

Authenticated Local Cline task task-7bb9ea3bc99e used only local-cline__mes_read_only_query for a bounded active-DD03L aggregate across the eight prefix gaps. It returned eight groups, result_status VERIFIED, count 8, page_exhausted=true, scope_complete=false (the tool leaves caller-managed scope completion false):
- EKES: 52 columns, 4 key fields
- EKET: 96 columns, 4 key fields
- EKKN: 86 columns, 4 key fields
- MAST: 14 columns, 6 key fields
- MKAL: 57 columns, 4 key fields
- STAS: 22 columns, 6 key fields
- STKO: 39 columns, 5 key fields
- STPO: 159 columns, 5 key fields

Active DDIC presence was verified for all eight exact names. This does not verify every join column or business semantics. Added only these eight exact names to ALLOWED_TABLE_PREFIXES with dated provenance comments and regression coverage. SAP_OBJECTS was not broadened; all eight were already members. EINE, RESBD and T000 remain outside SAP_OBJECTS.
