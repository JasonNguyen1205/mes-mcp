from __future__ import annotations

import json
from datetime import UTC, datetime
from os import environ
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastmcp import FastMCP

from ..bundles import ToolBundle
from ..config import AppSettings
from ..models.library import ToolDescriptor
from ..models.providers import (
    CostTier,
    LatencyTier,
    ModelComplexity,
    ModelInvocationResult,
    ModelProviderProfile,
    ModelRouteRecommendation,
    ModelSession,
    ModelSessionPolicy,
    ModelSessionState,
    ModelSessionStatus,
    ModelStrategy,
    ModelTaskKind,
    ProviderKind,
    RoutingMode,
)
from ..runtime.model_runtime import invoke_model as invoke_model_runtime
from ..runtime.workspace_memory import memory_store
from ..tool_metadata import register_tool


def _env_present(env_name: str | None) -> bool:
    if not env_name:
        return False
    return bool(environ.get(env_name, "").strip())


def _routing_mode_value(settings: AppSettings) -> RoutingMode:
    if settings.model_routing_mode in {
        "cost_optimized",
        "balanced",
        "local_first",
        "quality_first",
    }:
        return settings.model_routing_mode
    return "balanced"


def _sessions_path() -> Path:
    path = Path.cwd().resolve() / ".mes_mcp"
    path.mkdir(parents=True, exist_ok=True)
    return path / "model_sessions.json"


_MODEL_SESSIONS: dict[str, ModelSession] = {}


def _load_model_sessions() -> dict[str, ModelSession]:
    path = _sessions_path()
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    sessions: dict[str, ModelSession] = {}
    for item in payload if isinstance(payload, list) else []:
        try:
            session = ModelSession.model_validate(item)
        except Exception:
            continue
        sessions[session.session_id] = session
    return sessions


def _save_model_sessions() -> None:
    payload = [
        session.model_dump(mode="json")
        for session in sorted(
            _MODEL_SESSIONS.values(), key=lambda item: item.updated_at, reverse=True
        )
    ]
    _sessions_path().write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


_MODEL_SESSIONS.update(_load_model_sessions())


def _memory_summary() -> dict[str, Any]:
    return memory_store().summary().model_dump(mode="json")


def _remember_workspace_context(
    *,
    manifest_hash: str | None = None,
    snapshot_hash: str | None = None,
    plan_hash: str | None = None,
    source: str = "agent",
    notes: list[str] | None = None,
) -> dict[str, Any]:
    store = memory_store()
    context = store.remember_context(
        manifest_hash=manifest_hash,
        snapshot_hash=snapshot_hash,
        plan_hash=plan_hash,
        source=source,
        notes=notes,
    )
    return context.model_dump(mode="json")


def _provider_profile(
    *,
    provider_id: str,
    provider_kind: ProviderKind,
    model: str,
    enabled: bool,
    base_url: str | None = None,
    api_key_env: str | None = None,
    cost_tier: CostTier,
    latency_tier: LatencyTier,
    context_window: int | None = None,
    supports_tools: bool = True,
    supports_streaming: bool = True,
    supports_json_mode: bool = True,
    max_output_tokens: int | None = None,
    temperature: float | None = None,
    top_p: float | None = None,
    request_timeout_seconds: int = 120,
    notes: list[str] | None = None,
) -> ModelProviderProfile:
    api_key_available = _env_present(api_key_env)
    available = enabled and (provider_kind == "local" or api_key_available or not api_key_env)
    profile_notes = list(notes or [])
    if provider_kind == "local":
        profile_notes.append("Local provider is preferred for low-cost planning and summarization.")
    elif not api_key_available and api_key_env:
        profile_notes.append(f"Set {api_key_env} to enable this provider.")

    return ModelProviderProfile(
        provider_id=provider_id,
        provider_kind=provider_kind,
        model=model,
        enabled=enabled,
        available=available,
        base_url=base_url,
        api_key_env=api_key_env,
        api_key_available=api_key_available,
        cost_tier=cost_tier,
        latency_tier=latency_tier,
        context_window=context_window,
        supports_tools=supports_tools,
        supports_streaming=supports_streaming,
        supports_json_mode=supports_json_mode,
        max_output_tokens=max_output_tokens,
        temperature=temperature,
        top_p=top_p,
        request_timeout_seconds=request_timeout_seconds,
        notes=profile_notes,
    )


def _build_model_providers(settings: AppSettings) -> list[ModelProviderProfile]:
    providers = [
        _provider_profile(
            provider_id="litellm",
            provider_kind="litellm",
            model=settings.litellm_model_name,
            enabled=settings.litellm_enabled,
            base_url=settings.litellm_base_url,
            api_key_env=settings.litellm_api_key_env,
            cost_tier="low",
            latency_tier="medium",
            context_window=settings.litellm_context_window,
            supports_tools=True,
            supports_streaming=True,
            supports_json_mode=True,
            max_output_tokens=settings.litellm_max_output_tokens,
            temperature=settings.litellm_temperature,
            top_p=settings.litellm_top_p,
            request_timeout_seconds=settings.litellm_timeout_seconds,
            notes=[
                "Primary local gateway for MES Intelligence.",
                "Routes through LiteLLM :4000 to Ollama :11434.",
                "Default backend is Qwen3.6 35B A3B Q4_K_M with 256K context.",
            ],
        ),
        _provider_profile(
            provider_id="local",
            provider_kind="local",
            model=settings.local_model_name,
            enabled=settings.local_model_enabled,
            base_url=settings.local_model_base_url,
            api_key_env=settings.local_model_api_key_env or None,
            cost_tier="free",
            latency_tier="low",
            context_window=32_000,
            notes=["Use for planning, summarization, and cheap agent loops."],
        ),
        _provider_profile(
            provider_id="openai",
            provider_kind="openai",
            model=settings.openai_model_name,
            enabled=settings.openai_model_enabled,
            api_key_env=settings.openai_model_api_key_env or None,
            cost_tier="low",
            latency_tier="low",
            context_window=128_000,
            notes=["Use when higher coding quality is worth the API cost."],
        ),
        _provider_profile(
            provider_id="anthropic",
            provider_kind="anthropic",
            model=settings.anthropic_model_name,
            enabled=settings.anthropic_model_enabled,
            api_key_env=settings.anthropic_model_api_key_env or None,
            cost_tier="medium",
            latency_tier="medium",
            context_window=200_000,
            notes=["Use for long-context reasoning or reviewer-style analysis."],
        ),
        _provider_profile(
            provider_id="gemini",
            provider_kind="gemini",
            model=settings.gemini_model_name,
            enabled=settings.gemini_model_enabled,
            api_key_env=settings.gemini_model_api_key_env or None,
            cost_tier="low",
            latency_tier="low",
            context_window=1_000_000,
            notes=["Use when very long context or low-cost online inference is required."],
        ),
    ]
    return [provider for provider in providers if provider.enabled]


def _default_session_policy(settings: AppSettings) -> ModelSessionPolicy:
    return ModelSessionPolicy(
        local_first=settings.model_local_first,
        allow_remote=settings.model_allow_remote,
        token_budget=settings.model_default_token_budget,
        remote_call_budget=settings.model_default_remote_call_budget,
        escalate_on_high_complexity=settings.model_escalate_on_high_complexity,
        prefer_cheapest_remote=settings.model_prefer_cheapest_remote,
    )


def _session_summary(session: ModelSession) -> dict[str, object]:
    return session.model_dump(mode="json")


def _store_model_session(
    *,
    objective: str,
    settings: AppSettings,
    routing_mode: RoutingMode | None = None,
    policy: ModelSessionPolicy | None = None,
    preferred_provider_id: str | None = None,
    notes: list[str] | None = None,
) -> ModelSession:
    session = ModelSession(
        session_id=uuid4().hex[:16],
        objective=objective,
        status=ModelSessionStatus.ACTIVE,
        created_at=datetime.now(tz=UTC),
        updated_at=datetime.now(tz=UTC),
        routing_mode=routing_mode or _routing_mode_value(settings),
        policy=policy or _default_session_policy(settings),
        preferred_provider_id=preferred_provider_id,
        notes=notes or [],
    )
    _MODEL_SESSIONS[session.session_id] = session
    _save_model_sessions()
    return session


def _get_model_session(session_id: str) -> ModelSession:
    requested = str(session_id or "").strip()
    if requested.lower() == "current":
        _MODEL_SESSIONS.update(_load_model_sessions())
        active = [
            session for session in _MODEL_SESSIONS.values()
            if str(session.status).lower() == "active"
        ]
        session = max(active, key=lambda item: item.updated_at) if active else None
    else:
        session = _MODEL_SESSIONS.get(requested)
        if session is None:
            # Tool calls can be served by another worker/process that updated the
            # persisted registry after this module was imported. Refresh once on miss.
            _MODEL_SESSIONS.update(_load_model_sessions())
            session = _MODEL_SESSIONS.get(requested)
    if session is None:
        raise KeyError(f"Unknown or inactive session_id: {session_id}")
    return session


def _update_model_session(
    session_id: str,
    *,
    status: ModelSessionState | None = None,
    note: str | None = None,
    preferred_provider_id: str | None = None,
    estimated_input_tokens: int | None = None,
    estimated_output_tokens: int | None = None,
    remote_call: bool = False,
    local_call: bool = False,
) -> ModelSession:
    session = _get_model_session(session_id)
    updated = session.model_copy(update={"updated_at": datetime.now(tz=UTC)})
    if status is not None:
        updated.status = status
    if preferred_provider_id is not None:
        updated.preferred_provider_id = preferred_provider_id
    if estimated_input_tokens is not None:
        updated.estimated_input_tokens += estimated_input_tokens
    if estimated_output_tokens is not None:
        updated.estimated_output_tokens += estimated_output_tokens
    updated.call_count += 1 if (remote_call or local_call or note is not None) else 0
    if remote_call:
        updated.remote_call_count += 1
    if local_call:
        updated.local_call_count += 1
    if note:
        updated.notes.append(note)
    _MODEL_SESSIONS[updated.session_id] = updated
    _save_model_sessions()
    return updated


def _should_force_local(
    *,
    session: ModelSession | None,
    task_kind: ModelTaskKind,
    complexity: ModelComplexity,
    estimated_prompt_tokens: int,
    max_output_tokens: int,
) -> tuple[bool, list[str]]:
    notes: list[str] = []
    if session is None:
        return False, notes

    policy = session.policy
    estimated_total_tokens = estimated_prompt_tokens + max_output_tokens

    if not policy.allow_remote:
        notes.append("Remote escalation is disabled by session policy.")
        return True, notes

    if policy.local_first and task_kind in set(policy.local_only_tasks):
        notes.append(f"{task_kind} is forced local by session policy.")
        return True, notes

    if policy.token_budget is not None:
        remaining = policy.token_budget - (session.estimated_input_tokens + session.estimated_output_tokens + policy.reserved_tokens)
        if remaining <= estimated_total_tokens:
            notes.append("Token budget is low; forcing local execution.")
            return True, notes

    if policy.remote_call_budget is not None and session.remote_call_count >= policy.remote_call_budget:
        notes.append("Remote call budget exhausted; forcing local execution.")
        return True, notes

    if policy.local_first and complexity == "low":
        notes.append("Low-complexity task stays local under local-first policy.")
        return True, notes

    return False, notes


def _route_with_policy(
    settings: AppSettings,
    *,
    session: ModelSession | None,
    task_kind: ModelTaskKind,
    complexity: ModelComplexity,
    prompt: str,
    max_output_tokens: int,
    needs_tools: bool,
) -> tuple[ModelRouteRecommendation, list[str]]:
    estimated_prompt_tokens = max(1, (len(prompt) + 3) // 4)
    force_local, policy_notes = _should_force_local(
        session=session,
        task_kind=task_kind,
        complexity=complexity,
        estimated_prompt_tokens=estimated_prompt_tokens,
        max_output_tokens=max_output_tokens,
    )

    providers = _build_model_providers(settings)
    if session is not None and session.preferred_provider_id:
        providers = sorted(
            providers,
            key=lambda provider: provider.provider_id != session.preferred_provider_id,
        )

    if force_local:
        local_provider = next((provider for provider in providers if provider.provider_kind == "local" and provider.available), None)
        if local_provider is None:
            policy_notes.append("Local provider is unavailable; falling back to normal routing.")
        else:
            recommendation = ModelRouteRecommendation(
                task_kind=task_kind,
                complexity=complexity,
                routing_mode=_routing_mode_value(settings),
                selected_provider_id=local_provider.provider_id,
                selected_provider_kind=local_provider.provider_kind,
                selected_model=local_provider.model,
                fallback_provider_ids=[provider.provider_id for provider in providers if provider.provider_id != local_provider.provider_id],
                rationale=["Session policy selected local-first execution."],
                estimated_cost_tier=local_provider.cost_tier,
                estimated_latency_tier=local_provider.latency_tier,
                confidence=1.0,
                notes=policy_notes,
            )
            return recommendation, policy_notes

    route = _select_route(
        settings,
        task_kind=task_kind,
        complexity=complexity,
        context_window=estimated_prompt_tokens + max_output_tokens,
        needs_tools=needs_tools,
    )
    if policy_notes:
        route.notes.extend(policy_notes)
        route.rationale.extend(policy_notes)
    return route, policy_notes


def _estimate_route(
    provider: ModelProviderProfile,
    *,
    task_kind: ModelTaskKind,
    complexity: ModelComplexity,
    routing_mode: RoutingMode,
    needs_tools: bool,
    context_window: int | None,
) -> tuple[float, list[str]]:
    score = 0.0
    rationale: list[str] = []

    if provider.provider_kind == "local":
        score += 4.0
        rationale.append("Local provider minimizes API spend.")
    elif provider.provider_kind == "openai":
        score += 3.0
        rationale.append("OpenAI provider balances quality and cost.")
    elif provider.provider_kind == "anthropic":
        score += 3.2
        rationale.append("Anthropic provider is strong for long-context reasoning.")
    elif provider.provider_kind == "gemini":
        score += 3.1
        rationale.append("Gemini provider is useful for long context and low-cost online work.")

    if routing_mode == "local_first" and provider.provider_kind == "local":
        score += 6.0
        rationale.append("local_first mode prefers local execution.")
    elif routing_mode == "quality_first" and provider.provider_kind != "local":
        score += 4.0
        rationale.append("quality_first mode prefers hosted providers.")
    elif routing_mode == "cost_optimized":
        if provider.provider_kind == "local":
            score += 5.0
        elif provider.cost_tier in {"free", "low"}:
            score += 2.0
    else:
        score += 1.0

    if task_kind in {"planning", "summarization"} and provider.provider_kind == "local":
        score += 4.0
        rationale.append(f"{task_kind} is cheap to run locally.")
    if task_kind in {"coding", "review"} and provider.provider_kind != "local":
        score += 2.5
        rationale.append(f"{task_kind} may benefit from a hosted provider.")
    if task_kind == "tool_use" and needs_tools and not provider.supports_tools:
        score -= 10.0
        rationale.append("Provider lacks tool-use support.")

    if complexity == "high" and provider.provider_kind != "local":
        score += 3.0
        rationale.append("High complexity favors hosted reasoning.")
    elif complexity == "low" and provider.provider_kind == "local":
        score += 2.5
        rationale.append("Low complexity is a good fit for local inference.")

    if context_window is not None and provider.context_window is not None:
        if provider.context_window >= context_window:
            score += 1.5
        else:
            score -= 4.0
            rationale.append("Context window is smaller than requested.")

    if not provider.available:
        score -= 50.0
        rationale.append("Provider is not currently available.")

    return score, rationale


def _select_route(
    settings: AppSettings,
    *,
    task_kind: ModelTaskKind,
    complexity: ModelComplexity,
    context_window: int | None,
    needs_tools: bool,
) -> ModelRouteRecommendation:
    routing_mode = _routing_mode_value(settings)
    providers = _build_model_providers(settings)
    if not providers:
        return ModelRouteRecommendation(
            task_kind=task_kind,
            complexity=complexity,
            routing_mode=routing_mode,
            selected_provider_id="unavailable",
            selected_provider_kind="local",
            selected_model=settings.local_model_name,
            fallback_provider_ids=[],
            rationale=[
                "No providers are currently enabled.",
                "Set at least one local or hosted provider in the environment.",
            ],
            estimated_cost_tier="high",
            estimated_latency_tier="high",
            confidence=0.0,
            notes=["Model routing is configured but no provider is available."],
        )

    ranked: list[tuple[float, ModelProviderProfile, list[str]]] = []
    for provider in providers:
        score, rationale = _estimate_route(
            provider,
            task_kind=task_kind,
            complexity=complexity,
            routing_mode=routing_mode,
            needs_tools=needs_tools,
            context_window=context_window,
        )
        ranked.append((score, provider, rationale))

    ranked.sort(key=lambda item: item[0], reverse=True)
    selected_score, selected_provider, rationale = ranked[0]
    fallback_provider_ids = [provider.provider_id for _, provider, _ in ranked[1:]]

    return ModelRouteRecommendation(
        task_kind=task_kind,
        complexity=complexity,
        routing_mode=routing_mode,
        selected_provider_id=selected_provider.provider_id,
        selected_provider_kind=selected_provider.provider_kind,
        selected_model=selected_provider.model,
        fallback_provider_ids=fallback_provider_ids,
        rationale=rationale or ["Selected the highest-scoring available provider."],
        estimated_cost_tier=selected_provider.cost_tier,
        estimated_latency_tier=selected_provider.latency_tier,
        confidence=min(max(0.5 + (selected_score / 20.0), 0.0), 1.0),
        notes=[
            "Prefer local providers for planning, summarization, and cheap agent loops.",
            "Use hosted providers when quality or context size matters more than cost.",
        ],
    )


def _model_strategy(settings: AppSettings) -> ModelStrategy:
    providers = _build_model_providers(settings)
    return ModelStrategy(
        routing_mode=_routing_mode_value(settings),
        providers=providers,
        recommended_routes=[
            _select_route(
                settings,
                task_kind="planning",
                complexity="low",
                context_window=8_000,
                needs_tools=False,
            ),
            _select_route(
                settings,
                task_kind="coding",
                complexity="medium",
                context_window=16_000,
                needs_tools=True,
            ),
            _select_route(
                settings,
                task_kind="review",
                complexity="high",
                context_window=32_000,
                needs_tools=True,
            ),
            _select_route(
                settings,
                task_kind="summarization",
                complexity="low",
                context_window=4_000,
                needs_tools=False,
            ),
        ],
        policy_notes=[
            "Use the local provider first for low-cost tasks and short-context reasoning.",
            "Escalate to hosted providers only when quality, context, or tool use justifies the spend.",
            "Prefer cheaper online providers for medium tasks before moving to high-cost ones.",
        ],
        cost_saving_rules=[
            "Cache snapshot, plan, and manifest results in the agent layer.",
            "Use local models for planning, summarization, and bookkeeping.",
            "Reserve hosted providers for high-complexity coding and review tasks.",
            "Keep tool-heavy loops short and deterministic whenever possible.",
        ],
        runtime_notes={
            "enabled_provider_count": len([provider for provider in providers if provider.available]),
            "total_provider_count": len(providers),
        },
    )


def build_model_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(
            name="list_model_providers",
            namespace="models",
            description="List configured local and hosted model providers.",
            tags=["models", "providers", "routing", "industrial"],
        ),
        ToolDescriptor(
            name="get_workspace_memory",
            namespace="models",
            description="Return the current workspace memory summary.",
            tags=["models", "memory", "cache", "industrial"],
        ),
        ToolDescriptor(
            name="remember_workspace_context",
            namespace="models",
            description="Remember manifest, snapshot, or plan hashes for the current workspace.",
            tags=["models", "memory", "cache", "industrial"],
        ),
        ToolDescriptor(
            name="clear_workspace_memory",
            namespace="models",
            description="Clear the current workspace memory cache.",
            tags=["models", "memory", "cache", "industrial"],
        ),
        ToolDescriptor(
            name="start_model_session",
            namespace="models",
            description="Start a budget-aware model session.",
            tags=["models", "session", "budget", "industrial"],
        ),
        ToolDescriptor(
            name="update_model_session",
            namespace="models",
            description="Update a model session with new usage or notes.",
            tags=["models", "session", "budget", "industrial"],
        ),
        ToolDescriptor(
            name="get_model_session",
            namespace="models",
            description="Read a model session by session identifier.",
            tags=["models", "session", "budget", "industrial"],
        ),
        ToolDescriptor(
            name="list_model_sessions",
            namespace="models",
            description="List active model sessions.",
            tags=["models", "session", "budget", "industrial"],
        ),
        ToolDescriptor(
            name="recommend_model_route",
            namespace="models",
            description="Recommend the cheapest viable route for a model task.",
            tags=["models", "routing", "cost", "industrial"],
        ),
        ToolDescriptor(
            name="invoke_model",
            namespace="models",
            description="Invoke a real provider through the Industrial model runtime.",
            tags=["models", "invoke", "runtime", "industrial"],
        ),
        ToolDescriptor(
            name="get_model_strategy",
            namespace="models",
            description="Return the active model routing strategy for MES MCP.",
            tags=["models", "strategy", "routing", "industrial"],
        ),
    )

    def register(server: FastMCP, settings: AppSettings, library) -> None:
        @register_tool(server,
            name="list_model_providers",
            description="List configured local and hosted model providers.",
        )
        def list_model_providers() -> list[dict[str, Any]]:
            return [provider.model_dump(mode="json") for provider in _build_model_providers(settings)]

        @register_tool(server,
            name="get_workspace_memory",
            description="Return the current workspace memory summary.",
        )
        def get_workspace_memory() -> dict[str, Any]:
            return _memory_summary()

        @register_tool(server,
            name="remember_workspace_context",
            description="Remember manifest, snapshot, or plan hashes for the current workspace.",
        )
        def remember_workspace_context(
            manifest_hash: str | None = None,
            snapshot_hash: str | None = None,
            plan_hash: str | None = None,
            source: str = "agent",
            notes: list[str] | None = None,
        ) -> dict[str, Any]:
            return _remember_workspace_context(
                manifest_hash=manifest_hash,
                snapshot_hash=snapshot_hash,
                plan_hash=plan_hash,
                source=source,
                notes=notes,
            )

        @register_tool(server,
            name="clear_workspace_memory",
            description="Clear the current workspace memory cache.",
        )
        def clear_workspace_memory() -> dict[str, Any]:
            store = memory_store()
            if store.path.exists():
                store.path.unlink()
            return {"workspace_root": str(store.workspace_root), "cleared": True}

        @register_tool(server,
            name="start_model_session",
            description="Start a budget-aware model session.",
        )
        def start_model_session(
            objective: str,
            routing_mode: RoutingMode | None = None,
            preferred_provider_id: str | None = None,
            local_first: bool | None = None,
            allow_remote: bool | None = None,
            token_budget: int | None = None,
            remote_call_budget: int | None = None,
            notes: list[str] | None = None,
        ) -> dict[str, Any]:
            base_policy = _default_session_policy(settings)
            if local_first is not None:
                base_policy.local_first = local_first
            if allow_remote is not None:
                base_policy.allow_remote = allow_remote
            if token_budget is not None:
                base_policy.token_budget = token_budget
            if remote_call_budget is not None:
                base_policy.remote_call_budget = remote_call_budget

            session = _store_model_session(
                objective=objective,
                settings=settings,
                routing_mode=routing_mode,
                policy=base_policy,
                preferred_provider_id=preferred_provider_id,
                notes=notes,
            )
            return _session_summary(session)

        @register_tool(server,
            name="update_model_session",
            description="Update a model session with new usage or notes.",
        )
        def update_model_session(
            session_id: str,
            status: ModelSessionState | None = None,
            note: str | None = None,
            preferred_provider_id: str | None = None,
            estimated_input_tokens: int | None = None,
            estimated_output_tokens: int | None = None,
            remote_call: bool = False,
            local_call: bool = False,
        ) -> dict[str, Any]:
            session = _update_model_session(
                session_id,
                status=status,
                note=note,
                preferred_provider_id=preferred_provider_id,
                estimated_input_tokens=estimated_input_tokens,
                estimated_output_tokens=estimated_output_tokens,
                remote_call=remote_call,
                local_call=local_call,
            )
            return _session_summary(session)

        @register_tool(server,
            name="get_model_session",
            description="Read a model session by session identifier.",
        )
        def get_model_session(session_id: str) -> dict[str, Any]:
            return _session_summary(_get_model_session(session_id))

        @register_tool(server,
            name="list_model_sessions",
            description="List active model sessions.",
        )
        def list_model_sessions(
            status: ModelSessionState | None = None,
            limit: int = 50,
        ) -> list[dict[str, Any]]:
            sessions = sorted(
                _MODEL_SESSIONS.values(), key=lambda item: item.updated_at, reverse=True
            )
            if status is not None:
                sessions = [session for session in sessions if session.status == status]
            return [_session_summary(session) for session in sessions[:limit]]

        @register_tool(server,
            name="recommend_model_route",
            description="Recommend the cheapest viable route for a model task.",
        )
        def recommend_model_route(
            task_kind: ModelTaskKind,
            complexity: ModelComplexity = "medium",
            context_window: int | None = None,
            needs_tools: bool = True,
        ) -> dict[str, Any]:
            recommendation = _select_route(
                settings,
                task_kind=task_kind,
                complexity=complexity,
                context_window=context_window,
                needs_tools=needs_tools,
            )
            return recommendation.model_dump(mode="json")

        @register_tool(server,
            name="invoke_model",
            description="Invoke a real provider through the Industrial model runtime.",
        )
        def invoke_model(
            task_kind: ModelTaskKind,
            prompt: str,
            session_id: str | None = None,
            system_prompt: str | None = None,
            complexity: ModelComplexity = "low",
            max_output_tokens: int = 1024,
            preferred_provider_id: str | None = None,
            needs_tools: bool = False,
            workspace_root: str | None = None,
            manifest_hash: str | None = None,
            snapshot_hash: str | None = None,
            plan_hash: str | None = None,
            use_cache: bool = True,
        ) -> dict[str, Any]:
            session = _MODEL_SESSIONS.get(session_id) if session_id else None
            route, policy_notes = _route_with_policy(
                settings,
                session=session,
                task_kind=task_kind,
                complexity=complexity,
                prompt=prompt,
                max_output_tokens=max_output_tokens,
                needs_tools=needs_tools,
            )
            memory = memory_store(workspace_root)
            remembered = memory.context()
            providers = _build_model_providers(settings)
            if preferred_provider_id is not None:
                preferred = next(
                    (provider for provider in providers if provider.provider_id == preferred_provider_id),
                    None,
                )
                if preferred is not None and preferred.available:
                    route.selected_provider_id = preferred.provider_id
                    route.selected_provider_kind = preferred.provider_kind
                    route.selected_model = preferred.model
                    route.fallback_provider_ids = [
                        provider.provider_id
                        for provider in providers
                        if provider.provider_id != preferred.provider_id
                    ]

            selected_provider = next(
                (provider for provider in providers if provider.provider_id == route.selected_provider_id),
                None,
            )
            if selected_provider is None:
                raise RuntimeError(f"Selected provider is unavailable: {route.selected_provider_id}")

            result: ModelInvocationResult = invoke_model_runtime(
                settings=settings,
                provider=selected_provider,
                task_kind=task_kind,
                complexity=complexity,
                prompt=prompt,
                system_prompt=system_prompt,
                max_output_tokens=max_output_tokens,
                session=session,
                route=route,
                policy=session.policy if session else _default_session_policy(settings),
                workspace_root=workspace_root,
                manifest_hash=manifest_hash or (remembered.manifest_hash if remembered else None),
                snapshot_hash=snapshot_hash or (remembered.snapshot_hash if remembered else None),
                plan_hash=plan_hash or (remembered.plan_hash if remembered else None),
                use_cache=use_cache,
            )

            if session is not None:
                updated = _update_model_session(
                    session.session_id,
                    note=f"Invoked {result.selected_provider_id} for {task_kind}",
                    preferred_provider_id=result.selected_provider_id,
                    estimated_input_tokens=result.estimated_input_tokens,
                    estimated_output_tokens=result.estimated_output_tokens,
                    remote_call=result.selected_provider_kind != "local",
                    local_call=result.selected_provider_kind == "local",
                )
                if updated.policy.token_budget is not None:
                    remaining = updated.policy.token_budget - (
                        updated.estimated_input_tokens + updated.estimated_output_tokens + updated.policy.reserved_tokens
                    )
                    if remaining <= 0:
                        _update_model_session(session.session_id, status=ModelSessionStatus.EXHAUSTED)

            return result.model_dump(mode="json") | {"policy_notes": policy_notes or result.policy_notes}

        @register_tool(server,
            name="get_model_strategy",
            description="Return the active model routing strategy for MES MCP.",
        )
        def get_model_strategy() -> dict[str, Any]:
            return _model_strategy(settings).model_dump(mode="json")

    return ToolBundle(
        name="models",
        description="Model provider registry and routing tools.",
        tools=tools,
        register=register,
    )
