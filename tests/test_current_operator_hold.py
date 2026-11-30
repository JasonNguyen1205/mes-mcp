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


def test_live_s4_reenablement_is_present_in_all_agent_entry_points() -> None:
    for relative_path in ENTRY_POINTS:
        content = (ROOT / relative_path).read_text(encoding="utf-8")
        assert ACTIVE_RULE_MARKER in content, f"Missing live S/4 rule in {relative_path}"
        assert "Current operator hold — no live SAP S/4 queries (2026-11-25)" not in content


def test_mes_reporting_skill_routes_live_s4_with_fixed_scope_guardrails() -> None:
    content = (ROOT / ".cline/skills/mes-reporting/SKILL.md").read_text(encoding="utf-8")
    assert "set `live_s4_enabled=true`" in content
    assert "exact SO-scoped `production_order` or `technical_process`" in content
    assert "Do not enable it for broad scans, arbitrary SQL or legacy SAP wrappers." in content
