from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.tools.oracle_mes import _iter_rag_documents, _mes_rag_search, _sanitize_public_knowledge, _validate_mes_report_evidence


class MesRagSearchTests(unittest.TestCase):
    def test_new_markdown_knowledge_is_discovered_without_allowlist_edit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            mes = root / "mes"
            sap = root / "sap"
            mes.mkdir()
            sap.mkdir()
            guide = mes / "new_query_tuning_guide.md"
            guide.write_text("Oracle optimizer plan cardinality tuning", encoding="utf-8")
            (mes / "ignored.json").write_text("not indexed", encoding="utf-8")
            documents = _iter_rag_documents(root)
            self.assertIn(("mes", guide), documents)
            self.assertFalse(any(path.suffix == ".json" for _, path in documents))

    def test_operational_documents_are_retrievable(self):
        cases = {
            "MATERIAL_EXPORT_LOGIC.md": "MATERIAL_EXPORT_LOGIC material export batch lot event ledger",
            "REPORTING_EVIDENCE_RULES.md": "evidence verified not found scope",
            "MES_ROUTING_AND_STATION_LOGIC.md": "MES routing station revision ICT",
            "FPY_PASS_FAIL_LOGIC.md": "FPY FIRST_TIME STATUS denominator",
            "MES_SAP_ORDER_IDENTITY_ROUTING_GENEALOGY_RULES_2026-10-19.md": "production order relationships many-to-many genealogy",
            "ORACLE_SQL_PLSQL_ENGINEERING.md": "Oracle PL SQL schema metadata query optimization execution plan",
        }
        for expected_source, query in cases.items():
            with self.subTest(source=expected_source):
                result = _mes_rag_search(query, limit=20)
                sources = {item["source"] for item in result["results"]}
                self.assertIn(expected_source, sources)

    def test_current_so_aufnr_admin_rule_is_retrievable(self):
        result = _mes_rag_search(
            "SO ORDER_NO AUFNR leading zeros no bridge identity MV_PP_ORDER GSTRP GLTRP GSTRS GLTRS",
            limit=20,
        )
        sources = [item["source"] for item in result["results"]]
        self.assertIn("ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md", sources)
        rule = next(item for item in result["results"] if item["source"] == "ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md")
        rule_texts = [item["text"].lower() for item in result["results"]
                      if item["source"] == "ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md"]
        self.assertTrue(any("supersedes older knowledge" in text for text in rule_texts))
        self.assertTrue(any("trace.mv_pp_order" in text for text in rule_texts))

    def test_sap_uom_semantics_are_retrievable(self):
        result = _mes_rag_search(
            "SAP unit of measure T006 T006A MARM ST ST3 1000 pieces gram G conversion",
            limit=20,
        )
        sources = {item["source"] for item in result["results"]}
        self.assertIn("sap/SAP_UOM_SEMANTICS.md", sources)

    def test_material_readiness_case_and_policy_are_retrievable(self):
        result = _mes_rag_search(
            "historical case 47 requirement rows 37 components issue quantity zero PO projection UNVERIFIED",
            limit=20,
        )
        sources = {item["source"] for item in result["results"]}
        self.assertIn("sap/MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md", sources)

        policy = _mes_rag_search("restricted historical ERP naming previous ERP output sanitizer", limit=20)
        policy_sources = {item["source"] for item in policy["results"]}
        self.assertIn("TERMINOLOGY_PRESENTATION_POLICY.md", policy_sources)

    def test_historical_only_documents_are_hidden_from_current_queries(self):
        current = _mes_rag_search(
            "47 requirement rows 37 components issue quantity zero PO projection UNVERIFIED",
            limit=20,
        )
        historical = _mes_rag_search(
            "historical case 47 requirement rows 37 components issue quantity zero PO projection UNVERIFIED",
            limit=20,
        )
        current_sources = {item["source"] for item in current["results"]}
        historical_sources = {item["source"] for item in historical["results"]}
        self.assertNotIn("sap/MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md", current_sources)
        self.assertIn("sap/MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md", historical_sources)
        historical_hit = next(
            item for item in historical["results"]
            if item["source"] == "sap/MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md"
        )
        self.assertEqual(historical_hit["freshness_status"], "HISTORICAL")
        self.assertFalse(historical_hit["is_current"])
        self.assertEqual(historical_hit["event_date"], "2026-10-14")
        self.assertEqual(current["query_intent"], "current_or_unspecified")
        self.assertEqual(historical["query_intent"], "historical")

    def test_mixed_material_readiness_source_excludes_dated_logs_from_current_query(self):
        current = _mes_rag_search(
            "current material readiness source exclusions admin rule actual material issue evidence boundaries",
            limit=20,
        )
        historical = _mes_rag_search(
            "historical source projection EINDT 20261006 WANTEDDATE 20261013",
            limit=20,
        )
        current_hits = [item for item in current["results"] if item["source"] == "sap/SAP_MATERIAL_READINESS.md"]
        historical_hits = [item for item in historical["results"] if item["source"] == "sap/SAP_MATERIAL_READINESS.md"]
        self.assertTrue(current_hits)
        self.assertTrue(all(item["freshness_status"] == "CURRENT" for item in current_hits))
        self.assertTrue(historical_hits)
        self.assertTrue(any(item["freshness_status"] == "HISTORICAL" for item in historical_hits))

    def test_unclassified_sources_are_not_claimed_current(self):
        result = _mes_rag_search("material batch lot event ledger", limit=20)
        self.assertTrue(result["results"])
        self.assertTrue(all(
            item["freshness_status"] in {"CURRENT", "UNCLASSIFIED", "HISTORICAL"}
            for item in result["results"]
        ))
        self.assertTrue(any(
            item["freshness_status"] == "UNCLASSIFIED" and item["is_current"] is None
            for item in result["results"]
        ))

    def test_new_sap_live_query_first_policy_is_current_and_date_attributed(self):
        result = _mes_rag_search(
            "SAP live read-only source selection schema-first DDIC unavailable do not fallback indexed ES",
            limit=20,
        )
        hit = next(
            item for item in result["results"]
            if item["source"] == "sap/SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md"
        )
        self.assertEqual(hit["freshness_status"], "CURRENT")
        self.assertTrue(hit["is_current"])
        self.assertEqual(hit["event_date"], "2026-12-05")

    def test_mes_mom_learning_keeps_reusable_rules_current_and_case_facts_historical(self):
        current = _mes_rag_search(
            "CURRENT_LOCATION stale upstream not updated current station WIP disposition",
            limit=20,
        )
        current_hits = [
            item for item in current["results"]
            if item["source"] == "MES_MOM_VALIDATED_LEARNING_2026-12-02.md"
        ]
        self.assertTrue(current_hits)
        self.assertTrue(all(item["freshness_status"] == "CURRENT" for item in current_hits))

        historical = _mes_rag_search(
            "historical SO 1030247 353 UIDs packed units 256 finished goods",
            limit=20,
        )
        historical_hits = [
            item for item in historical["results"]
            if item["source"] == "MES_MOM_VALIDATED_LEARNING_2026-12-02.md"
        ]
        self.assertTrue(historical_hits)
        self.assertTrue(all(item["freshness_status"] == "HISTORICAL" for item in historical_hits))
        self.assertEqual(historical_hits[0]["event_date"], "2026-12-02")

    def test_playbook_current_ppds_guidance_is_separate_from_dated_capture(self):
        current = _mes_rag_search(
            "current PPDS supplement planning source preserve CATEGORY unmapped codes readiness verdict",
            limit=20,
        )
        current_hits = [
            item for item in current["results"]
            if item["source"] == "sap/MATERIAL_READINESS_ANSWER_PLAYBOOK.md"
        ]
        self.assertTrue(current_hits)
        self.assertTrue(all(item["freshness_status"] == "CURRENT" for item in current_hits))

        historical = _mes_rag_search(
            "historical 2026-12-08 capture 119684 rows 148 order scopes PPDS snapshot",
            limit=20,
        )
        historical_hits = [
            item for item in historical["results"]
            if item["source"] == "sap/MATERIAL_READINESS_ANSWER_PLAYBOOK.md"
        ]
        self.assertTrue(historical_hits)
        self.assertTrue(all(item["freshness_status"] == "HISTORICAL" for item in historical_hits))

    def test_ppds_metadata_snapshot_is_historical_but_query_guardrails_are_current(self):
        current = _mes_rag_search(
            "current PPDS ORDNO CHAR12 ORDERID absent query modeling guardrails",
            limit=20,
        )
        current_hits = [
            item for item in current["results"]
            if item["source"] == "sap/ZTB_PPDS_HISTORY_METADATA_2026-11-30.md"
        ]
        self.assertTrue(current_hits)
        self.assertTrue(all(item["freshness_status"] == "CURRENT" for item in current_hits))

        historical = _mes_rag_search(
            "historical workbook metadata 123 field definitions live metadata 135 columns",
            limit=20,
        )
        historical_hits = [
            item for item in historical["results"]
            if item["source"] == "sap/ZTB_PPDS_HISTORY_METADATA_2026-11-30.md"
        ]
        self.assertTrue(historical_hits)
        self.assertTrue(all(item["freshness_status"] == "HISTORICAL" for item in historical_hits))

    def test_ppds_query_contract_separates_current_contract_from_historical_captures(self):
        current = _mes_rag_search(
            "current PPDS keyset pagination MANDT ORDNO CREATE_DATE CREATE_TIME ITEM cursor contract",
            limit=20,
        )
        current_hits = [
            item for item in current["results"]
            if item["source"] == "sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md"
        ]
        self.assertTrue(current_hits)
        self.assertTrue(all(item["freshness_status"] == "CURRENT" for item in current_hits))

        historical = _mes_rag_search(
            "historical 1956 rows 79 pages order 1030247 PPDS capture",
            limit=20,
        )
        historical_hits = [
            item for item in historical["results"]
            if item["source"] == "sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md"
        ]
        self.assertTrue(historical_hits)
        self.assertTrue(all(item["freshness_status"] == "HISTORICAL" for item in historical_hits))

    def test_sap_s4_reference_keeps_architecture_guidance_current_and_probes_historical(self):
        current = _mes_rag_search(
            "current Oracle DB Link HANA SDA architecture clarification safe query patterns",
            limit=20,
        )
        current_hits = [
            item for item in current["results"]
            if item["source"] == "sap/SAP_S4.md"
        ]
        self.assertTrue(current_hits)
        self.assertTrue(all(item["freshness_status"] == "CURRENT" for item in current_hits))

        historical = _mes_rag_search(
            "historical 2026-10-08 DUMMY S4 probe timed out reachability snapshot",
            limit=20,
        )
        historical_hits = [
            item for item in historical["results"]
            if item["source"] == "sap/SAP_S4.md"
        ]
        self.assertTrue(historical_hits)
        self.assertTrue(all(item["freshness_status"] == "HISTORICAL" for item in historical_hits))

    def test_public_knowledge_masks_restricted_token_inside_identifier(self):
        token = ''.join(chr(code) for code in (73, 70, 83))
        result = _sanitize_public_knowledge("Source TRACE." + token + "_SHOP_MATERIAL_ALLOC")
        self.assertEqual(result, "Source previous ERP")
        self.assertNotIn(token.lower(), result.lower())

    def test_rag_search_rejects_invalid_limits(self):
        with self.assertRaises(ValueError):
            _mes_rag_search("routing", limit=0)

    def test_rag_results_include_source_section(self):
        result = _mes_rag_search("FPY FIRST_TIME denominator pass fail", limit=20)
        self.assertTrue(result["results"])
        self.assertTrue(all(item.get("source") and item.get("section") for item in result["results"]))

    def test_evidence_gate_blocks_missing_knowledge_or_oracle(self):
        claims = [
            {"claim": "FPY is 98%", "knowledge_refs": ["FPY_PASS_FAIL_LOGIC.md"], "oracle_refs": ["TRACE.DATA_HIGH_VOLTAGE"]},
            {"claim": "No rework exists", "knowledge_refs": [], "oracle_refs": []},
        ]
        result = _validate_mes_report_evidence(
            claims,
            [{"source": "FPY_PASS_FAIL_LOGIC.md"}],
            [{"source": "TRACE.DATA_HIGH_VOLTAGE"}],
        )
        self.assertEqual(result["gate"], "BLOCKED")
        self.assertEqual(result["blocked_claim_count"], 1)
        self.assertEqual(result["claims"][1]["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
