"""Base classes for LLM providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import AsyncIterator, Any


@dataclass
class LLMConfig:
    """Configuration for an LLM provider.

    Attributes:
        model: Model name/identifier
        api_key: API key (if required)
        api_url: API base URL
        temperature: Default sampling temperature
        max_tokens: Default max tokens
        timeout: Request timeout in seconds
        supports_tools: Whether the model supports function calling
        supports_streaming: Whether the model supports streaming
    """
    model: str
    api_key: str | None = None
    api_url: str | None = None
    temperature: float = 0.7
    max_tokens: int = 2000
    timeout: float = 120.0
    supports_tools: bool = True
    supports_streaming: bool = True
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolDefinition:
    """Definition of a tool for function calling.

    Attributes:
        name: Tool name
        description: Tool description
        parameters: JSON schema for parameters
    """
    name: str
    description: str
    parameters: dict[str, Any]

    def to_openai_format(self) -> dict[str, Any]:
        """Convert to OpenAI tool format."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            }
        }


@dataclass
class LLMResponse:
    """Response from an LLM.

    Attributes:
        content: Text content of the response
        tool_calls: List of tool calls if any
        raw: Raw response data from the provider
    """
    content: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


class BaseLLMProvider(ABC):
    """Abstract base class for LLM providers."""

    def __init__(self, config: LLMConfig):
        """Initialize the provider with configuration.

        Args:
            config: LLM configuration
        """
        self.config = config

    @abstractmethod
    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: list[ToolDefinition] | None = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate a response from the LLM.

        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Override default temperature
            max_tokens: Override default max tokens
            tools: Optional list of tools for function calling
            **kwargs: Additional provider-specific arguments

        Returns:
            LLMResponse with content and optional tool calls
        """
        pass

    @abstractmethod
    async def generate_stream(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
        **kwargs,
    ) -> AsyncIterator[str]:
        """Generate a streaming response from the LLM.

        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Override default temperature
            max_tokens: Override default max tokens
            **kwargs: Additional provider-specific arguments

        Yields:
            Text chunks
        """
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the provider name."""
        pass

    @property
    def supports_tools(self) -> bool:
        """Whether this provider supports function calling."""
        return self.config.supports_tools

    @property
    def supports_streaming(self) -> bool:
        """Whether this provider supports streaming."""
        return self.config.supports_streaming
