# Mandatory Terminology and Presentation Policy

Priority: highest for every user-facing answer and every retrieval-derived presentation.

## Required wording
- Use **previous ERP** whenever referring to the former ERP platform, historical source labels, or legacy naming embedded in MES object names.
- Use **SAP** for the current ERP and source of truth for procurement, component demand, supplier confirmation, goods receipt, stock, and quality inspection evidence.
- Use **material information loaded into MES** for the material list or requirements represented in MES. Use **SAP material information loaded into MES** only when the evidence supports that source attribution.
- Never infer ERP provenance from a physical table, view, column, API property, or historical label alone.

## No-leak presentation rule
- Do not display the former ERP platform's name, including case variants or occurrences embedded in physical MES object identifiers, in answers, generated summaries, RAG excerpts, citations, reports, labels, tool explanations, error messages, or AnythingLLM content shown to a user.
- Before rendering any model-generated or retrieved text, normalize every occurrence of the prohibited legacy name to **previous ERP**, even when the occurrence is part of a larger identifier.
- If a physical identifier contains legacy naming, describe it with a neutral logical alias, such as **previous-ERP material allocation object** or **previous-ERP production-plan object**. Do not print the raw identifier in user-facing prose.
- This presentation policy does not rename database objects, change SQL execution identifiers, or alter source-system schemas. Technical adapters must preserve exact physical identifiers internally where needed for compatibility, but presentation layers must sanitize output.
- Apply the rule to direct answers, streamed chunks, source titles, snippets, citations, logs returned to users, downloadable reports, and fallback/error responses. Sanitize after removing private reasoning and before constructing the response payload.

## Evidence and data semantics
- Preserve source provenance and distinguish VERIFIED, CODE-DEFINED, OBSERVED SAMPLE, CANDIDATE, GAP, and UNVERIFIED evidence.
- A physical table name or matching column name is not proof of business meaning, source-system ownership, join cardinality, or completeness.
- Do not infer material readiness from MES-loaded requirements, an issue quantity, an open PO, a supplier confirmation, a goods receipt, a stock balance, or an IQA result in isolation.
- Treat SAP demand/reservation, purchase requisition, PO item/schedule, supplier confirmation, goods receipt, warehouse stock, quality inspection/usage decision, MES issue/transfer, and line-side receipt as separate evidence layers.
- Keep this policy linked from the MES RAG index, included in the conversation skill, enforced by output sanitization, and tested for regressions.

## Enforcement boundary
- The knowledge synchronization pipeline must fail closed if a public RAG source or generated document contains the restricted historical ERP token, including inside a longer identifier. Use the exact phrase previous ERP or a neutral logical alias.
- Prompt wording is defense in depth, not enforcement. Every client that renders retrieved or generated text must apply output sanitization.
