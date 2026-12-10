"""Bounded source-scope contracts for Material Readiness mining.

Each contract defines the verified columns, cursor columns, query template, and
safety notes for one SAP or MES object.  Contracts are pure data; the worker and
ES client use them to build safe queries and index rows with deterministic IDs.

Safety rules enforced by callers:
- Never join PO-to-order on MATNR alone; always use document-item keys (EBELN/EBELP, BANFN/BNFPO).
- Preserve grain/document/item keys per row type.
- Record source_updated_at separate from indexed_at and track per-source status/completeness.

"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SourceScope:
    """One bounded research scope for a SAP/MES object."""
    name: str
    """Canonical object name (SAPSR3.<NAME>@S4 or MES table)."""
    verified_columns: tuple[str, ...]
    """Columns verified against dictionary metadata; used in SELECT list and ORDER BY."""
    cursor_columns: tuple[str, ...]
    """Deterministic composite keyset columns (must be a subset of verified_columns)."""
    query_template: str
    """Parameterised SQL template with named binds (:bind) and deterministic ORDER BY."""
    base_binds: dict = field(default_factory=dict)
    """Static bind values that apply to every page."""
    id_fields: tuple[str, ...] | None = None
    """Fields used as the ES document ID (falls back to verified_columns)."""
    safety_notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Production-order demand and supply chain scopes
# ---------------------------------------------------------------------------

RESB_SCOPE = SourceScope(
    name="SAPSR3.RESB@S4",
    verified_columns=("MANDT", "RSNUM", "RSPOS", "RSART", "MATNR", "BDART", "MEINS", "BDMNG", "ENMNG", "BDTER", "XLOEK"),
    cursor_columns=("MANDT", "RSNUM", "RSPOS", "RSART"),
    query_template="SELECT MANDT, RSNUM, RSPOS, RSART, MATNR, BDART, MEINS, BDMNG, ENMNG, BDTER, XLOEK FROM SAPSR3.RESB@S4 WHERE AUFNR = :aufnr AND _snapshot_id.keyword = :_snapshot ORDER BY MANDT ASC, RSNUM ASC, RSPOS ASC, RSART ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "RSNUM", "RSPOS", "RSART"),
)

EBAN_SCOPE = SourceScope(
    name="SAPSR3.EBAN@S4",
    verified_columns=("MANDT", "BANFN", "BNFPO", "MATNR", "MENGE", "MEINS", "PREIS", "PEINH", "BPRIO"),
    cursor_columns=("MANDT", "BANFN", "BNFPO"),
    query_template="SELECT MANDT, BANFN, BNFPO, MATNR, MENGE, MEINS, PREIS, PEINH, BPRIO FROM SAPSR3.EBAN@S4 WHERE _snapshot_id.keyword = :_snapshot AND MATNR = :matnr ORDER BY MANDT ASC, BANFN ASC, BNFPO ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "BANFN", "BNFPO"),
)

EKKO_SCOPE = SourceScope(
    name="SAPSR3.EKKO@S4",
    verified_columns=("MANDT", "EBELN", "AEDAT", "LIFNR", "BSART", "BUKRS", "EKORG", "EKGRP"),
    cursor_columns=("MANDT", "EBELN"),
    query_template="SELECT MANDT, EBELN, AEDAT, LIFNR, BSART, BUKRS, EKORG, EKGRP FROM SAPSR3.EKKO@S4 WHERE _snapshot_id.keyword = :_snapshot ORDER BY MANDT ASC, EBELN ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "EBELN"),
)

EKPO_SCOPE = SourceScope(
    name="SAPSR3.EKPO@S4",
    verified_columns=("MANDT", "EBELN", "EBELP", "MATNR", "MENGE", "MEINS", "NETPR", "PEINH", "LIFNR"),
    cursor_columns=("MANDT", "EBELN", "EBELP"),
    query_template="SELECT MANDT, EBELN, EBELP, MATNR, MENGE, MEINS, NETPR, PEINH, LIFNR FROM SAPSR3.EKPO@S4 WHERE _snapshot_id.keyword = :_snapshot ORDER BY MANDT ASC, EBELN ASC, EBELP ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "EBELN", "EBELP"),
)

EKET_SCOPE = SourceScope(
    name="SAPSR3.EKET@S4",
    verified_columns=("MANDT", "EBELN", "EBELP", "ETENR", "EINDT", "BEDAT", "MENGE", "MEINS"),
    cursor_columns=("MANDT", "EBELN", "EBELP", "ETENR"),
    query_template="SELECT MANDT, EBELN, EBELP, ETENR, EINDT, BEDAT, MENGE, MEINS FROM SAPSR3.EKET@S4 WHERE _snapshot_id.keyword = :_snapshot ORDER BY MANDT ASC, EBELN ASC, EBELP ASC, ETENR ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "EBELN", "EBELP", "ETENR"),
)

EKES_SCOPE = SourceScope(
    name="SAPSR3.EKES@S4",
    verified_columns=("MANDT", "EBELN", "EBELP", "ETENS", "LFART", "EINDT", "MENGE", "MEINS"),
    cursor_columns=("MANDT", "EBELN", "EBELP", "ETENS"),
    query_template="SELECT MANDT, EBELN, EBELP, ETENS, LFART, EINDT, MENGE, MEINS FROM SAPSR3.EKES@S4 WHERE _snapshot_id.keyword = :_snapshot ORDER BY MANDT ASC, EBELN ASC, EBELP ASC, ETENS ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "EBELN", "EBELP", "ETENS"),
)

EKBE_SCOPE = SourceScope(
    name="SAPSR3.EKBE@S4",
    verified_columns=("MANDT", "EBELN", "EBELP", "ZEKKN", "VGABE", "GJAHR", "BELNR", "BUZEI",
                      "AWTYP", "AWKEY", "SHKZG", "DMBTR", "DATUV"),
    cursor_columns=("MANDT", "EBELN", "EBELP", "ZEKKN", "VGABE", "GJAHR", "BELNR", "BUZEI"),
    query_template="SELECT MANDT, EBELN, EBELP, ZEKKN, VGABE, GJAHR, BELNR, BUZEI, AWTYP, AWKEY, SHKZG, DMBTR, DATUV FROM SAPSR3.EKBE@S4 WHERE _snapshot_id.keyword = :_snapshot ORDER BY MANDT ASC, EBELN ASC, EBELP ASC, ZEKKN ASC, VGABE ASC, GJAHR ASC, BELNR ASC, BUZEI ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "EBELN", "EBELP", "ZEKKN", "VGABE", "GJAHR", "BELNR", "BUZEI"),
)

# ---------------------------------------------------------------------------
# Stock and batch scopes (MARD/MCHB — plant-level vs. batch-level stock)
# ---------------------------------------------------------------------------

MARD_SCOPE = SourceScope(
    name="SAPSR3.MARD@S4",
    verified_columns=("MANDT", "MATNR", "WERKS", "LGORT", "LABST", "INSME", "SPRME", "SPEME"),
    cursor_columns=("MANDT", "MATNR", "WERKS", "LGORT"),
    query_template="SELECT MANDT, MATNR, WERKS, LGORT, LABST, INSME, SPRME, SPEME FROM SAPSR3.MARD@S4 WHERE _snapshot_id.keyword = :_snapshot AND MATNR IN (:matnr_list) ORDER BY MANDT ASC, MATNR ASC, WERKS ASC, LGORT ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "MATNR", "WERKS", "LGORT"),
)

MCHB_SCOPE = SourceScope(
    name="SAPSR3.MCHB@S4",
    verified_columns=("MANDT", "MATNR", "WERKS", "LGORT", "CHARG", "INSME", "SPRME", "SPEME", "VERPR"),
    cursor_columns=("MANDT", "MATNR", "WERKS", "LGORT", "CHARG"),
    query_template="SELECT MANDT, MATNR, WERKS, LGORT, CHARG, INSME, SPRME, SPEME, VERPR FROM SAPSR3.MCHB@S4 WHERE _snapshot_id.keyword = :_snapshot AND MATNR IN (:matnr_list) ORDER BY MANDT ASC, MATNR ASC, WERKS ASC, LGORT ASC, CHARG ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "MATNR", "WERKS", "LGORT", "CHARG"),
)

# ---------------------------------------------------------------------------
# Quality Management scopes (QALS/QAVE/QAMB — inspection lots and usage decisions)
# ---------------------------------------------------------------------------

QALS_SCOPE = SourceScope(
    name="SAPSR3.QALS@S4",
    verified_columns=("MANDANT", "PRUEFLOS", "MATERIAL", "WERKS", "LOSUNG", "GAMNG"),
    cursor_columns=("MANDANT", "PRUEFLOS"),
    query_template="SELECT MANDANT, PRUEFLOS, MATERIAL, WERKS, LOSUNG, GAMNG FROM SAPSR3.QALS@S4 WHERE _snapshot_id.keyword = :_snapshot AND MATERIAL = :matnr ORDER BY MANDANT ASC, PRUEFLOS ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDANT", "PRUEFLOS"),
)

QAVE_SCOPE = SourceScope(
    name="SAPSR3.QAVE@S4",
    verified_columns=("MANDANT", "PRUEFLOS", "KZART", "ZAEHLER", "USAGE_DECISION_CODE", "USAGE_DECISION_DATE"),
    cursor_columns=("MANDANT", "PRUEFLOS", "KZART", "ZAEHLER"),
    query_template="SELECT MANDANT, PRUEFLOS, KZART, ZAEHLER, USAGE_DECISION_CODE, USAGE_DECISION_DATE FROM SAPSR3.QAVE@S4 WHERE _snapshot_id.keyword = :_snapshot ORDER BY MANDANT ASC, PRUEFLOS ASC, KZART ASC, ZAEHLER ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDANT", "PRUEFLOS", "KZART", "ZAEHLER"),
)

QAMB_SCOPE = SourceScope(
    name="SAPSR3.QAMB@S4",
    verified_columns=("MANDANT", "PRUEFLOS", "ZAEHLER", "SELECTED_SET_CODE", "POSTING_DATE"),
    cursor_columns=("MANDANT", "PRUEFLOS", "ZAEHLER"),
    query_template="SELECT MANDANT, PRUEFLOS, ZAEHLER, SELECTED_SET_CODE, POSTING_DATE FROM SAPSR3.QAMB@S4 WHERE _snapshot_id.keyword = :_snapshot ORDER BY MANDANT ASC, PRUEFLOS ASC, ZAEHLER ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDANT", "PRUEFLOS", "ZAEHLER"),
)

# ---------------------------------------------------------------------------
# Special stock scopes (customer/vendor — MSKU/MSLB)
# ---------------------------------------------------------------------------

MSKU_SCOPE = SourceScope(
    name="SAPSR3.MSKU@S4",
    verified_columns=("MANDT", "MATNR", "WERKS", "KUNNR", "LGORT", "UMSAT"),
    cursor_columns=("MANDT", "MATNR", "WERKS", "KUNNR"),
    query_template="SELECT MANDT, MATNR, WERKS, KUNNR, LGORT, UMSAT FROM SAPSR3.MSKU@S4 WHERE _snapshot_id.keyword = :_snapshot AND MATNR IN (:matnr_list) ORDER BY MANDT ASC, MATNR ASC, WERKS ASC, KUNNR ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "MATNR", "WERKS", "KUNNR"),
)

MSLB_SCOPE = SourceScope(
    name="SAPSR3.MSLB@S4",
    verified_columns=("MANDT", "MATNR", "WERKS", "LIFNR", "LGORT", "UMSAT"),
    cursor_columns=("MANDT", "MATNR", "WERKS", "LIFNR"),
    query_template="SELECT MANDT, MATNR, WERKS, LIFNR, LGORT, UMSAT FROM SAPSR3.MSLB@S4 WHERE _snapshot_id.keyword = :_snapshot AND MATNR IN (:matnr_list) ORDER BY MANDT ASC, MATNR ASC, WERKS ASC, LIFNR ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "MATNR", "WERKS", "LIFNR"),
)

# ---------------------------------------------------------------------------
# Production-order bridge scopes (AFKO/AFPO — order lifecycle and component items)
# ---------------------------------------------------------------------------

AFKO_SCOPE = SourceScope(
    name="SAPSR3.AFKO@S4",
    verified_columns=("MANDT", "AUFNR", "OBJNR", "PLNBEZ1", "WERKS", "AUART", "GLTRP", "GSTRP"),
    cursor_columns=("MANDT", "AUFNR"),
    query_template="SELECT MANDT, AUFNR, OBJNR, PLNBEZ1, WERKS, AUART, GLTRP, GSTRP FROM SAPSR3.AFKO@S4 WHERE _snapshot_id.keyword = :_snapshot AND AUFNR = :aufnr ORDER BY MANDT ASC, AUFNR ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "AUFNR"),
)

AFPO_SCOPE = SourceScope(
    name="SAPSR3.AFPO@S4",
    verified_columns=("MANDT", "AUFNR", "POSNR", "PLNBEZ1", "MENGE", "MEINS", "FRGKZ"),
    cursor_columns=("MANDT", "AUFNR", "POSNR"),
    query_template="SELECT MANDT, AUFNR, POSNR, PLNBEZ1, MENGE, MEINS, FRGKZ FROM SAPSR3.AFPO@S4 WHERE _snapshot_id.keyword = :_snapshot AND AUFNR = :aufnr ORDER BY MANDT ASC, AUFNR ASC, POSNR ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "AUFNR", "POSNR"),
)

# ---------------------------------------------------------------------------
# Material document scopes (MATDOC — GR/reversal history from indexed data)
# ---------------------------------------------------------------------------

MATDOC_SCOPE = SourceScope(
    name="SAPSR3.MATDOC@S4",
    verified_columns=("MANDT", "KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6", "MBLNR", "MJAHR", "ZEILE", "LINE_ID", "PARENT_ID", "RECORD_TYPE"),
    cursor_columns=("MANDT", "KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6"),
    query_template="SELECT MANDT, RAWTOHEX(KEY1) AS KEY1, RAWTOHEX(KEY2) AS KEY2, RAWTOHEX(KEY3) AS KEY3, RAWTOHEX(KEY4) AS KEY4, RAWTOHEX(KEY5) AS KEY5, RAWTOHEX(KEY6) AS KEY6, MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID, RECORD_TYPE FROM SAPSR3.MATDOC@S4 WHERE _snapshot_id.keyword = :_snapshot AND MATNR IN (:matnr_list) ORDER BY MANDT ASC, KEY1 ASC, KEY2 ASC, KEY3 ASC, KEY4 ASC, KEY5 ASC, KEY6 ASC FETCH FIRST :lim ROWS ONLY",
    base_binds={},
    id_fields=("MANDT", "KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6"),
)

# ---------------------------------------------------------------------------
# Scope registry (ordered by Material Readiness discovery order)
# ---------------------------------------------------------------------------

ALL_SCOPES: tuple[SourceScope, ...] = (
    # 1. Production-order demand and lifecycle
    RESB_SCOPE,
    AFKO_SCOPE,
    AFPO_SCOPE,
    # 2. Stock and eligibility
    MARD_SCOPE,
    MCHB_SCOPE,
    MSKU_SCOPE,
    MSLB_SCOPE,
    # 3. Quality management
    QALS_SCOPE,
    QAVE_SCOPE,
    QAMB_SCOPE,
    # 4. Procurement chain (component -> PR -> PO -> schedule/confirmation -> receipt)
    EBAN_SCOPE,
    EKKO_SCOPE,
    EKPO_SCOPE,
    EKET_SCOPE,
    EKES_SCOPE,
    EKBE_SCOPE,
    MATDOC_SCOPE,
)

# ---------------------------------------------------------------------------
# Safety policy notes attached to each scope
# ---------------------------------------------------------------------------

PROHIBITED_JOIN_RULES: dict[str, list[str]] = {
    "EKPO": ["Never join by MATNR alone. Use EBELN/EBELP from parent scope."],
    "EBAN": ["Never join by MATNR alone. Use BANFN/BNFPO from RESB demand."],
    "EKET": ["Join only via verified EBELN/EBELP keys from EKPO; never MATNR."],
    "EKES": ["Join only via verified EBELN/EBELP keys from EKPO; never MATNR."],
    "EKBE": ["Join only via AWKEY (AWTYP/AWKEY) from EKPO; never MATNR."],
}
