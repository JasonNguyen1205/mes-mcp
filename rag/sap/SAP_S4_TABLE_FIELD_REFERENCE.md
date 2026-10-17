# SAP S/4HANA Table and Field Reference — User-Provided Source

**Source:** uploaded document `Cấu trúc các bảng và field chứa thông tin liên quan…` (3 pages), reviewed 2026-10-17.

**Evidence boundary:** the table names, fields, keys and descriptions below reproduce the source document's reference claims. They are not proof that a remote SAPSR3 object/field is currently visible through Oracle DB Link `S4`. Do not treat any join, business meaning, table availability or row-level query as live-verified until metadata and bounded live evidence are obtained. Metadata discovery candidates are separate from the SAP business-row query allowlist.

## SD — Sales document and document flow

| Object | Source-described purpose/key | Fields named by the source |
|---|---|---|
| `VBAK` | Sales header; key `VBELN` | `AUART`, `KUNNR`, `VKORG`, `NETWR` |
| `VBAP` | Sales item; key `VBELN, POSNR` | `MATNR`, `KWMENG`, `WERKS`, `LGORT`, `PSTYV` |
| `VBEP` | Schedule line; key `VBELN, POSNR, ETENR` | `EDATU` delivery date, `WMENG` requested quantity, `BMENG` ATP-confirmed quantity |
| `VBFA` | Document flow; source lists `VBELN_N, POSNN_N` as key | `VBELN_V`, `VBTYP_V`, `VBTYP_N` |
| `PRCD_ELEMENTS` | S/4 pricing conditions; key `KNUMV, KPOSN` | `KSCHL`, `KWERT`, `KBETR` |

## PP — Planned and production orders

| Object | Source-described purpose/key | Fields named by the source |
|---|---|---|
| `PLAF` | MRP planned order; key `PLNUM` | `MATNR`, `GSMNG`, `PSTTR`, `PEDTR`, `PLWRK` |
| `AFKO` | Production-order header; key `AUFNR` | `GLTRP`, `GSTRS`, `GAMNG`, `DISPO` |
| `AUFK` | Order master; key `AUFNR` | `AUTYP`, `AUFTEXT`, `BUKRS`, `WERKS` |
| `AFPO` | Production-order item; key `AUFNR, POSNR` | `MATNR`, `PSMNG`, `KDAUF`, `KDPOS` (MTO SO/item link candidate) |
| `RESB` | Reservation/component requirements; key `RSNUM, RSPOS` | `MATNR`, `BDMNG`, `ENWRK`, `XWAOK`, `XLOEK` |

## MM — Procurement and PO history

| Object | Source-described purpose/key | Fields named by the source |
|---|---|---|
| `EBAN` | Purchase requisition; key `BANFN, BNFPO` | `MATNR`, `MENGE`, `WERKS`, `BADAT`, `AFNAM`, `STATU` |
| `EKKO` | Purchase-order header; key `EBELN` | `BSART`, `LIFNR`, `EKORG`, `BEDAT` |
| `EKPO` | Purchase-order item; key `EBELN, EBELP` | `MATNR`, `MENGE`, `NETPR`, `WERKS`, `LGORT`, `ELIKZ` |
| `EKBE` | Purchase-document history; source lists `EBELN, EBELP, ZEKKN, VGABE, BELNR, GJAHR` | `VGABE`, `MENGE`, `DMBTR`, `MBLNR` |

## IM — Material documents and stock

| Object | Source-described purpose/key | Fields named by the source |
|---|---|---|
| `MATDOC` | S/4 material document; key `MBLNR, MJAHR, ZEILE`; source says it replaces MKPF/MSEG | `BWART`, `MATNR`, `WERKS`, `LGORT`, `CHARG`, `MENGE`, `SHKZG`, `SOBKZ` |
| `MARD` | Storage-location stock; key `MATNR, WERKS, LGORT` | `LABST`, `INSME`, `SPEME` |
| `MARC` | Plant-level material data; key `MATNR, WERKS` | `UMLMC`, `CEINM` |

## FI/CO — Universal Journal

| Object | Source-described purpose/key | Fields named by the source |
|---|---|---|
| `ACDOCA` | Universal Journal; key `RCLNT, RLDNR, GJAHR, BELNR, DOCLN` | `RACCT`, `AUFNR`, `PRCTR`, `KOSTL`, `TSL`, `HSL`, `MATNR`, `WERKS` |

## Tool policy derived from this reference

1. The source's claim that S/4 consolidates material documents into `MATDOC` and FI/CO line items into `ACDOCA` is a reference statement; verify the current deployment's metadata before relying on it.
2. `VBEP.EDATU` is described here as a sales delivery/schedule date. It is not interchangeable with production-order Basic Start Date. The project's local verified `TRACE.MV_PP_ORDER.GSTRP` is the preferred source for production Basic Start Date.
3. `AFPO.KDAUF/KDPOS` is a candidate MTO link, not a proven universal SO-to-production-order relationship. Validate multiple live cases and cardinality before joining.
4. `RESB` demand, `EBAN` PR, `EKKO/EKPO/EKET` PO/schedule, `EKBE` history, `MATDOC` goods movement and `MARD/MARC` stock must not be collapsed into one readiness assertion without material/plant/storage-location/batch/UOM/status and allocation semantics.
5. `MKPF/MSEG` are compatibility candidates available for metadata discovery only; they are excluded from the business-row query allowlist. Prefer investigation of `MATDOC` for S/4 and verify metadata before any use.
6. `ACDOCA` is outside Material Readiness's initial operational scope; metadata candidate status does not authorize broad financial-row access.
7. Current tools allow metadata discovery for the seven source-document reference objects `VBAK`, `VBAP`, `VBEP`, `VBFA`, `PRCD_ELEMENTS`, `PLAF`, `ACDOCA`. They remain excluded from business-row queries unless explicitly reviewed and promoted into the business allowlist.
8. All SAP live access remains read-only through the unified MES MCP query path and DB link `S4`; no SQL*Plus/direct Oracle bypass, DDL, DML, refresh, or production writes.
