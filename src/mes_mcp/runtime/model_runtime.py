from __future__ import annotations

import asyncio
import contextlib
import email.parser
import importlib.util
import json
from dataclasses import dataclass
from typing import Any, AsyncIterator
from urllib import error, request
from uuid import uuid4

from ..config import AppSettings
from ..runtime.workspace_memory import memory_store
from ..models.providers import (
    ModelComplexity,
    ModelInvocationChunk,
    ModelInvocationResult,
    ModelProviderProfile,
    ModelRouteRecommendation,
    ModelSession,
    ModelSessionPolicy,
    ModelTaskKind,
    StreamingMode,
)


def _token_estimate(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def _routing_mode_value(settings: AppSettings) -> str:
    if settings.model_routing_mode in {"cost_optimized", "balanced", "local_first", "quality_first"}:
        return settings.model_routing_mode
    return "balanced"


def _json_post(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    *,
    timeout_seconds: int = 120,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(url, data=body, headers=headers, method="POST")
    with request.urlopen(req, timeout=timeout_seconds) as response:
        raw = response.read().decode("utf-8")
    return json.loads(raw)


def _sdk_available(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, tuple):
        return [_json_safe(item) for item in value]
    if isinstance(value, set):
        return [_json_safe(item) for item in sorted(value, key=repr)]
    if hasattr(value, "model_dump"):
        try:
            return _json_safe(value.model_dump(mode="json"))
        except Exception:
            return repr(value)
    return repr(value)


def _extract_text(payload: dict[str, Any], provider_kind: str) -> str:
    if provider_kind in {"local", "litellm", "openai"}:
        choices = payload.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            content = message.get("content")
            if isinstance(content, str):
                return content
        return ""
    if provider_kind == "anthropic":
        content = payload.get("content") or []
        text_chunks = [item.get("text", "") for item in content if item.get("type") == "text"]
        return "".join(text_chunks)
    if provider_kind == "gemini":
        candidates = payload.get("candidates") or []
        if candidates:
            parts = (((candidates[0].get("content") or {}).get("parts")) or [])
            return "".join(part.get("text", "") for part in parts)
    return ""


def _messages_for_provider(
    system_prompt: str | None,
    prompt: str,
) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    return messages


def _call_openai_compatible(
    provider: ModelProviderProfile,
    *,
    system_prompt: str | None,
    prompt: str,
    max_output_tokens: int,
) -> tuple[str, dict[str, Any]]:
    base_url = (provider.base_url or "https://api.openai.com/v1").rstrip("/")
    api_key = None
    if provider.provider_kind == "local":
        api_key = "ollama"
    elif provider.provider_kind in {"litellm", "openai"}:
        from os import environ

        default_env = "LITELLM_API_KEY" if provider.provider_kind == "litellm" else "OPENAI_API_KEY"
        api_key = environ.get(provider.api_key_env or default_env)
        if not api_key:
            raise RuntimeError(f"Missing API key env var: {provider.api_key_env or default_env}")

    payload = {
        "model": provider.model,
        "messages": _messages_for_provider(system_prompt, prompt),
        "max_tokens": min(max_output_tokens, provider.max_output_tokens)
        if provider.max_output_tokens is not None
        else max_output_tokens,
    }
    if provider.temperature is not None:
        payload["temperature"] = provider.temperature
    if provider.top_p is not None:
        payload["top_p"] = provider.top_p
    headers = {"Content-Type": "application/json"}
    if provider.provider_kind in {"litellm", "openai"}:
        headers["Authorization"] = f"Bearer {api_key}"
    response = _json_post(
        f"{base_url}/chat/completions",
        headers,
        payload,
        timeout_seconds=provider.request_timeout_seconds,
    )
    return _extract_text(response, provider.provider_kind), response


def _call_anthropic(
    provider: ModelProviderProfile,
    *,
    system_prompt: str | None,
    prompt: str,
    max_output_tokens: int,
) -> tuple[str, dict[str, Any]]:
    from os import environ

    api_key = environ.get(provider.api_key_env or "ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError(f"Missing API key env var: {provider.api_key_env or 'ANTHROPIC_API_KEY'}")

    payload = {
        "model": provider.model,
        "max_tokens": max_output_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system_prompt:
        payload["system"] = system_prompt
    response = _json_post(
        (provider.base_url or "https://api.anthropic.com/v1").rstrip("/") + "/messages",
        {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        payload,
    )
    return _extract_text(response, provider.provider_kind), response


def _call_gemini(
    provider: ModelProviderProfile,
    *,
    system_prompt: str | None,
    prompt: str,
    max_output_tokens: int,
) -> tuple[str, dict[str, Any]]:
    from os import environ

    api_key = environ.get(provider.api_key_env or "GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(f"Missing API key env var: {provider.api_key_env or 'GEMINI_API_KEY'}")

    url = (
        provider.base_url
        or "https://generativelanguage.googleapis.com/v1beta"
    ).rstrip("/")
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": max_output_tokens},
    }
    if system_prompt:
        payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}

    response = _json_post(
        f"{url}/models/{provider.model}:generateContent?key={api_key}",
        {"Content-Type": "application/json"},
        payload,
    )
    return _extract_text(response, provider.provider_kind), response


def _call_sdk_if_available(
    provider: ModelProviderProfile,
    *,
    system_prompt: str | None,
    prompt: str,
    max_output_tokens: int,
) -> tuple[str, dict[str, Any]] | None:
    if provider.provider_kind == "local" and _sdk_available("ollama"):
        from ollama import Client

        client = Client(host=provider.base_url)
        response = client.chat(
            model=provider.model,
            messages=_messages_for_provider(system_prompt, prompt),
            stream=False,
        )
        text = getattr(getattr(response, "message", None), "content", "") or ""
        return text, {"backend": "ollama", "raw": response}

    if provider.provider_kind == "openai" and _sdk_available("openai"):
        from os import environ

        from openai import OpenAI

        client = OpenAI(
            api_key=environ.get(provider.api_key_env or "OPENAI_API_KEY"),
            base_url=provider.base_url,
        )
        response = client.chat.completions.create(
            model=provider.model,
            messages=_messages_for_provider(system_prompt, prompt),
        )
        text = response.choices[0].message.content or ""
        return text, {"backend": "openai", "raw": _json_safe(response)}

    if provider.provider_kind == "anthropic" and _sdk_available("anthropic"):
        from os import environ

        from anthropic import Anthropic

        client = Anthropic(api_key=environ.get(provider.api_key_env or "ANTHROPIC_API_KEY"))
        response = client.messages.create(
            max_tokens=max_output_tokens,
            model=provider.model,
            system=system_prompt or "",
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(
            block.text for block in response.content if getattr(block, "type", "") == "text"
        )
        return text, {"backend": "anthropic", "raw": _json_safe(response)}

    if provider.provider_kind == "gemini" and _sdk_available("google.genai"):
        from os import environ

        from google import genai

        client = genai.Client(api_key=environ.get(provider.api_key_env or "GEMINI_API_KEY"))
        full_prompt = prompt if not system_prompt else f"{system_prompt}\n\n{prompt}"
        response = client.models.generate_content(model=provider.model, contents=full_prompt)
        return response.text or "", {"backend": "gemini", "raw": _json_safe(response)}

    return None


def invoke_model(
    *,
    settings: AppSettings,
    provider: ModelProviderProfile,
    task_kind: ModelTaskKind,
    complexity: ModelComplexity,
    prompt: str,
    system_prompt: str | None,
    max_output_tokens: int,
    session: ModelSession | None = None,
    route: ModelRouteRecommendation | None = None,
    policy: ModelSessionPolicy | None = None,
    workspace_root: str | None = None,
    manifest_hash: str | None = None,
    snapshot_hash: str | None = None,
    plan_hash: str | None = None,
    use_cache: bool = True,
) -> ModelInvocationResult:
    memory = memory_store(workspace_root)
    remembered_context = memory.context()
    remembered_manifest_hash = remembered_context.manifest_hash if remembered_context else None
    remembered_snapshot_hash = remembered_context.snapshot_hash if remembered_context else None
    remembered_plan_hash = remembered_context.plan_hash if remembered_context else None
    cache_key = memory.model_cache_key(
        provider_id=provider.provider_id,
        task_kind=task_kind,
        complexity=complexity,
        routing_mode=_routing_mode_value(settings),
        prompt=prompt,
        system_prompt=system_prompt,
        manifest_hash=manifest_hash or remembered_manifest_hash,
        snapshot_hash=snapshot_hash or remembered_snapshot_hash,
        plan_hash=plan_hash or remembered_plan_hash,
        workspace_root=workspace_root,
    )
    if use_cache:
        cached = memory.get_cached_invocation(cache_key)
        if cached is not None:
            cached.raw_metadata = {**(cached.raw_metadata or {}), "cache_hit": True, "cache_key": cache_key}
            return cached

    selected = _call_sdk_if_available(
        provider,
        system_prompt=system_prompt,
        prompt=prompt,
        max_output_tokens=max_output_tokens,
    )
    raw_metadata: dict[str, Any]
    if selected is None:
        if provider.provider_kind in {"local", "litellm", "openai"}:
            response_text, raw_metadata = _call_openai_compatible(
                provider,
                system_prompt=system_prompt,
                prompt=prompt,
                max_output_tokens=max_output_tokens,
            )
        elif provider.provider_kind == "anthropic":
            response_text, raw_metadata = _call_anthropic(
                provider,
                system_prompt=system_prompt,
                prompt=prompt,
                max_output_tokens=max_output_tokens,
            )
        elif provider.provider_kind == "gemini":
            response_text, raw_metadata = _call_gemini(
                provider,
                system_prompt=system_prompt,
                prompt=prompt,
                max_output_tokens=max_output_tokens,
            )
        else:
            raise RuntimeError(f"Unsupported provider kind: {provider.provider_kind}")
    else:
        response_text, raw_metadata = selected

    route = route or ModelRouteRecommendation(
        task_kind=task_kind,
        complexity=complexity,
        routing_mode=_routing_mode_value(settings),
        selected_provider_id=provider.provider_id,
        selected_provider_kind=provider.provider_kind,
        selected_model=provider.model,
        fallback_provider_ids=[],
        rationale=[],
        estimated_cost_tier=provider.cost_tier,
        estimated_latency_tier=provider.latency_tier,
        confidence=1.0,
        notes=[],
    )
    result = ModelInvocationResult(
        invocation_id=uuid4().hex[:16],
        session_id=session.session_id if session else None,
        task_kind=task_kind,
        complexity=complexity,
        routing_mode=route.routing_mode,
        selected_provider_id=provider.provider_id,
        selected_provider_kind=provider.provider_kind,
        selected_model=provider.model,
        fallback_provider_ids=route.fallback_provider_ids,
        input_text=prompt,
        system_prompt=system_prompt,
        response_text=response_text,
        estimated_input_tokens=_token_estimate(prompt),
        estimated_output_tokens=_token_estimate(response_text),
        policy_notes=[] if policy is None else [
            f"local_first={policy.local_first}",
            f"allow_remote={policy.allow_remote}",
            f"token_budget={policy.token_budget}",
            f"remote_call_budget={policy.remote_call_budget}",
        ],
        provider_notes=[provider.provider_kind, f"backend={raw_metadata.get('backend', 'sdk/http')}"],
        raw_metadata={**raw_metadata, "cache_hit": False, "cache_key": cache_key},
    )
    memory.store_invocation(
        key=cache_key,
        kind="model_invocation",
        provider_id=provider.provider_id,
        task_kind=task_kind,
        result=result,
        manifest_hash=manifest_hash or remembered_manifest_hash,
        snapshot_hash=snapshot_hash or remembered_snapshot_hash,
        plan_hash=plan_hash or remembered_plan_hash,
        metadata={"cache_hit": False},
    )
    return result


@dataclass(slots=True)
class ModelRuntimeAdapter:
    settings: AppSettings

    def invoke(
        self,
        *,
        provider: ModelProviderProfile,
        task_kind: ModelTaskKind,
        complexity: ModelComplexity,
        prompt: str,
        system_prompt: str | None = None,
        max_output_tokens: int = 1024,
        session: ModelSession | None = None,
        route: ModelRouteRecommendation | None = None,
        policy: ModelSessionPolicy | None = None,
    ) -> ModelInvocationResult:
        return invoke_model(
            settings=self.settings,
            provider=provider,
            task_kind=task_kind,
            complexity=complexity,
            prompt=prompt,
            system_prompt=system_prompt,
            max_output_tokens=max_output_tokens,
            session=session,
            route=route,
            policy=policy,
        )
