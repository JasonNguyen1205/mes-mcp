from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ENTRY_POINTS = (
    "AGENTS.md",
    ".clinerules/00-core.md",
    ".cline/skills/mes-mcp/SKILL.md",
    ".cline/skills/sap/SKILL.md",
    ".cline/skills/mes-reporting/SKILL.md",
    ".cline/skills/material-readiness/SKILL.md",
    ".github/copilot-instructions.md",
    ".github/agents/mes.agent.md",
)

ACTIVE_RULE_MARKER = "Current SAP/S4 access rule — live read-only access re-enabled (2026-11-25)"


def test_live_s4_read_only_policy_is_present_in_all_agent_entry_points() -> None:
    canonical = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert ACTIVE_RULE_MARKER in canonical

    for relative_path in ENTRY_POINTS:
        content = (ROOT / relative_path).read_text(encoding="utf-8")
        assert "SAP" in content, f"Missing SAP guidance in {relative_path}"
        assert "read-only" in content.lower(), f"Missing read-only boundary in {relative_path}"
        assert "MCP" in content, f"Missing approved MCP route in {relative_path}"


def test_mes_reporting_skill_routes_live_s4_with_fixed_scope_guardrails() -> None:
    content = (ROOT / ".cline/skills/mes-reporting/SKILL.md").read_text(encoding="utf-8")
    assert "set `live_s4_enabled=true`" in content
    assert "exact SO-scoped `production_order` or `technical_process`" in content
    assert "Do not enable it for broad scans, arbitrary SQL or legacy SAP wrappers." in content
