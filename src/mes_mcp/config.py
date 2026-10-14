from __future__ import annotations

from dataclasses import dataclass
from os import environ
from typing import Mapping

from dotenv import load_dotenv

from .revision import SOURCE_REVISION


@dataclass(slots=True, frozen=True)
class AppSettings:
    name: str = "mes_mcp"
    version: str = SOURCE_REVISION
    library_name: str = "mes_mcp"
    library_namespace: str = "mes.mcp"
    library_description: str = "MES MCP tool library."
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
    model_routing_mode: str = "balanced"
    model_local_first: bool = True
    model_allow_remote: bool = True
    model_escalate_on_high_complexity: bool = True
    model_prefer_cheapest_remote: bool = True
    model_default_token_budget: int = 20_000
    model_default_remote_call_budget: int = 3
    model_default_provider: str = "litellm"
    model_default_name: str = "agent"
    model_default_base_url: str = "http://127.0.0.1:4000/v1"
    model_default_api_key_env: str = "LITELLM_API_KEY"
    model_default_context_window: int = 262_144
    model_default_max_output_tokens: int = 16_384
    model_default_temperature: float = 0.1
    model_default_top_p: float = 0.9
    model_default_thinking: str = "high"
    model_gateway_timeout_seconds: int = 600
    litellm_enabled: bool = True
    litellm_model_name: str = "agent"
    litellm_base_url: str = "http://127.0.0.1:4000/v1"
    litellm_api_key_env: str = "LITELLM_API_KEY"
    litellm_context_window: int = 262_144
    litellm_max_output_tokens: int = 16_384
    litellm_temperature: float = 0.1
    litellm_top_p: float = 0.9
    litellm_timeout_seconds: int = 600
    local_model_enabled: bool = False
    local_model_name: str = "qwen3.6:35b-255k"
    local_model_base_url: str = "http://127.0.0.1:11434/v1"
    local_model_api_key_env: str = ""
    openai_model_enabled: bool = False
    openai_model_name: str = "gpt-4.1-mini"
    openai_model_api_key_env: str = "OPENAI_API_KEY"
    anthropic_model_enabled: bool = False
    anthropic_model_name: str = "claude-3-5-haiku-latest"
    anthropic_model_api_key_env: str = "ANTHROPIC_API_KEY"
    gemini_model_enabled: bool = False
    gemini_model_name: str = "gemini-2.5-flash"
    gemini_model_api_key_env: str = "GEMINI_API_KEY"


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


def _read_float(mapping: Mapping[str, str], key: str, default: float) -> float:
    raw = mapping.get(key, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def load_settings(values: Mapping[str, str] | None = None) -> AppSettings:
    if values is None:
        load_dotenv(override=False)
        source = environ
    else:
        source = values

    def value(key: str, default: str) -> str:
        return _read(source, key, default)

    return AppSettings(
        name=value("MES_MCP_NAME", "mes_mcp"),
        version=value("MES_MCP_VERSION", SOURCE_REVISION),
        library_name=value("MES_MCP_LIBRARY_NAME", "mes_mcp"),
        library_namespace=value("MES_MCP_LIBRARY_NAMESPACE", "mes.mcp"),
        library_description=value("MES_MCP_LIBRARY_DESCRIPTION", "MES MCP tool library."),
        environment=value("MES_MCP_ENV", "development"),
        log_level=value("MES_MCP_LOG_LEVEL", "INFO"),
        transport=value("MES_MCP_TRANSPORT", "stdio"),
        host=value("MES_MCP_HOST", "127.0.0.1"),
        port=_read_int(source, "MES_MCP_PORT", 8000),
        write_policy=value("MES_MCP_WRITE_POLICY", "approval_required"),
        write_auto_approve=_read_bool(source, "MES_MCP_WRITE_AUTO_APPROVE", False),
        write_max_bytes=_read_int(source, "MES_MCP_WRITE_MAX_BYTES", 100_000),
        write_allow_new_files=_read_bool(source, "MES_MCP_WRITE_ALLOW_NEW_FILES", True),
        write_allow_patch_apply=_read_bool(source, "MES_MCP_WRITE_ALLOW_PATCH_APPLY", True),
        model_routing_mode=value("MES_MCP_MODEL_ROUTING_MODE", "balanced"),
        model_local_first=_read_bool(source, "MES_MCP_MODEL_LOCAL_FIRST", True),
        model_allow_remote=_read_bool(source, "MES_MCP_MODEL_ALLOW_REMOTE", True),
        model_escalate_on_high_complexity=_read_bool(source, "MES_MCP_MODEL_ESCALATE_ON_HIGH_COMPLEXITY", True),
        model_prefer_cheapest_remote=_read_bool(source, "MES_MCP_MODEL_PREFER_CHEAPEST_REMOTE", True),
        model_default_token_budget=_read_int(source, "MES_MCP_MODEL_DEFAULT_TOKEN_BUDGET", 20_000),
        model_default_remote_call_budget=_read_int(source, "MES_MCP_MODEL_DEFAULT_REMOTE_CALL_BUDGET", 3),
        model_default_provider=value("MES_MCP_MODEL_DEFAULT_PROVIDER", "litellm"),
        model_default_name=value("MES_MCP_MODEL_DEFAULT_NAME", "agent"),
        model_default_base_url=value("MES_MCP_MODEL_DEFAULT_BASE_URL", "http://127.0.0.1:4000/v1"),
        model_default_api_key_env=value("MES_MCP_MODEL_DEFAULT_API_KEY_ENV", "LITELLM_API_KEY"),
        model_default_context_window=_read_int(source, "MES_MCP_MODEL_DEFAULT_CONTEXT_WINDOW", 262_144),
        model_default_max_output_tokens=_read_int(source, "MES_MCP_MODEL_DEFAULT_MAX_OUTPUT_TOKENS", 16_384),
        model_default_temperature=_read_float(source, "MES_MCP_MODEL_DEFAULT_TEMPERATURE", 0.1),
        model_default_top_p=_read_float(source, "MES_MCP_MODEL_DEFAULT_TOP_P", 0.9),
        model_default_thinking=value("MES_MCP_MODEL_DEFAULT_THINKING", "high"),
        model_gateway_timeout_seconds=_read_int(source, "MES_MCP_MODEL_GATEWAY_TIMEOUT_SECONDS", 600),
        litellm_enabled=_read_bool(source, "MES_MCP_LITELLM_ENABLED", True),
        litellm_model_name=value("MES_MCP_LITELLM_MODEL_NAME", "agent"),
        litellm_base_url=value("MES_MCP_LITELLM_BASE_URL", "http://127.0.0.1:4000/v1"),
        litellm_api_key_env=value("MES_MCP_LITELLM_API_KEY_ENV", "LITELLM_API_KEY"),
        litellm_context_window=_read_int(source, "MES_MCP_LITELLM_CONTEXT_WINDOW", 262_144),
        litellm_max_output_tokens=_read_int(source, "MES_MCP_LITELLM_MAX_OUTPUT_TOKENS", 16_384),
        litellm_temperature=_read_float(source, "MES_MCP_LITELLM_TEMPERATURE", 0.1),
        litellm_top_p=_read_float(source, "MES_MCP_LITELLM_TOP_P", 0.9),
        litellm_timeout_seconds=_read_int(source, "MES_MCP_LITELLM_TIMEOUT_SECONDS", 600),
        local_model_enabled=_read_bool(source, "MES_MCP_LOCAL_MODEL_ENABLED", False),
        local_model_name=value("MES_MCP_LOCAL_MODEL_NAME", "qwen3.6:35b-255k"),
        local_model_base_url=value("MES_MCP_LOCAL_MODEL_BASE_URL", "http://127.0.0.1:11434/v1"),
        local_model_api_key_env=value("MES_MCP_LOCAL_MODEL_API_KEY_ENV", ""),
        openai_model_enabled=_read_bool(source, "MES_MCP_OPENAI_MODEL_ENABLED", False),
        openai_model_name=value("MES_MCP_OPENAI_MODEL_NAME", "gpt-4.1-mini"),
        openai_model_api_key_env=value("MES_MCP_OPENAI_MODEL_API_KEY_ENV", "OPENAI_API_KEY"),
        anthropic_model_enabled=_read_bool(source, "MES_MCP_ANTHROPIC_MODEL_ENABLED", False),
        anthropic_model_name=value("MES_MCP_ANTHROPIC_MODEL_NAME", "claude-3-5-haiku-latest"),
        anthropic_model_api_key_env=value("MES_MCP_ANTHROPIC_MODEL_API_KEY_ENV", "ANTHROPIC_API_KEY"),
        gemini_model_enabled=_read_bool(source, "MES_MCP_GEMINI_MODEL_ENABLED", False),
        gemini_model_name=value("MES_MCP_GEMINI_MODEL_NAME", "gemini-2.5-flash"),
        gemini_model_api_key_env=value("MES_MCP_GEMINI_MODEL_API_KEY_ENV", "GEMINI_API_KEY"),
    )
