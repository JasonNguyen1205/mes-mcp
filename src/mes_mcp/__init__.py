"""Industrial MES MCP MCP tool library package."""

import warnings

from authlib.deprecate import AuthlibDeprecationWarning

warnings.filterwarnings(
    "ignore",
    message="authlib.jose module is deprecated, please use joserfc instead.",
    category=AuthlibDeprecationWarning,
)

from .app import create_server
from .bundles import ToolBundle
from .config import AppSettings, load_settings
from .library import ToolLibrary, build_default_library
from .runtime import ModelRuntimeAdapter, invoke_model
from .models import (
    AgentBootstrap,
    LibraryManifest,
    ModelProviderProfile,
    ModelInvocationResult,
    ModelRouteRecommendation,
    ModelSession,
    ModelSessionPolicy,
    ModelSessionStatus,
    ModelStrategy,
    WorkspaceMemorySummary,
    ToolBundleDescriptor,
    ToolDescriptor,
)
from .models import ThinkingSession, WorkspaceWritePolicy

__all__ = [
    "AppSettings",
    "AgentBootstrap",
    "LibraryManifest",
    "ModelProviderProfile",
    "ModelInvocationResult",
    "ModelRouteRecommendation",
    "ModelSession",
    "ModelSessionPolicy",
    "ModelSessionStatus",
    "ModelStrategy",
    "WorkspaceMemorySummary",
    "ModelRuntimeAdapter",
    "invoke_model",
    "ToolBundle",
    "ToolBundleDescriptor",
    "ToolLibrary",
    "ToolDescriptor",
    "ThinkingSession",
    "WorkspaceWritePolicy",
    "build_default_library",
    "create_server",
    "load_settings",
]
