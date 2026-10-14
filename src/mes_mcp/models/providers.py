from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


ProviderKind = Literal["local", "litellm", "openai", "anthropic", "gemini"]
RoutingMode = Literal["cost_optimized", "balanced", "local_first", "quality_first"]
ModelTaskKind = Literal[
    "planning",
    "coding",
    "review",
    "summarization",
    "chat",
    "tool_use",
    "embedding",
]
ModelComplexity = Literal["low", "medium", "high"]
CostTier = Literal["free", "low", "medium", "high"]
LatencyTier = Literal["low", "medium", "high"]


class ModelProviderProfile(BaseModel):
    provider_id: str = Field(description="Stable provider identifier.")
    provider_kind: ProviderKind = Field(description="Provider family.")
    model: str = Field(description="Default model or deployment name.")
    enabled: bool = Field(default=True, description="Whether the provider is enabled in config.")
    available: bool = Field(default=False, description="Whether the provider appears usable at runtime.")
    base_url: str | None = Field(default=None, description="Optional API base URL.")
    api_key_env: str | None = Field(default=None, description="Environment variable name for the API key.")
    api_key_available: bool = Field(default=False, description="Whether the API key env var is present.")
    cost_tier: CostTier = Field(default="medium", description="Relative operating cost.")
    latency_tier: LatencyTier = Field(default="medium", description="Relative response latency.")
    context_window: int | None = Field(default=None, description="Approximate context size in tokens.")
    supports_tools: bool = Field(default=True, description="Whether tool use is supported.")
    supports_streaming: bool = Field(default=True, description="Whether streaming is supported.")
    supports_json_mode: bool = Field(default=True, description="Whether structured JSON output is supported.")
    max_output_tokens: int | None = Field(default=None, description="Configured maximum output token budget.")
    temperature: float | None = Field(default=None, description="Configured sampling temperature.")
    top_p: float | None = Field(default=None, description="Configured nucleus sampling value.")
    request_timeout_seconds: int = Field(default=120, description="HTTP request timeout in seconds.")
    notes: list[str] = Field(default_factory=list, description="Human-readable provider notes.")


class ModelRouteRecommendation(BaseModel):
    task_kind: ModelTaskKind = Field(description="Task type being routed.")
    complexity: ModelComplexity = Field(description="Estimated task complexity.")
    routing_mode: RoutingMode = Field(description="Routing policy used to choose the provider.")
    selected_provider_id: str = Field(description="Chosen provider identifier.")
    selected_provider_kind: ProviderKind = Field(description="Chosen provider family.")
    selected_model: str = Field(description="Chosen model or deployment name.")
    fallback_provider_ids: list[str] = Field(default_factory=list, description="Fallback providers in preference order.")
    rationale: list[str] = Field(default_factory=list, description="Why the route was selected.")
    estimated_cost_tier: CostTier = Field(description="Expected cost tier.")
    estimated_latency_tier: LatencyTier = Field(description="Expected latency tier.")
    confidence: float = Field(default=0.5, description="Selection confidence from 0.0 to 1.0.")
    notes: list[str] = Field(default_factory=list, description="Operational notes.")


class ModelStrategy(BaseModel):
    routing_mode: RoutingMode = Field(description="Active routing mode.")
    providers: list[ModelProviderProfile] = Field(default_factory=list, description="Configured providers.")
    recommended_routes: list[ModelRouteRecommendation] = Field(
        default_factory=list,
        description="Suggested routes for common task kinds.",
    )
    policy_notes: list[str] = Field(default_factory=list, description="Strategy guidance for the agent runtime.")
    cost_saving_rules: list[str] = Field(default_factory=list, description="Rules that reduce token and API spend.")
    runtime_notes: dict[str, Any] = Field(default_factory=dict, description="Extra runtime metadata.")


class ModelSessionStatus:
    ACTIVE = "active"
    PAUSED = "paused"
    EXHAUSTED = "exhausted"
    COMPLETED = "completed"


ModelSessionState = Literal["active", "paused", "exhausted", "completed"]


class ModelSessionPolicy(BaseModel):
    local_first: bool = Field(default=True, description="Prefer local execution for low-risk tasks.")
    allow_remote: bool = Field(default=True, description="Allow escalation to hosted providers.")
    token_budget: int | None = Field(default=None, description="Maximum estimated token budget for the session.")
    remote_call_budget: int | None = Field(
        default=None,
        description="Maximum number of hosted provider calls allowed for the session.",
    )
    escalate_on_high_complexity: bool = Field(
        default=True,
        description="Allow remote escalation for high-complexity tasks.",
    )
    prefer_cheapest_remote: bool = Field(
        default=True,
        description="Prefer the lowest-cost remote provider when escalation is needed.",
    )
    local_only_tasks: list[ModelTaskKind] = Field(
        default_factory=lambda: ["planning", "summarization"],
        description="Task kinds that should stay local unless no local provider is available.",
    )
    reserved_tokens: int = Field(
        default=0,
        description="Estimated tokens reserved for future work in this session.",
    )


class ModelSession(BaseModel):
    session_id: str = Field(description="Stable session identifier.")
    objective: str = Field(description="Reason for the session.")
    status: ModelSessionState = Field(default="active", description="Current session status.")
    created_at: datetime = Field(description="UTC creation timestamp.")
    updated_at: datetime = Field(description="UTC update timestamp.")
    routing_mode: RoutingMode = Field(description="Routing mode associated with the session.")
    policy: ModelSessionPolicy = Field(default_factory=ModelSessionPolicy, description="Budget and routing policy.")
    preferred_provider_id: str | None = Field(default=None, description="Explicit provider preference.")
    call_count: int = Field(default=0, description="Total invocation count.")
    local_call_count: int = Field(default=0, description="Local invocation count.")
    remote_call_count: int = Field(default=0, description="Hosted invocation count.")
    estimated_input_tokens: int = Field(default=0, description="Estimated input tokens spent.")
    estimated_output_tokens: int = Field(default=0, description="Estimated output tokens spent.")
    notes: list[str] = Field(default_factory=list, description="Human-readable session notes.")


class ModelInvocationResult(BaseModel):
    invocation_id: str = Field(description="Stable invocation identifier.")
    session_id: str | None = Field(default=None, description="Related session identifier.")
    task_kind: ModelTaskKind = Field(description="Task kind used for routing.")
    complexity: ModelComplexity = Field(description="Estimated task complexity.")
    routing_mode: RoutingMode = Field(description="Routing mode used for selection.")
    selected_provider_id: str = Field(description="Chosen provider identifier.")
    selected_provider_kind: ProviderKind = Field(description="Chosen provider family.")
    selected_model: str = Field(description="Chosen model or deployment name.")
    fallback_provider_ids: list[str] = Field(default_factory=list, description="Fallback providers in preference order.")
    input_text: str = Field(description="Original user prompt.")
    system_prompt: str | None = Field(default=None, description="Optional system prompt.")
    response_text: str = Field(description="Model response text.")
    estimated_input_tokens: int = Field(description="Estimated input token usage.")
    estimated_output_tokens: int = Field(description="Estimated output token usage.")
    policy_notes: list[str] = Field(default_factory=list, description="Policy notes that affected routing.")
    provider_notes: list[str] = Field(default_factory=list, description="Provider execution notes.")
    raw_metadata: dict[str, Any] = Field(default_factory=dict, description="Backend specific metadata.")


class StreamingMode(str, Enum):
    """Describes how streaming was delivered for a chunk."""

    NATIVE = "native"
    BOUNDED_CHUNKED = "bounded_chunked"
    NONE = "none"


@dataclass(slots=True)
class ModelInvocationChunk:
    """A single chunk from a streamed model invocation."""

    invocation_id: str
    provider_kind: str
    streaming_mode: StreamingMode
    delta_text: str
    cumulative_response: str
    estimated_output_tokens: int = 0
    is_final: bool = False
    raw_metadata: dict[str, Any] = field(default_factory=dict)
