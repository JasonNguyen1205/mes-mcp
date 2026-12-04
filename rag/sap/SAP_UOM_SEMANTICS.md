---
is_current: true
category: terminology_rule
---

# SAP Units of Measure — Standards, Material Conversions, and Plant Conventions

Status: External SAP Help documentation was researched in prior pass. Plant conventions ST=1 piece, ST3=1,000 pieces, G=gram are user-provided; live SAP T006/T006A/MARA/MARM values remain UNVERIFIED because the bounded query returned no result and was cancelled after >6 minutes on 2026-10-14.

**Conversion semantics — all derived from user conventions / SAP Help, NOT from live query rows (see CANCELLED note below):**

| Object | Status / Notes |
|--------|----------------|
| T006/T006A/MARA/MARM@S4 | **UNVERIFIED** — a single bounded SAP-query call hung and was cancelled; no rows were returned. All live unit keys, ISO codes, display texts, dimensions, and material-specific ratios remain UNVERIFIED. Do not infer any value from this timeout. |

**Conversion semantics — user convention only (no live confirmation):**

- **G ↔ KG**: The standard SI mass relation is 1 KG = 1,000 G; SAP's configured unit keys and conversion remain UNVERIFIED.
- **ST**: Plant convention supplied by the user: one piece. SAP Help gives a general piece-display example PC (English), ST (German), PI (French); it does not establish this plant's live unit key or ISO code.
- **ST3**: A count-based unit meaning 1,000 pieces. **This is a plant-specific convention, not a universal SAP standard.** Confirmed only as a user-provided business rule; T006A texts and MARM mappings were never retrieved. No live ISO code verified.
- No material with MEINS=ST3 as its base unit was verified in this investigation (no live MARA rows returned).

**2026-10-14 follow-up note:** web_search tool is unavailable (EXA_API_KEY not configured).

**2026-10-14 bounded SAP UOM query (task-75ac9d052bbb) CANCELLED/TIMEOUT:** Task was cancelled after >6 minutes without returning evidence. No rows were returned. Do not infer absence, zero activity, or production readiness from this timeout — the result is inconclusive and scoped to the failed query only.

## Key conclusions

- SAP has a central unit catalogue and language-dependent external/display representations. A displayed code is not always the language-independent internal key.
- SAP Help explicitly gives piece as an example whose commercial display is `PC` in English, `ST` in German (Stück), and `PI` in French. **This is general SAP Help documentation covering a central unit catalogue; it does not establish any particular plant's live `T006` configuration or confirm that this plant maintains `PC`, `ST`, or `PI`.**

## Evidence boundary

External research establishes SAP's general model; it does not establish this plant's live `ST3` definition, its ISO code, whether the unit is maintained in `T006/T006A`, or the conversion factors for any particular material. Those remain live-read-only verification tasks that were attempted on 2026-10-14 and cancelled before completion. The user's local definition `ST3 = 1,000 pieces` is preserved as the plant convention, not promoted as a universal SAP standard.

## Conversion rules

1. **Mass:** if SAP's central definitions confirm G and KG belong to the same mass dimension, use the configured central conversion (normally 1 KG = 1,000 G). Keep original quantity/unit and normalized quantity/unit visible.
2. **Piece count:** do not infer conversion from the spelling of a unit. For the plant convention `ST3 = 1,000 ST`, verify that the relevant source is using that convention and that the material has an applicable alternative-unit mapping. Do not assume every material has a valid `ST3` conversion.
3. **Packaging:** boxes, reels, bags, pallets and similar units can contain different counts for different materials. Use the material's maintained factor or a validated packaging specification; never assume a universal count.
4. **Price unit:** price basis (for example, a price-per-N-units field) is distinct from stock/quantity UOM conversion. Do not use a pricing factor as a stock conversion factor.
5. **Missing/ambiguous mappings:** preserve the source quantity and unit, return `UNVERIFIED` for normalized comparisons, and identify the missing unit definition or material-specific factor. Do not treat failed lookups as a zero quantity or absent material.

## Required validation cases before enabling conversions in Material Readiness

- One count-based material whose base unit is `ST`; verify the material master and one document quantity.
- One material where the plant source reports `ST3`; verify its live T006/T006A definition, the material's MARM conversion, and a source quantity against an independently interpretable example.
- One mass-based material with `G` and/or `KG`; verify unit dimensions and conversion using SAP central definitions.
- At least one counterexample where an alternative unit is not maintained or the source unit differs; expected result must be `UNVERIFIED`, not a guessed conversion.
- Cross-check at least two independent orders/materials. Do not learn a universal conversion from a single order or material.

## External research

- SAP Help Portal, **Concept — Units of Measurement**: https://help.sap.com/doc/saphelp_gbt10/1.0/en-US/48/e0a5d99f6a41a3e10000000a42189c/content.htm?no_cache=true
  - Describes central `T006*` configuration, `T006A` language-dependent external formats, and the example `PC` (English), `ST` (German), `PI` (French) for piece.
  - States that conversions between dimensionless count/package units are material-specific in `MARM`.
- SAP Help Portal, **Inventory Management and Inventory — Units of Measure**: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/91b21005dded4984bcccf4a69ae1300c/a07cbd534f22b44ce10000000a174cb4.html
  - States that stock is managed in the base unit and quantities entered in alternative units are converted to the base unit.
- SAP Help Portal, **Material Master Unit of Measure Setup**: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/0f4ab800d01c4366b0c9aaff06a64320/9c69e50c986844b292ffc962ce65fb6f.html
  - Shows the material-master conversion setup, including numerator, denominator, alternative unit and base unit.
- NIST, **Guide to the SI, Chapter 10**: https://www.nist.gov/pml/special-publication-811/nist-guide-si-chapter-10-more-printing-and-using-symbols-and-numbers
  - Gives the SI symbol for gram as lowercase `g`. SAP's configured/display code may be formatted differently, so do not infer the stored SAP key from SI typography alone.
