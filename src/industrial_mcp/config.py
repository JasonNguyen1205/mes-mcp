from __future__ import annotations

from dataclasses import dataclass
from os import environ
from typing import Mapping


@dataclass(slots=True, frozen=True)
class AppSettings:
    name: str = "fcoder-mcp"
    version: str = "0.3.0"
    library_name: str = "fcoder-mcp"
    library_namespace: str = "fcoder.mcp"
    library_description: str = "FCoder MCP tool library."
    environment: str = "development"
    log_level: str = "INFO"
    transport: str = "stdio"
    host: str = "127.0.0.1"
    port: int = 8000
    write_policy: str = "approval_required"
    write_auto_approve: bool = False
    write_max_bytes: int = 100_000
    write_allow_new_files: bool = True
    write_allow_patch_apply: bool = True


def _read(mapping: Mapping[str, str], key: str, default: str) -> str:
    value = mapping.get(key, "").strip()
    return value or default


def _read_bool(mapping: Mapping[str, str], key: str, default: bool) -> bool:
    value = mapping.get(key)
    if value is None or not value.strip():
        return default
    normalized = value.strip().lower()
    return normalized in {"1", "true", "yes", "on"}


def _read_int(mapping: Mapping[str, str], key: str, default: int) -> int:
    raw = mapping.get(key, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def load_settings(values: Mapping[str, str] | None = None) -> AppSettings:
    source = environ if values is None else values

    return AppSettings(
        name=_read(
            source,
            "FCODER_MCP_NAME",
            _read(source, "INDUSTRIAL_MCP_NAME", "fcoder-mcp"),
        ),
        version=_read(source, "FCODER_MCP_VERSION", _read(source, "INDUSTRIAL_MCP_VERSION", "0.3.0")),
        library_name=_read(
            source,
            "FCODER_MCP_LIBRARY_NAME",
            _read(source, "INDUSTRIAL_MCP_LIBRARY_NAME", "fcoder-mcp"),
        ),
        library_namespace=_read(
            source, "INDUSTRIAL_MCP_LIBRARY_NAMESPACE", "fcoder.mcp"
        ),
        library_description=_read(
            source,
            "FCODER_MCP_LIBRARY_DESCRIPTION",
            _read(
                source,
                "INDUSTRIAL_MCP_LIBRARY_DESCRIPTION",
                "FCoder MCP tool library.",
            ),
        ),
        environment=_read(source, "FCODER_MCP_ENV", _read(source, "INDUSTRIAL_MCP_ENV", "development")),
        log_level=_read(source, "FCODER_MCP_LOG_LEVEL", _read(source, "INDUSTRIAL_MCP_LOG_LEVEL", "INFO")),
        transport=_read(source, "FCODER_MCP_TRANSPORT", _read(source, "INDUSTRIAL_MCP_TRANSPORT", "stdio")),
        host=_read(source, "FCODER_MCP_HOST", _read(source, "INDUSTRIAL_MCP_HOST", "127.0.0.1")),
        port=_read_int(source, "FCODER_MCP_PORT", _read_int(source, "INDUSTRIAL_MCP_PORT", 8000)),
        write_policy=_read(
            source,
            "FCODER_MCP_WRITE_POLICY",
            _read(source, "INDUSTRIAL_MCP_WRITE_POLICY", "approval_required"),
        ),
        write_auto_approve=_read_bool(
            source,
            "FCODER_MCP_WRITE_AUTO_APPROVE",
            _read_bool(source, "INDUSTRIAL_MCP_WRITE_AUTO_APPROVE", False),
        ),
        write_max_bytes=_read_int(
            source,
            "FCODER_MCP_WRITE_MAX_BYTES",
            _read_int(source, "INDUSTRIAL_MCP_WRITE_MAX_BYTES", 100_000),
        ),
        write_allow_new_files=_read_bool(
            source,
            "FCODER_MCP_WRITE_ALLOW_NEW_FILES",
            _read_bool(source, "INDUSTRIAL_MCP_WRITE_ALLOW_NEW_FILES", True),
        ),
        write_allow_patch_apply=_read_bool(
            source,
            "FCODER_MCP_WRITE_ALLOW_PATCH_APPLY",
            _read_bool(source, "INDUSTRIAL_MCP_WRITE_ALLOW_PATCH_APPLY", True),
        ),
    )
