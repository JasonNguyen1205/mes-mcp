from __future__ import annotations

from pathlib import Path
import re


def sap_knowledge_search(query: str, limit: int = 8) -> dict:
    """Retrieve curated SAP knowledge from the SAP-owned knowledge directory."""
    if not query.strip():
        raise ValueError("query is required")
    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")

    root = Path(__file__).resolve().parents[2] / "rag" / "sap"
    allowed = (
        "RAG_INDEX.md",
        "SAP_S4.md",
        "SAP_MATERIAL_READINESS.md",
        "SAP_CUSTOM_PO_TABLES.md",
        "SAP_SHIPMENT_TRACEABILITY.md",
        "production_material_readiness_sap_mining_2026-10-03.md",
    )
    terms = {term.lower() for term in re.findall(r"[A-Za-z0-9_]+", query) if len(term) > 1}
    hits: list[dict] = []
    for filename in allowed:
        path = root / filename
        if not path.is_file():
            continue
        section = "Document introduction"
        for paragraph in re.split(r"\n\s*\n", path.read_text(encoding="utf-8")):
            headings = re.findall(r"(?m)^#{1,6}\s+(.+)$", paragraph)
            if headings:
                section = headings[0].strip()
            normalized = " ".join(paragraph.split())
            if not normalized:
                continue
            score = sum(term in normalized.lower() for term in terms)
            if score:
                hits.append({"source": filename, "section": section, "score": score, "text": normalized[:1800]})
    hits.sort(key=lambda item: (-item["score"], item["source"]))
    return {
        "query": query,
        "count": min(limit, len(hits)),
        "results": hits[:limit],
        "retrieval": "lexical_keyword",
        "note": "SAP knowledge is interpretation context; verify current facts through read-only SAP-domain tools registered in MES MCP.",
    }
