from __future__ import annotations

import os

from mes_mcp.config import load_settings
from mes_mcp.tools.models import _build_model_providers


def test_qwen_litellm_baseline_is_configured() -> None:
    settings = load_settings({})

    assert settings.model_default_provider == "litellm"
    assert settings.model_default_name == "agent"
    assert settings.model_default_base_url == "http://127.0.0.1:4000/v1"
    assert settings.model_default_context_window == 262_144
    assert settings.model_default_max_output_tokens == 16_384
    assert settings.model_default_temperature == 0.1
    assert settings.model_default_top_p == 0.9
    assert settings.model_default_thinking == "high"
    assert settings.model_gateway_timeout_seconds == 600


def test_litellm_provider_profile_matches_runtime_baseline() -> None:
    previous = os.environ.get("LITELLM_API_KEY")
    os.environ["LITELLM_API_KEY"] = "test-key"
    try:
        settings = load_settings({})
        providers = _build_model_providers(settings)
    finally:
        if previous is None:
            os.environ.pop("LITELLM_API_KEY", None)
        else:
            os.environ["LITELLM_API_KEY"] = previous

    provider = next(item for item in providers if item.provider_id == "litellm")

    assert provider.provider_kind == "litellm"
    assert provider.model == "agent"
    assert provider.base_url == "http://127.0.0.1:4000/v1"
    assert provider.context_window == 262_144
    assert provider.max_output_tokens == 16_384
    assert provider.temperature == 0.1
    assert provider.top_p == 0.9
    assert provider.request_timeout_seconds == 600
    assert provider.api_key_available is True
    assert provider.available is True


def test_direct_ollama_is_disabled_by_default() -> None:
    settings = load_settings({})
    providers = _build_model_providers(settings)

    assert all(item.provider_id != "local" for item in providers)
