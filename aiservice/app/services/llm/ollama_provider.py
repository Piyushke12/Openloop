"""Ollama LLM provider for local models."""

import json
from typing import AsyncIterator, Any

import httpx

from app.core.logging import get_logger
from .base import BaseLLMProvider, LLMConfig, LLMResponse, ToolDefinition

logger = get_logger(__name__)


class OllamaProvider(BaseLLMProvider):
    """Provider for Ollama local LLM server."""

    def __init__(self, config: LLMConfig):
        super().__init__(config)
        self._client = httpx.AsyncClient(timeout=config.timeout)
        # Ollama typically runs on localhost:11434
        self.base_url = config.api_url or "http://localhost:11434"

    @property
    def name(self) -> str:
        return "ollama"

    def _get_chat_endpoint(self) -> str:
        """Get the Ollama chat endpoint."""
        base = self.base_url.rstrip("/")
        return f"{base}/api/chat"

    def _get_generate_endpoint(self) -> str:
        """Get the Ollama generate endpoint."""
        base = self.base_url.rstrip("/")
        return f"{base}/api/generate"

    def _build_payload(
        self,
        messages: list[dict[str, str]],
        temperature: float | None,
        max_tokens: int | None,
        tools: list[ToolDefinition] | None,
        stream: bool = False,
        **kwargs,
    ) -> dict[str, Any]:
        """Build the Ollama API request payload."""
        payload = {
            "model": self.config.model,
            "messages": messages,
            "stream": stream,
            "options": {
                "temperature": temperature if temperature is not None else self.config.temperature,
                "num_predict": max_tokens if max_tokens is not None else self.config.max_tokens,
            }
        }

        if tools and self.supports_tools:
            # Ollama uses a different format for tools
            payload["tools"] = [self._convert_tool(t) for t in tools]

        payload.update(kwargs)
        return payload

    def _convert_tool(self, tool: ToolDefinition) -> dict[str, Any]:
        """Convert tool definition to Ollama format."""
        return {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            }
        }

    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: list[ToolDefinition] | None = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate a response from Ollama."""
        payload = self._build_payload(messages, temperature, max_tokens, tools, stream=False, **kwargs)
        endpoint = self._get_chat_endpoint()

        try:
            response = await self._client.post(endpoint, json=payload)
            response.raise_for_status()
            data = response.json()

            message = data.get("message", {})
            content = message.get("content", "") or ""
            tool_calls = self._extract_tool_calls(message)

            return LLMResponse(
                content=content,
                tool_calls=tool_calls,
                raw={"message": message, "model": data.get("model")},
            )

        except Exception as e:
            logger.error(f"Ollama request failed: {e}")
            raise

    async def generate_stream(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
        **kwargs,
    ) -> AsyncIterator[str]:
        """Generate a streaming response from Ollama."""
        payload = self._build_payload(messages, temperature, max_tokens, None, stream=True, **kwargs)
        endpoint = self._get_chat_endpoint()

        async with self._client.stream("POST", endpoint, json=payload) as response:
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                try:
                    chunk = json.loads(line)
                    message = chunk.get("message", {})
                    content = message.get("content", "")
                    if content:
                        yield content
                    if chunk.get("done", False):
                        break
                except json.JSONDecodeError:
                    pass

    def _extract_tool_calls(self, message: dict) -> list[dict[str, Any]]:
        """Extract tool calls from an Ollama message."""
        tool_calls = []

        # Ollama format for tool calls
        if "tool_calls" in message and message["tool_calls"]:
            for tc in message["tool_calls"]:
                func = tc.get("function", {})
                tool_calls.append({
                    "id": tc.get("id", f"call_{len(tool_calls)}"),
                    "name": func.get("name"),
                    "arguments": func.get("arguments", {}),
                })

        return tool_calls

    async def close(self):
        """Close the HTTP client."""
        await self._client.aclose()

    @classmethod
    async def list_models(cls, base_url: str = "http://localhost:11434") -> list[str]:
        """List available models from Ollama.

        Args:
            base_url: Ollama server URL

        Returns:
            List of model names
        """
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(f"{base_url.rstrip('/')}/api/tags")
                response.raise_for_status()
                data = response.json()
                return [m.get("name", "") for m in data.get("models", [])]
            except Exception as e:
                logger.error(f"Failed to list Ollama models: {e}")
                return []
