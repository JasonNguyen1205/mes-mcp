"""Source-contract definitions for Material Readiness evidence streams.

Each contract declares the verified columns, grain (business key), and
evidence-gate notes that must be enforced when a source is queried through
oracle_mes_read_only_query.  Contracts are read-only data; they do not
execute queries or reach out to SAP/MES at all.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Mapping, Sequence


@dataclass(frozen=True)
class SourceContract:
    """Immutable contract for one SAP source object used in MR evidence."""

    object_name: str
    verified_columns: tuple[str, ...]
    grain_key: tuple[str, ...]  # deterministic composite key for idempotent indexing
    client_mandt: str | None = "500"  # default to approved client; override per-scope
    plant_scope: tuple[str, ...] | None = None
    required_evidence_gates: list[GateNote] = field(default_factory=list)

    def validate_page_size(self, page_size: int) -> bool:
        """Return True if page_size is within an acceptable bounded range."""
        return isinstance(page_size, int) and not isinstance(page_size, bool) and 1 <= page_size <= 5_000


@dataclass(frozen=True)
class GateNote:
    """One evidence-gate rule that must be checked before a read completes."""

    gate_name: str
    required_before: Sequence[str] = ()
    note: str = ""


# ---------------------------------------------------------------------------
# Contracts for every source object in the MR supply pipeline.
# ---------------------------------------------------------------------------

CONTRACTS_BY_OBJECT: Mapping[str, SourceContract] = {
    # Production-order component demand (RESB)
    "RESB": SourceContract(
        object_name="RESB",
        verified_columns=("MANDT", "RSNUM", "RSPOS", "RSART", "MATNR", "MEINS", "BDMNG",
                          "ENMNG", "KZEAR", "LOEKZ", "BEDAT", "BSTAE"),
        grain_key=("MANDT", "RSNUM", "RSPOS", "RSART"),
        plant_scope=("6730",),
        required_evidence_gates=[
            GateNote(
                gate_name="RESB_GRAIN_PRESERVED",
                note=(
                    "Grain is MANDT + RSNUM + RSPOS + RSART per order-level reservation. "
                    "Do not aggregate across different RSNUM values without preserving each row."
                ),
            ),
            GateNote(
                gate_name="FULLY_ISSUED_ROWS_INCLUDED",
                note=(
                    "Include all rows regardless of KZEAR (withdrawal) or LOEKZ (deletion). "
                    "KZEAR=X means fully issued; ENMNG=BDMNG also indicates full issue."
                ),
            ),
        ],
    ),

    # Purchase requisition items (EBAN)
    "EBAN": SourceContract(
        object_name="EBAN",
        verified_columns=("MANDT", "BANFN", "BNFPO", "MATNR", "WERKS", "LGORT",
                          "MENGE", "MEINS", "LFDAT", "LOEKZ", "STATU", "FRGKZ"),
        grain_key=("MANDT", "BANFN", "BNFPO"),
        required_evidence_gates=[
            GateNote(
                gate_name="EBAN_DELETED_SEPARATELY_TRACKED",
                note=(
                    "LOEKZ (deletion flag) is a status indicator only; do not filter it out. "
                    "Track deleted vs active rows separately."
                ),
            ),
        ],
    ),

    # Purchase order header + item (EKKO / EKPO)
    "EKKO": SourceContract(
        object_name="EKKO",
        verified_columns=("MANDT", "EBELN", "BUKRS", "BSTYP", "BSART", "LOEKZ",
                          "LIFNR", "BEDAT", "WAERS"),
        grain_key=("MANDT", "EBELN"),
    ),

    "EKPO": SourceContract(
        object_name="EKPO",
        verified_columns=("MANDT", "EBELN", "EBELP", "MATNR", "WERKS", "LGORT",
                          "MENGE", "MEINS", "LOEKZ", "ELIKZ", "RETPO", "PSTYP",
                          "BANFN", "BNFPO", "KNTTP"),
        grain_key=("MANDT", "EBELN", "EBELP"),
        required_evidence_gates=[
            GateNote(
                gate_name="NO_PO_TO_ORDER_JOIN_ON_MATNR",
                note=(
                    "Never join PO to production order on MATNR alone. Use verified "
                    "EBAN→AFPO bridge or direct AUFNR/RESB linkage only."
                ),
            ),
        ],
    ),

    # PO account assignment (EKKN) — the explicit PO-item-to-order allocation bridge.
    "EKKN": SourceContract(
        object_name="EKKN",
        verified_columns=("MANDT", "EBELN", "EBELP", "ZEKKN", "AUFNR",
                          "PS_PSP_PNR", "KOSTL", "SAKTO", "MENGE", "VPROZ"),
        grain_key=("MANDT", "EBELN", "EBELP", "ZEKKN"),
        required_evidence_gates=[
            GateNote(
                gate_name="EKKN_ORDER_ALLOCATION_EXPLICIT",
                note=(
                    "Use AUFNR on the account-assignment row to establish a PO-item-to-order "
                    "allocation. Preserve ZEKKN splits and VPROZ/MENGE; a PO material match "
                    "or an empty EKKN result does not establish order allocation."
                ),
            ),
        ],
    ),

    # Schedule lines (EKET)
    "EKET": SourceContract(
        object_name="EKET",
        verified_columns=("MANDT", "EBELN", "EBELP", "ETENR", "EINDT", "MENGE",
                          "WEMNG", "GLMNG", "ELDAT"),
        grain_key=("MANDT", "EBELN", "EBELP", "ETENR"),
    ),

    # Confirmations (EKES)
    "EKES": SourceContract(
        object_name="EKES",
        verified_columns=("MANDT", "EBELN", "EBELP", "ETENS", "EBTYP", "EINDT",
                          "MENGE", "DABMG", "ESTKZ"),
        grain_key=("MANDT", "EBELN", "EBELP", "ETENS"),
    ),

    # Accounting document items (EKBE) — GR/reversal/inf-loop history
    "EKBE": SourceContract(
        object_name="EKBE",
        verified_columns=("MANDT", "BELNR", "GJAHR", "BUZEI", "VGABE", "BUDAT",
                          "BWART", "MENGE", "SHKZG", "WRBTR"),
        grain_key=("MANDT", "BELNR", "GJAHR", "BUZEI"),
    ),

    # Material document items (MATDOC) — MR-enriched variant of MSEG+MKPF
    "MATDOC": SourceContract(
        object_name="MATDOC",
        verified_columns=("MANDT", "KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6",
                          "MATNR", "WERKS", "LGORT", "CHARG", "BUDAT", "MBLNR",
                          "MJAHR", "ZEILE", "LINE_ID", "PARENT_ID", "RECORD_TYPE",
                          "BWART", "SHKZG", "MENGE"),
        grain_key=("MANDT", "KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6"),
        required_evidence_gates=[
            GateNote(
                gate_name="MATDOC_GR_REVERSAL_LINKED",
                note=(
                    "Link GR to reversal via BWART + SHKZG on the same MBLNR/MJAHR. "
                    "Complementary records (e.g., MDOC and MDOC_CP rows for the same "
                    "document item) must not overwrite each other."
                ),
            ),
        ],
    ),

    # Plant-level stock (MARD)
    "MARD": SourceContract(
        object_name="MARD",
        verified_columns=("MANDT", "MATNR", "WERKS", "LGORT", "LABST", "INSME",
                          "SPEME"),  # SPEME = special-stock stock-in-transfer qty (MARD)
        grain_key=("MANDT", "MATNR", "WERKS", "LGORT"),
    ),

    # Batch-level stock (MCHB)
    "MCHB": SourceContract(
        object_name="MCHB",
        verified_columns=("MANDT", "MATNR", "WERKS", "LGORT", "CHARG", "CLABS",
                          "CINSM", "CSPEM"),
        grain_key=("MANDT", "MATNR", "WERKS", "LGORT", "CHARG"),
    ),

    # Quality inspection lots (QALS)
    "QALS": SourceContract(
        object_name="QALS",
        verified_columns=("MANDANT", "PRUEFLOS", "MATNR", "WERK", "CHARG", "ART",
                          "AUFNR", "EBELN", "EBELP"),
        grain_key=("MANDANT", "PRUEFLOS"),
    ),

    # Quality usage decisions (QAVE) — raw decision codes only
    "QAVE": SourceContract(
        object_name="QAVE",
        verified_columns=("MANDANT", "PRUEFLOS", "KZART", "ZAEHLER", "VKATART", "VWERKS",
                          "VAUSWAHLMG", "VCODEGRP", "VCODE"),
        grain_key=("MANDANT", "PRUEFLOS", "KZART", "ZAEHLER"),
        required_evidence_gates=[
            GateNote(
                gate_name="QAVE_RAW_CODES_ONLY",
                note=(
                    "Raw category/status codes do not prove quality release. "
                    "Do not infer READY/RELEASE from VCODE/VBEWERTUNG alone."
                ),
            ),
        ],
    ),

    # Quality document linkage (QAMB) — links QALS to MATDOC/MSEG items
    "QAMB": SourceContract(
        object_name="QAMB",
        verified_columns=("MANDANT", "PRUEFLOS", "ZAEHLER", "MBLNR", "MJAHR",
                          "ZEILE"),
        grain_key=("MANDANT", "PRUEFLOS", "ZAEHLER"),
        required_evidence_gates=[
            GateNote(
                gate_name="QAMB_QALS_MDOC_LINKAGE",
                note=(
                    "Link inspection lot to material document via PRUEFLOS + ZAEHLER. "
                    "Do not infer a quality-release decision without QAVE evidence."
                ),
            ),
        ],
    ),

    # Customer special stock (MSKU)
    "MSKU": SourceContract(
        object_name="MSKU",
        verified_columns=("MANDT", "MATNR", "WERKS", "LGORT", "CHARG", "KUNNR",
                          "MENGE"),
        grain_key=("MANDT", "MATNR", "WERKS", "KUNNR"),
    ),

    # Vendor special stock (MSLB)
    "MSLB": SourceContract(
        object_name="MSLB",
        verified_columns=("MANDT", "MATNR", "WERKS", "LGORT", "CHARG", "LIFNR",
                          "MENGE"),
        grain_key=("MANDT", "MATNR", "WERKS", "LIFNR"),
    ),

    # Production order header → item bridge (AFKO → AFPO)
    "AFKO": SourceContract(
        object_name="AFKO",
        verified_columns=("MANDT", "AUFNR", "AUART", "BRTWR", "GSTRP", "GLTRP",
                          "GSTRS", "GLTRS"),
        grain_key=("MANDT", "AUFNR"),
    ),

    "AFPO": SourceContract(
        object_name="AFPO",
        verified_columns=("MANDT", "AUFNR", "POSNR", "MATNR", "MENGE", "MEINS"),
        grain_key=("MANDT", "AUFNR", "POSNR"),
        required_evidence_gates=[
            GateNote(
                gate_name="AFPO_GRAIN_PRESERVED",
                note=(
                    "Grain is MANDT + AUFNR + POSNR per production-order line item. "
                    "Do not infer order identity or relationship from MATNR alone."
                ),
            ),
        ],
    ),
}

# ---------------------------------------------------------------------------
# Per-source status tracking helpers (used by indexer to record completeness).
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SourceScopeStatus:
    """Immutable snapshot of one source-scope's ingestion state."""

    object_name: str
    scope_id: str
    scan_id: int
    rows_seen: int
    pages_completed: int
    scope_complete: bool  # verified exhaustion, not empty-page assumption
    source_updated_at: dt.datetime | None = None  # distinct from _indexed_at
    indexed_at: dt.datetime | None = None  # when ES document was written
    status_label: str = "UNVERIFIED"  # UNVERIFIED / VERIFIED_ROWS / COMPLETED_EMPTY / BLOCKED

    def to_dict(self) -> dict[str, object]:
        return {
            "object_name": self.object_name,
            "scope_id": self.scope_id,
            "scan_id": self.scan_id,
            "rows_seen": self.rows_seen,
            "pages_completed": self.pages_completed,
            "scope_complete": self.scope_complete,
            "source_updated_at": self.source_updated_at.isoformat() if self.source_updated_at else None,
            "indexed_at": self.indexed_at.isoformat() if self.indexed_at else None,
            "status_label": self.status_label,
        }

# ---------------------------------------------------------------------------
# APO/PPDS planning-history evidence (direct S/4 snapshot source, not stock)
# ---------------------------------------------------------------------------
CONTRACTS_BY_OBJECT = {
    **CONTRACTS_BY_OBJECT,
    "ZTB_PPDS_HISTORY": SourceContract(
        object_name="ZTB_PPDS_HISTORY",
        verified_columns=(
            "MANDT", "ORDNO", "CREATE_DATE", "CREATE_TIME", "ITEM",
            "CATEGORY", "CATEGORY_TYPE", "QUANTITY", "REAL_QUANTITY",
            "ORIGINAL_QUANTITY", "CONF_QUANTITY", "DEVQUANTITY",
            "PEG_QUANTITY", "NO_PEG_QTY", "REMAIN_QUANTITY", "TYPE",
            "STATUS", "ORDTYPE", "ORDID", "MATNR", "MAKTX", "WERKS",
            "IO_TIME", "IO_END_TIME", "RELEASED", "STARTED", "IS_ISSUED",
            "PART_CONFIRMED", "FINAL_CONFIRMED", "DELKZ", "PEG_ORDNO",
            "PEG_TEXT10", "FIRST_REQ_DATE", "FREI_DAT", "FREI_MNG",
            "SPERRGRUND",
        ),
        grain_key=("MANDT", "ORDNO", "CREATE_DATE", "CREATE_TIME", "ITEM"),
        client_mandt="500",
        required_evidence_gates=[
            GateNote(
                gate_name="PPDS_SNAPSHOT_NOT_TRANSACTION",
                note=(
                    "Each row belongs to a dated PPDS planning snapshot. Never sum "
                    "quantity fields across CREATE_DATE/CREATE_TIME snapshots or "
                    "treat row counts as demand, receipt, consumption or production output."
                ),
            ),
            GateNote(
                gate_name="PPDS_CURSOR_EMPIRICAL_SCOPE_ONLY",
                note=(
                    "(MANDT, ORDNO, CREATE_DATE, CREATE_TIME, ITEM) was empirically "
                    "unique/non-null for each order scope in the 2026-12-08 capture. "
                    "This is not a claimed SAP DDIC primary key; revalidate per order and snapshot."
                ),
            ),
            GateNote(
                gate_name="PPDS_NEVER_REPLACES_RESB_OR_BOM",
                note=(
                    "PPDS material presence is planning context only. Do not use it as "
                    "the complete component-demand denominator or replace effectivity-aware "
                    "BOM/STPO and complete live RESB reservation evidence. Differences are gaps."
                ),
            ),
            GateNote(
                gate_name="PPDS_FLAGS_NOT_PHYSICAL_FULFILLMENT",
                note=(
                    "IS_ISSUED, RELEASED, STARTED and confirmation flags are PPDS source "
                    "flags only. They do not prove MES physical issue, warehouse picking, "
                    "line receipt, MI/BB fulfillment or QM usage-decision release. Actual "
                    "material issue remains sourced from approved TRACE material-issue evidence."
                ),
            ),
            GateNote(
                gate_name="PPDS_RAW_CODES_AND_QUANTITIES_UNMAPPED",
                note=(
                    "CATEGORY, CATEGORY_TYPE, TYPE, ORDTYPE, STATUS and DELKZ remain raw "
                    "codes until approved domain semantics are verified. Preserve signs, "
                    "source UOM and timestamp fields; never infer stock/shortage from raw quantities."
                ),
            ),
            GateNote(
                gate_name="PPDS_EMPTY_AND_STALE_SCOPES_EXPLICIT",
                note=(
                    "A verified empty result means no PPDS history in that exact client/order "
                    "scope only, not no BOM or material demand. Select the latest per-order "
                    "snapshot and report source date/time; stale snapshots are historical context only."
                ),
            ),
        ],
    ),
}
