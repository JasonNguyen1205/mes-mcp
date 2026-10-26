from __future__ import annotations

import pytest

from mes_mcp.tools.sap import _parse_research_planner_response


def test_parse_research_planner_response_accepts_plain_json() -> None:
    response = '{"done": false, "reason": "need evidence", "steps": []}'

    assert _parse_research_planner_response(response) == {
        "done": False,
        "reason": "need evidence",
        "steps": [],
    }


def test_parse_research_planner_response_accepts_json_fence() -> None:
    response = '```json\n{"done": true, "reason": "uncertain", "steps": []}\n```'

    assert _parse_research_planner_response(response)["done"] is True


@pytest.mark.parametrize("response", ["", "   ", "```json\n\n```"])
def test_parse_research_planner_response_rejects_empty(response: str) -> None:
    with pytest.raises(ValueError, match="empty"):
        _parse_research_planner_response(response)


def test_parse_research_planner_response_rejects_malformed_json() -> None:
    with pytest.raises(ValueError, match="valid JSON"):
        _parse_research_planner_response('{"done": false, "steps": [}')


def test_parse_research_planner_response_rejects_unterminated_fence() -> None:
    with pytest.raises(ValueError, match="unterminated"):
        _parse_research_planner_response('```json\n{"done": true, "steps": []}')


@pytest.mark.parametrize(
    "response, message",
    [
        ('[]', "JSON object"),
        ('{"steps": []}', "boolean 'done'"),
        ('{"done": true, "steps": {}}', "'steps' list"),
    ],
)
def test_parse_research_planner_response_rejects_wrong_shape(
    response: str, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _parse_research_planner_response(response)
