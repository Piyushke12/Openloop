"""HTTP-based LLM provider for chat completions API.

Works with any chat completions-compatible API (glm, vLLM, etc.)
"""

import asyncio
import json
from typing import AsyncIterator, Any

import httpx

from app.core.logging import get_logger
from .base import BaseLLMProvider, LLMConfig, LLMResponse, ToolDefinition

logger = get_logger(__name__)


class ChatCompletionsProvider(BaseLLMProvider):
    """Provider for chat completions-compatible APIs."""

    def __init__(self, config: LLMConfig):
        super().__init__(config)
        self._client = httpx.AsyncClient(timeout=config.timeout)
        self.max_retries = 3
        self.base_delay = 1.0

    @property
    def name(self) -> str:
        return "chat-completions"

    def _get_endpoint(self) -> str:
        """Get the chat completions endpoint URL."""
        base_url = self.config.api_url.rstrip("/")
        if base_url.endswith("/chat/completions"):
            return base_url
        return f"{base_url}/chat/completions"

    def _build_payload(
        self,
        messages: list[dict[str, str]],
        temperature: float | None,
        max_tokens: int | None,
        tools: list[ToolDefinition] | None,
        stream: bool = False,
        **kwargs,
    ) -> dict[str, Any]:
        """Build the API request payload."""
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.config.temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.config.max_tokens,
        }

        if stream:
            payload["stream"] = True

        if tools and self.supports_tools:
            payload["tools"] = [t.to_openai_format() for t in tools]
            payload["tool_choice"] = "auto"

        payload.update(kwargs)
        return payload

    def _get_headers(self) -> dict[str, str]:
        """Get request headers."""
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: list[ToolDefinition] | None = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate a response from the API."""
        payload = self._build_payload(messages, temperature, max_tokens, tools, **kwargs)
        headers = self._get_headers()
        endpoint = self._get_endpoint()

        last_error = None
        for attempt in range(self.max_retries):
            try:
                response = await self._client.post(endpoint, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()

                message = data["choices"][0]["message"]
                content = message.get("content", "") or ""
                tool_calls = self._extract_tool_calls(message)

                return LLMResponse(
                    content=content,
                    tool_calls=tool_calls,
                    raw={"message": message, "usage": data.get("usage")},
                )

            except Exception as e:
                last_error = e
                logger.error(f"Request attempt {attempt + 1} failed: {e}")

                if attempt < self.max_retries - 1:
                    delay = self.base_delay * (2 ** attempt)
                    logger.info(f"Retrying in {delay} seconds...")
                    await asyncio.sleep(delay)

        logger.error(f"All {self.max_retries} attempts failed")
        raise last_error or Exception("Request failed")

    async def generate_stream(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
        **kwargs,
    ) -> AsyncIterator[str]:
        """Generate a streaming response."""
        payload = self._build_payload(messages, temperature, max_tokens, None, stream=True, **kwargs)
        headers = self._get_headers()
        endpoint = self._get_endpoint()

        async with self._client.stream("POST", endpoint, json=payload, headers=headers) as response:
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                        if "choices" in chunk and chunk["choices"]:
                            content = chunk["choices"][0].get("delta", {}).get("content", "")
                            if content:
                                yield content
                    except json.JSONDecodeError:
                        pass

    def _extract_tool_calls(self, message: dict) -> list[dict[str, Any]]:
        """Extract tool calls from a message."""
        tool_calls = []

        if "tool_calls" in message and message["tool_calls"]:
            for tc in message["tool_calls"]:
                tool_calls.append({
                    "id": tc.get("id"),
                    "name": tc.get("function", {}).get("name"),
                    "arguments": json.loads(tc.get("function", {}).get("arguments", "{}")),
                })

        return tool_calls

    async def close(self):
        """Close the HTTP client."""
        await self._client.aclose()
