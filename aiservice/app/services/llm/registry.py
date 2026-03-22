"""LLM Provider Registry.

Central registry for managing LLM providers and creating instances based on configuration.
"""

from typing import Type

from app.core.logging import get_logger
from .base import BaseLLMProvider, LLMConfig
from .provider import ChatCompletionsProvider
from .ollama_provider import OllamaProvider

logger = get_logger(__name__)


# Provider registry mapping
PROVIDERS: dict[str, Type[BaseLLMProvider]] = {
    "chat-completions": ChatCompletionsProvider,
    "ollama": OllamaProvider,
    # Aliases
    "openai": ChatCompletionsProvider,  # For backward compatibility
    "http": ChatCompletionsProvider,
    "local": OllamaProvider,
}


def get_provider(config: LLMConfig, provider_type: str | None = None) -> BaseLLMProvider:
    """Get an LLM provider instance based on configuration.

    Args:
        config: LLM configuration
        provider_type: Optional explicit provider type. If not provided,
                      it will be inferred from the config.

    Returns:
        BaseLLMProvider instance

    Raises:
        ValueError: If provider type is not recognized
    """
    # If provider type is explicit, use it
    if provider_type:
        provider_class = PROVIDERS.get(provider_type)
        if not provider_class:
            raise ValueError(
                f"Unknown provider type: {provider_type}. "
                f"Available: {list(PROVIDERS.keys())}"
            )
        logger.info(f"Creating {provider_type} provider for model {config.model}")
        return provider_class(config)

    # Auto-detect provider from config
    detected_type = detect_provider_type(config)
    provider_class = PROVIDERS.get(detected_type)

    if not provider_class:
        # Default to chat-completions
        logger.warning(f"Could not detect provider type, defaulting to chat-completions")
        provider_class = ChatCompletionsProvider

    logger.info(f"Auto-detected {detected_type} provider for model {config.model}")
    return provider_class(config)


def detect_provider_type(config: LLMConfig) -> str:
    """Detect the provider type from configuration.

    Detection logic:
    1. Check if api_url contains 'ollama' or localhost:11434
    2. Check if model name starts with known local model prefixes
    3. Check extra.provider if set
    4. Default to chat-completions

    Args:
        config: LLM configuration

    Returns:
        Detected provider type string
    """
    # Check explicit provider in extra config
    if config.extra.get("provider"):
        return config.extra["provider"]

    # Check URL for Ollama patterns
    if config.api_url:
        url_lower = config.api_url.lower()
        if "ollama" in url_lower or ":11434" in url_lower:
            return "ollama"

    # Check model name for local model patterns
    local_model_prefixes = [
        "llama",
        "mistral",
        "codellama",
        "deepseek",
        "phi",
        "gemma",
        "qwen",
        "mixtral",
        "dolphin",
        "neural-chat",
    ]

    model_lower = config.model.lower()
    for prefix in local_model_prefixes:
        if model_lower.startswith(prefix):
            # Still default to chat-completions as Ollama can expose OpenAI-compatible API
            # User should explicitly set provider=ollama for native Ollama API
            break

    # Default to chat-completions (works with most APIs)
    return "chat-completions"


def register_provider(name: str, provider_class: Type[BaseLLMProvider]) -> None:
    """Register a new provider type.

    Args:
        name: Provider name/alias
        provider_class: Provider class
    """
    PROVIDERS[name] = provider_class
    logger.info(f"Registered LLM provider: {name}")


def list_providers() -> list[str]:
    """List all registered provider names.

    Returns:
        List of provider names
    """
    return list(PROVIDERS.keys())
