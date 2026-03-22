"""LLM service for text generation.

This service provides a unified interface for LLM operations,
using the modular provider system underneath.
"""

from typing import AsyncIterator

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.llm import (
    LLMConfig,
    LLMResponse,
    ToolDefinition,
    get_provider,
    BaseLLMProvider,
)

logger = get_logger(__name__)


class LLMService:
    """Service for LLM text generation.

    This service wraps the modular LLM provider system and provides
    a simple interface for text generation with optional tool calling.
    """

    def __init__(self, provider_override: str | None = None):
        """Initialize LLM service from application settings.

        Args:
            provider_override: Optional provider type to override settings
        """
        settings = get_settings()

        # Build config from settings
        self.config = LLMConfig(
            model=settings.llm_model,
            api_url=settings.llm_api_url,
            api_key=settings.llm_api_key,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            timeout=settings.llm_timeout,
        )

        # Get the provider
        provider_type = provider_override or settings.llm_provider
        self._provider = get_provider(self.config, provider_type)

        logger.info(f"LLM Service initialized with {self._provider.name} provider, model={self.config.model}")

    @property
    def provider(self) -> BaseLLMProvider:
        """Get the underlying provider instance."""
        return self._provider

    @property
    def model(self) -> str:
        """Get the model name."""
        return self.config.model

    async def generate(
        self,
        prompt: str | None = None,
        system_message: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        messages: list[dict] | None = None,
        tools: list[ToolDefinition] | None = None,
    ) -> str:
        """Generate text using LLM.

        Args:
            prompt: User prompt (used if messages not provided).
            system_message: Optional system message.
            temperature: Sampling temperature.
            max_tokens: Maximum tokens to generate.
            messages: Full conversation history (takes precedence over prompt).
            tools: Optional tools for function calling.

        Returns:
            Generated text.
        """
        api_messages = self._build_messages(prompt, system_message, messages)

        response = await self._provider.generate(
            messages=api_messages,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=tools,
        )

        return response.content

    async def generate_with_tools(
        self,
        messages: list[dict],
        system_prompt: str,
        tools: list[ToolDefinition],
        temperature: float | None = None,
    ) -> LLMResponse:
        """Generate response with tool calling support.

        Args:
            messages: Conversation messages
            system_prompt: System prompt
            tools: List of tools for function calling
            temperature: Sampling temperature

        Returns:
            LLMResponse with content and tool_calls
        """
        full_messages = [{"role": "system", "content": system_prompt}] + messages

        return await self._provider.generate(
            messages=full_messages,
            temperature=temperature,
            tools=tools,
        )

    async def generate_stream(
        self,
        prompt: str | None = None,
        system_message: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        messages: list[dict] | None = None,
    ) -> AsyncIterator[str]:
        """Generate text using LLM with streaming.

        Args:
            prompt: User prompt (used if messages not provided).
            system_message: Optional system message.
            temperature: Sampling temperature.
            max_tokens: Maximum tokens to generate.
            messages: Full conversation history (takes precedence over prompt).

        Yields:
            Generated text chunks.
        """
        api_messages = self._build_messages(prompt, system_message, messages)

        async for chunk in self._provider.generate_stream(
            messages=api_messages,
            temperature=temperature,
            max_tokens=max_tokens,
        ):
            yield chunk

    def _build_messages(
        self,
        prompt: str | None,
        system_message: str | None,
        messages: list[dict] | None,
    ) -> list[dict[str, str]]:
        """Build the messages list for the API.

        Args:
            prompt: User prompt
            system_message: System message
            messages: Full conversation history

        Returns:
            List of message dicts
        """
        api_messages = []

        if system_message:
            api_messages.append({"role": "system", "content": system_message})

        if messages:
            api_messages.extend(messages)
        elif prompt:
            api_messages.append({"role": "user", "content": prompt})
        else:
            raise ValueError("Either prompt or messages must be provided")

        return api_messages

    async def close(self):
        """Close the underlying provider connection."""
        await self._provider.close()


# Singleton instance
_llm_service: LLMService | None = None


def get_llm_service(provider_override: str | None = None) -> LLMService:
    """Get or create LLM service singleton.

    Args:
        provider_override: Optional provider type to override settings

    Returns:
        LLMService instance
    """
    global _llm_service

    if _llm_service is None:
        _llm_service = LLMService(provider_override=provider_override)

    return _llm_service


def reset_llm_service():
    """Reset the LLM service singleton.

    Call this when you need to reinitialize with different settings.
    """
    global _llm_service
    _llm_service = None
