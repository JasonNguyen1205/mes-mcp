# Material Readiness Report — SAP Production Order `000001030275`

**Assessment date:** 22 October 2026  
**Target need date:** 24 October 2026  
**Plant:** `6730`  
**Status:** **UNVERIFIED — High supply risk**  
**Decision:** Do not classify as `READY_FOR_RELEASE`.

## Executive summary

The evidence does not support declaring this order material-ready for its 24 October 2026 need date. Ordinary plant and batch-stock buckets were zero for all 44 component materials in the checked scope. Seven related purchase-order receipts were recorded as movement `107`, but no matching release or reversal movement was found in the checked scope. Receipt-specific quality release and order-specific allocation remain unverified.

This is **not yet a formal `SHORTAGE` finding**. Purchase requisition coverage, valuated GR-blocked stock, special stock, and other possible supply paths have not been fully reconciled. These gaps must remain explicit rather than being interpreted as “no stock” or “QM not required.”

## 1. Production order and schedule

| Field | Live result |
|---|---|
| SAP production order | `000001030275` |
| Order type | `ZP01` |
| Plant | `6730` |
| Finished product | `000000000001859739` (`1859739`) |
| Planned quantity | 11,052 ST |
| Basic start | 22 Oct 2026 |
| Basic finish | 24 Oct 2026 |
| Scheduled start | 22 Oct 2026 |
| Scheduled finish | 24 Oct 2026 |
| Production version | `1X01` |
| Finished-product storage location | `673C` |
| Finished-product batch | `0000163575` |
| Delivered quantity | 0 ST |
| Production confirmations | No matching `AFRU` rows returned for this order/client scope |

The order header and item were found. Queried deletion indicators were blank and queried closure dates were initial. Full release/TECO/CLSD status could not be verified because the local status-history view was unavailable through the approved query path. The absence of confirmation rows is limited to the checked scope and does not prove no production activity exists elsewhere.

The order was selected from the October basic-start-date window. The discovery query returned a truncated first page; this is a valid selected case, not an exhaustive inventory of October orders.

## 2. Component demand

The order-specific reservation query returned 44 reservation lines for 44 distinct component materials.

| Demand measure | Result |
|---|---:|
| Reservation lines | 44 |
| Distinct materials | 44 |
| Aggregate required quantity | 541,774 ST |
| Withdrawn quantity | 0 ST |
| Aggregate open reservation quantity | 541,774 ST |
| Zero-quantity reservation lines | 2 |
| Distinct units of measure | 1 — ST |
| Need date across reservation lines | 24 Oct 2026 |

The 541,774 ST figure sums reservations across different materials. It is a reservation-scope total, not one material quantity or a substitute for checking each component independently.

## 3. Current ordinary stock

Live stock checks covered the 44 reservation materials at plant `6730`.

| Source / stock view | Result |
|---|---|
| `MARD` storage-location stock | All 44 materials returned; 9–10 storage-location rows per material; all queried buckets zero |
| `MCHB` batch stock | All 44 materials returned in grouped results; all queried batch-stock bucket totals zero |
| `MARC` material/plant controls | All 44 materials returned |

Queried `MARD` buckets: `LABST`, `INSME`, `SPEME`, `RETME`, `EINME`, `UMLME`. Queried `MCHB` buckets: `CLABS`, `CINSM`, `CEINM`, `CSPEM`, `CUMLM`.

For all 44 materials, `MARC` returned:

- `BESKZ = F` — external procurement type
- `DISMM = X0`
- `XCHPF = X` — batch management enabled
- `QMATV = X`
- `SSQSS = P001`
- `SOBSL` and `LVORM` blank

These settings reinforce the need to reconcile procurement, batch and quality controls. They do not establish that any current quantity is usable.

**Limitation:** Zero `MARD`/`MCHB` buckets do not quantify valuated GR-blocked stock or prove the absence of every special-stock category. Those balance questions remain unresolved.

## 4. Purchase schedules due on or before the need date

The query returned 13 active schedule lines across nine component materials, all due on or before 24 October. Queried PO-item flags were `LOEKZ` blank, `ELIKZ` blank, `INSMK = X`, and `SSQSS = P001`. Every returned line had `WEMNG = 0`; `DABMG` equalled schedule quantity, so the observed `MENGE − DABMG` measure showed zero MRP-open quantity for these lines.

| Component | Order demand | PO / item | Schedule due / quantity | Receipt evidence |
|---|---:|---|---|---|
| `1804885` | 11,052 ST | `4500084883 / 00010` | 24 Sep · 3,000 ST | No matching EKBE/MATDOC row in checked scope |
| `1804885` | 11,052 ST | `4500088053 / 00010` | 20 Oct · 6,000 ST | Movement 107; document `5000163375/2026/0007`; batch `0000166476` |
| `1815754` | 33,156 ST | `4500085657 / 00010` | 8 Sep · 80,000 ST | No matching EKBE/MATDOC row in checked scope |
| `1815754` | 33,156 ST | `4500086685 / 00010` | 22 Sep · 160,000 ST | No matching EKBE/MATDOC row in checked scope |
| `1815755` | 11,052 ST | `4500086707 / 00010` | 21 Oct · 100,000 ST | Movement 107; document `5000163508/2026/0003`; batch `0000166715` |
| `1815755` | 11,052 ST | `4500094661 / 00030` | 21 Oct · 100,000 ST | Movement 107; document `5000163396/2026/0005`; batch `0000166540` |
| `1817285` | 11,052 ST | `4500084089 / 00010` | 22 Oct · 20,000 ST | Movement 107; document `5000163561/2026/0004`; batch `0000166740` |
| `1820745` | 22,104 ST | `4500087796 / 00800` | 31 Jul · 41,562 ST | Movement 107; document `5000157854/2026/0008`; batch `9000009317` |
| `1834574` | 0 ST | `4500090518 / 00010` | 13 Oct · 9,000 ST | Movement 107; document `5000162867/2026/0021`; batch `0000165935` |
| `1834574` | 0 ST | `4500091988 / 00010` | 13 Oct · 9,000 ST | Movement 107; document `5000162867/2026/0026`; batch `0000165940` |
| `1845310` | 0 ST | `4500090635 / 00010` | 9 Oct · 273,000 ST | No matching EKBE/MATDOC row in checked scope |
| `1848004` | 11,052 ST | `4500093580 / 00010` | 16 Oct · 7,020 ST | No matching EKBE/MATDOC row in checked scope |
| `1912306` | 22,104 ST | `4500088734 / 00010` | 20 Oct · 1,140,000 ST | No matching EKBE/MATDOC row in checked scope |

The exact-key EKBE query returned 11 rows for these 13 PO items: seven movement-107 goods-receipt history rows and four invoice-history rows. The six PO items labelled as having no matching receipt evidence did not return a matching row in that checked scope. This is not a claim of global absence.

**Interpretation:** Due-date schedules are not confirmed usable supply. Neither a schedule quantity nor a material-number match proves that supply is released, currently available, or allocated to this production order.

## 5. Receipt lifecycle and current batch balance

For the seven movement-107 receipts above, the bounded MATDOC query returned seven rows and no matching `101`, `102`, `108`, `109`, `110`, `122` or `123` movement in the checked PO-item scope. The seven receipt quantities sum to **285,562 ST of receipt-movement quantity**. This is historical movement quantity, not a current usable-stock balance.

The MATDOC rows had blank storage location, `INSMK` and `QINSPST` values, and no prior material-document reference in the queried reversal fields.

The exact-batch MCHB check found:

- Six of the seven receipt batches had a row at plant `6730`, storage location `673D`, but all queried stock buckets were zero.
- Batch `9000009317` for material `1820745` had no matching MCHB row at plant `6730`.
- Grouped MARD/MCHB checks showed zero stock buckets for all 44 order components.

This leaves a reconciliation gap: receipt history contains movement-107 quantities, but the checked current ordinary and batch-stock buckets do not show usable balances. No inference is made that these receipts are available or that a missing MCHB row proves the batch is globally absent.

## 6. Quality-management evidence

The quality checks returned:

- No QALS/QAVE result for the 13 exact PO-item scope.
- No QALS/QAVE result for the seven exact material/batch pairs.
- No QAMB link for the seven exact receipt document/year/item keys.

These are no-match results in the checked scopes, not proof that inspection is unnecessary. `MARC` rows for all 44 components carry `QMATV = X` and `SSQSS = P001`; due-date PO items have `INSMK = X` and `SSQSS = P001`.

**Quality gate: UNVERIFIED.** No receipt-specific inspection-lot/usage-decision linkage was captured for these candidate receipts, and the stock-category discrepancy remains unresolved.

## 7. Incoming supply after the need date

A separate bounded schedule query for active PO items with schedule dates after 24 October and before 1 January 2027 returned 34 grouped material records. All returned groups had `WEMNG = 0` and the same `INSMK = X` / `SSQSS = P001` markers.

These schedules are after the order's need date and cannot establish supply available by 24 October. Aggregate MRP-open values varied by material because `DABMG` did not always equal `MENGE`; projected quantities were not treated as confirmed usable supply. The page was not marked truncated, but the tool's formal `scope_complete` flag remained false.

The bounded open-PR check against EBAN did not yield a captured result. Purchase requisition coverage is therefore **unknown, not zero**.

## 8. Readiness gates

| Readiness gate | Assessment | Evidence / limitation |
|---|---|---|
| Order identity and dates | Verified for selected order | Exact order header/item and October milestones returned |
| Component demand | Verified for returned order scope | 44 lines, 44 materials, 541,774 ST open, all due 24 Oct |
| Ordinary plant stock | High risk | All queried MARD buckets zero for 44 materials |
| Batch stock | High risk / discrepancy | All grouped MCHB bucket totals zero; one receipt batch absent from exact plant scope |
| PO schedules by need date | Not proven usable | 13 active lines; seven have 107 receipts and six have no matched receipt history in scope |
| GR/reversal/release lifecycle | Unresolved | No matching 108/109 or other selected lifecycle movement for seven receipt-linked PO items |
| QM inspection / usage decision | Unverified | No exact QALS/QAVE/QAMB match despite QM-related material/PO indicators |
| PR coverage | Unverified | No captured EBAN result |
| Order-specific supply allocation | Unverified | Material matches do not prove PO-to-reservation allocation; direct links not evidenced for critical reservation rows |
| MES staging / preparation / line fulfillment | Not assessed | Separate post-release execution gates |

## 9. Required follow-up to close the evidence gaps

1. Reconcile valuated GR-blocked stock and relevant special-stock categories for all 44 components.
2. Trace each movement-107 receipt through its complete material-document lifecycle, including release, reversal, and subsequent movements.
3. Establish the receipt-specific quality chain: inspection lot, usage decision, and any stock-posting consequence.
4. Recover and verify purchase-requisition coverage through the approved read-only query path.
5. Reconcile component supply against the exact reservation/order requirements; do not rely on material-number matches alone.
6. After SAP-side gates are evidenced, assess MES material preparation, staging, and line fulfillment separately.
7. Re-run bounded, paginated checks with consistent scope and explicit completeness indicators; preserve unresolved gaps as `UNVERIFIED`.

## Final assessment

Keep production order `000001030275` at **`UNVERIFIED`** and do not classify it as **`READY_FOR_RELEASE`**. The combination of zero ordinary stock, unproven allocation, movement-107 receipts without a verified release chain, unresolved QM linkage, and unknown PR coverage presents substantial risk for the 24 October need date.

Do **not** label it a formal `SHORTAGE` yet: PR and special-stock coverage are incomplete, valuated GR-blocked balance is unresolved, and the checked evidence does not rule out every possible supply path.

**Change control:** No production data was changed. Existing modified and untracked worktree files were preserved.
