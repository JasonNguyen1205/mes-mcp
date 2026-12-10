from __future__ import annotations

import inspect
import re
from typing import Any, Callable

from mcp.types import ToolAnnotations

_ACTION_NAME = re.compile(
    r"(?:^|_)(?:write|deliver|create|approve|cancel|restart|publish|trigger|generate|"
    r"delete|update|refresh|attach|continue|retry|recover|execute|sync|save|mutate|send)(?:_|$)",
    re.IGNORECASE,
)
_OPEN_WORLD = re.compile(r"web|http|url|email|slack|external|browser|internet", re.IGNORECASE)


def annotations_for_tool(name: str, description: str = "") -> ToolAnnotations:
    """Return MCP risk hints; annotations inform consent UI and never grant permission."""
    name = str(name or "")
    description = str(description or "")
    action = bool(_ACTION_NAME.search(name)) or any(
        phrase in description.casefold()
        for phrase in (
            "write the", "send the", "restart ", "create and automatically",
            "persist ", "publishes ", "triggers ", "cancels ", "deletes ", "updates ",
        )
    )
    open_world = bool(_OPEN_WORLD.search(name + " " + description))
    if action:
        return ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=open_world,
        )
    read_only = (
        name.startswith((
            "oracle_mes_", "sap_", "mes_", "get_", "list_", "search_", "describe_",
            "trace_", "read_", "run_select", "explain_", "top_sql",
        ))
        or any(
            phrase in description.casefold()
            for phrase in (
                "read-only", "no writes", "does not write", "does not send",
                "metadata-only", "query only", "inspect only",
            )
        )
    )
    if read_only:
        return ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=open_world,
        )
    return ToolAnnotations(openWorldHint=open_world)


def register_tool(server: Any, *args: Any, **kwargs: Any) -> Callable:
    """Register a tool with risk hints and optional reviewed exposure metadata.

    Exposure metadata is consumed by the MES Anything synchronizer. MCP annotations
    remain presentation hints; LiteLLM provider policy remains the authorization boundary.
    """
    exposure = kwargs.pop("exposure", None)
    reviewed_by = kwargs.pop("reviewed_by", None)
    reviewed_at = kwargs.pop("reviewed_at", None)
    review_ref = kwargs.pop("review_ref", None)
    if exposure not in (None, "read_only_verified", "admin_approval_required"):
        raise ValueError(f"Unsupported MCP exposure declaration: {exposure!r}")
    explicit = kwargs.get("annotations")

    def decorator(function: Callable) -> Any:
        name = str(kwargs.get("name") or function.__name__)
        description = str(kwargs.get("description") or inspect.getdoc(function) or "")
        annotations = explicit or annotations_for_tool(name, description)
        if exposure == "read_only_verified":
            if getattr(annotations, "readOnlyHint", False) is not True:
                raise ValueError("read_only_verified requires a positive readOnlyHint")
            if getattr(annotations, "destructiveHint", False) is not False:
                raise ValueError("read_only_verified cannot be destructive")
            if not all((reviewed_by, reviewed_at, review_ref)):
                raise ValueError(
                    "read_only_verified requires reviewed_by, reviewed_at and review_ref"
                )
        function.__mcp_exposure__ = {
            "exposure": exposure,
            "reviewed_by": reviewed_by,
            "reviewed_at": reviewed_at,
            "review_ref": review_ref,
        }
        kwargs["annotations"] = annotations
        return server.tool(*args, **kwargs)(function)

    return decorator
