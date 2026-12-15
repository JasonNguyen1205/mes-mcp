---
is_current: false
category: historical_order_case_assessment
event_date: "2026-10-22"
---

# Historical Material Readiness Case — SAP Production Order 000001030275

**Assessment date:** 2026-10-22  
**Need date:** 2026-10-24  
**Plant:** 6730  
**Historical status:** UNVERIFIED — High supply risk  
**Decision at assessment:** Do not classify as READY_FOR_RELEASE or formal SHORTAGE.

This is a bounded historical investigation, not a current readiness status.

## 1. Order and schedule

| Field | Result |
|---|---|
| SAP Production Order | 000001030275 |
| Order type | ZP01 |
| Plant | 6730 |
| Finished product | 000000000001859739 |
| Planned quantity | 11,052 ST |
| Basic start / finish | 2026-10-22 / 2026-10-24 |
| Scheduled start / finish | 2026-10-22 / 2026-10-24 |
| Production version | 1X01 |
| Finished-product storage location | 673C |
| Finished-product batch | 0000163575 |
| Delivered quantity | 0 ST |

Order header and item were found. Queried deletion indicators were blank and closure dates initial. Full REL/TECO/CLSD status could not be verified because the local status-history view was unavailable through the approved path. No matching AFRU rows were returned in the checked order/client scope; this does not prove no production activity exists elsewhere.

The discovery query returned a truncated first page of October orders. This was a selected case, not an exhaustive October order inventory.

## 2. Component demand

The order-specific reservation query returned:
- 44 reservation lines.
- 44 distinct component materials.
- Aggregate required/open reservation quantity: 541,774 ST.
- Withdrawn quantity: 0 ST.
- Two zero-quantity reservation lines.
- One unit of measure: ST.
- Need date across reservation lines: 2026-10-24.

The 541,774 ST total sums reservations across different materials. It is not one component quantity and must not replace component-by-component reconciliation.

**Material-description limitation:** the supplied historical report does not contain the full 44-line material-number and material-description table. Do not invent descriptions or present this as a complete material detail report. Before reusing this case in a detailed operational report, retrieve and verify all 44 material numbers and descriptions from an approved source; mark missing descriptions explicitly.

## 3. Ordinary stock and material controls

All 44 materials returned from the checked MARD, MCHB and MARC scopes at plant 6730.

- MARD: all queried LABST, INSME, SPEME, RETME, EINME and UMLME buckets were zero across the returned storage-location rows.
- MCHB: all queried CLABS, CINSM, CEINM, CSPEM and CUMLM batch-stock bucket totals were zero.
- MARC: all 44 materials returned with BESKZ=F, DISMM=X0, XCHPF=X, QMATV=X, SSQSS=P001; SOBSL and LVORM were blank.

These checks do not quantify valuated GR-blocked stock or prove the absence of every special-stock category. Material controls reinforce the need to reconcile procurement, batch and quality gates; they do not establish that a quantity is usable.

## 4. Active PO schedule lines due by the need date

The bounded query returned 13 active schedule lines across nine materials, all due on or before 2026-10-24. Queried PO-item flags were LOEKZ blank, ELIKZ blank, INSMK=X and SSQSS=P001. Every returned line had WEMNG=0; DABMG equalled schedule quantity for these lines.

| Material | Order demand | PO / item | Schedule due | Schedule quantity | Receipt evidence |
|---|---:|---|---|---:|---|
| 1804885 | 11,052 ST | 4500084883 / 00010 | 2026-09-24 | 3,000 ST | No matching EKBE/MATDOC row in checked scope |
| 1804885 | 11,052 ST | 4500088053 / 00010 | 2026-10-20 | 6,000 ST | Movement 107; document 5000163375/2026/0007; batch 0000166476 |
| 1815754 | 33,156 ST | 4500085657 / 00010 | 2026-09-08 | 80,000 ST | No matching EKBE/MATDOC row in checked scope |
| 1815754 | 33,156 ST | 4500086685 / 00010 | 2026-09-22 | 160,000 ST | No matching EKBE/MATDOC row in checked scope |
| 1815755 | 11,052 ST | 4500086707 / 00010 | 2026-10-21 | 100,000 ST | Movement 107; document 5000163508/2026/0003; batch 0000166715 |
| 1815755 | 11,052 ST | 4500094661 / 00030 | 2026-10-21 | 100,000 ST | Movement 107; document 5000163396/2026/0005; batch 0000166540 |
| 1817285 | 11,052 ST | 4500084089 / 00010 | 2026-10-22 | 20,000 ST | Movement 107; document 5000163561/2026/0004; batch 0000166740 |
| 1820745 | 22,104 ST | 4500087796 / 00800 | 2026-07-31 | 41,562 ST | Movement 107; document 5000157854/2026/0008; batch 9000009317 |
| 1834574 | 0 ST | 4500090518 / 00010 | 2026-10-13 | 9,000 ST | Movement 107; document 5000162867/2026/0021; batch 0000165935 |
| 1834574 | 0 ST | 4500091988 / 00010 | 2026-10-13 | 9,000 ST | Movement 107; document 5000162867/2026/0026; batch 0000165940 |
| 1845310 | 0 ST | 4500090635 / 00010 | 2026-10-09 | 273,000 ST | No matching EKBE/MATDOC row in checked scope |
| 1848004 | 11,052 ST | 4500093580 / 00010 | 2026-10-16 | 7,020 ST | No matching EKBE/MATDOC row in checked scope |
| 1912306 | 22,104 ST | 4500088734 / 00010 | 2026-10-20 | 1,140,000 ST | No matching EKBE/MATDOC row in checked scope |

The exact-key EKBE query returned 11 rows for these 13 PO items: seven movement-107 goods-receipt history rows and four invoice-history rows. Six PO items had no matching receipt row in the checked scope; this is not a global absence claim.

A schedule quantity or material-number match does not prove released, currently available supply or order-specific allocation.

## 5. Receipt lifecycle and batch balance

For the seven movement-107 receipts, the bounded MATDOC query returned seven rows and no matching 101, 102, 108, 109, 110, 122 or 123 movement in the checked PO-item scope. The seven receipt quantities sum to 285,562 ST of historical receipt-movement quantity, not current usable-stock balance.

- Six of seven receipt batches had a plant 6730 / storage location 673D MCHB row, but all queried stock buckets were zero.
- Batch 9000009317 for material 1820745 had no matching MCHB row at plant 6730.
- Grouped MARD/MCHB checks showed zero stock buckets for all 44 components.

This is a reconciliation gap between historical receipt movement and checked current ordinary/batch stock. Do not infer that the receipts are usable or that a missing MCHB row proves global batch absence.

## 6. Quality-management evidence

- No QALS/QAVE result for the 13 exact PO-item scope.
- No QALS/QAVE result for the seven exact material/batch pairs.
- No QAMB link for the seven exact receipt document/year/item keys.
- MARC rows for all 44 components had QMATV=X and SSQSS=P001; due-date PO items had INSMK=X and SSQSS=P001.

Quality gate: UNVERIFIED. No receipt-specific inspection-lot/usage-decision linkage was captured. Empty results apply only to the checked scopes.

## 7. Incoming supply after the need date and PR coverage

A separate bounded query returned 34 grouped active PO material records with schedule dates after 2026-10-24 and before 2027-01-01. These are after the need date and cannot establish supply by 2026-10-24. The page was not marked truncated, but formal scope_complete remained false.

The bounded EBAN open-PR check did not yield a captured result. PR coverage is unknown, not zero.

## 8. Readiness gate assessment

| Gate | Historical assessment | Limitation |
|---|---|---|
| Order identity and dates | Verified for selected order | Exact header/item and dates returned |
| Component demand | Verified for returned scope | 44 lines / 44 materials / 541,774 ST open |
| Ordinary plant stock | High risk | Queried MARD buckets zero |
| Batch stock | High risk / discrepancy | Queried MCHB buckets zero; one receipt batch absent in exact plant scope |
| PO schedules | Not proven usable | 13 active lines; seven movement-107 receipts |
| GR/reversal/release lifecycle | Unresolved | No selected release/reversal lifecycle movements for seven receipts |
| QM inspection / usage decision | Unverified | No exact QALS/QAVE/QAMB match |
| PR coverage | Unverified | No captured EBAN result |
| Order-specific allocation | Unverified | Material matches do not prove PO-to-reservation allocation |
| MES staging / line fulfillment | Not assessed | Separate post-release execution gates |

## 9. Required follow-up

1. Reconcile valuated GR-blocked stock and relevant special-stock categories for all 44 components.
2. Trace each movement-107 receipt through its complete material-document lifecycle, including release, reversal and subsequent movements.
3. Establish receipt-specific inspection lot, usage decision and stock-posting consequence.
4. Recover and verify PR coverage through the approved read-only path.
5. Reconcile supply against exact reservation/order requirements; material-number matches alone are insufficient.
6. After SAP-side gates are evidenced, assess MES preparation, staging and line fulfillment separately.
7. Retrieve all 44 material descriptions and publish a complete component table before using this case as a detailed material report.

## Final historical assessment

Keep order 000001030275 at UNVERIFIED — High supply risk. Do not classify as READY_FOR_RELEASE. Do not label formal SHORTAGE until PR, special-stock, valuated GR-blocked stock and other possible supply paths are reconciled.

No production data was changed in the historical investigation. This report must not be presented as a current 2026-11-16 status.
