from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
VIETNAMESE = set(
    "ăâđêôơưĂÂĐÊÔƠƯáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộ"
    "ớờởỡợúùủũụứừửữựýỳỷỹỵÁÀẢÃẠẤẦẨẪẬẮẰẲẴẶÉÈẺẼẸẾỀỂỄỆ"
    "ÍÌỈĨỊÓÒỎÕỌỐỒỔỖỘỚỜỞỠỢÚÙỦŨỤỨỪỬỮỰÝỲỶỸỴ"
)


class ProjectLanguageStandardTests(unittest.TestCase):
    def test_project_language_standard_is_mandatory(self):
        text = (ROOT / "PROJECT_LANGUAGE_STANDARD.md").read_text(encoding="utf-8")
        self.assertIn("English is the only authoring language", text)
        self.assertIn("preserve it only when exact fidelity is necessary", text)

    def test_shared_agent_workflow_is_english_and_present(self):
        text = (ROOT / "docs/SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md").read_text(encoding="utf-8")
        self.assertIn("Mandatory cross-project operating contract", text)
        self.assertIn("Distribute and verify", text)
        self.assertFalse(VIETNAMESE.intersection(text))

    def test_mes_rag_contains_identical_shared_policy_documents(self):
        for name, source in (
            ("PROJECT_LANGUAGE_STANDARD.md", ROOT / "PROJECT_LANGUAGE_STANDARD.md"),
            ("SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md", ROOT / "docs/SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md"),
        ):
            with self.subTest(document=name):
                self.assertEqual((ROOT / "rag/mes" / name).read_bytes(), source.read_bytes())

    def test_ppds_cohort_case_study_is_indexed_with_semantic_guardrails(self):
        contract = (ROOT / "rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md").read_text(encoding="utf-8")
        index = (ROOT / "rag/sap/RAG_INDEX.md").read_text(encoding="utf-8")
        self.assertIn("148,899 PPDS rows", contract)
        self.assertIn("180/180 scopes completed", contract)
        self.assertIn("historical snapshots, not transactions", contract)
        self.assertIn("PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md", index)
        self.assertFalse(VIETNAMESE.intersection(contract))

    def test_canonical_authored_mes_documents_are_english(self):
        paths = (
            "README.md",
            "rag/mes/MATERIAL_DATA_TERMINOLOGY.md",
            "rag/mes/ORDER_1023944_ANALYSIS.md",
            "rag/mes/LINE_CONTROL_ORACLE_MAPPING.md",
            "outputs/mes/daily_production_2026-10-02.md",
            "outputs/mes/SO_1023944_report_2026-10-04.md",
            "outputs/mes/order-1031834-material-readiness-2026-11-09.md",
                    )
        for relative in paths:
            with self.subTest(path=relative):
                text = (ROOT / relative).read_text(encoding="utf-8")
                self.assertFalse(VIETNAMESE.intersection(text), relative)

    def test_daily_report_email_subject_is_english(self):
        text = (ROOT / "src/mes_mcp/connectors/oracle_mes.py").read_text(encoding="utf-8")
        self.assertIn('subject = f"Daily Production Report —', text)
        self.assertNotIn('subject = f"Báo cáo sản lượng', text)

    def test_all_agent_skill_and_rule_entrypoints_reference_the_standard(self):
        files = list((ROOT / ".cline/skills").rglob("SKILL.md"))
        files.extend((ROOT / ".clinerules").glob("*.md"))
        files.extend((ROOT / ".github/agents").glob("*.md"))
        for path in files:
            with self.subTest(path=path.relative_to(ROOT)):
                text = path.read_text(encoding="utf-8")
                self.assertTrue(
                    "Mandatory English-only project authoring" in text
                    or "Project language standard" in text
                )


if __name__ == "__main__":
    unittest.main()
