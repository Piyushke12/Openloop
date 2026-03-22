"""LLM Provider Module.

Provides a modular LLM abstraction with support for multiple providers.
"""

from .base import BaseLLMProvider, LLMConfig, LLMResponse, ToolDefinition
from .provider import ChatCompletionsProvider
from .ollama_provider import OllamaProvider
from .registry import (
    get_provider,
    detect_provider_type,
    register_provider,
    list_providers,
    PROVIDERS,
)

__all__ = [
    # Base classes
    "BaseLLMProvider",
    "LLMConfig",
    "LLMResponse",
    "ToolDefinition",
    # Providers
    "ChatCompletionsProvider",
    "OllamaProvider",
    # Registry functions
    "get_provider",
    "detect_provider_type",
    "register_provider",
    "list_providers",
    "PROVIDERS",
]
