"""LLM service for text generation."""

import asyncio
import os
from typing import AsyncIterator

import httpx

from app.core.logging import get_logger

logger = get_logger(__name__)


class LLMService:
    """Service for LLM text generation."""

    def __init__(self):
        self.api_key = os.getenv("LLM_API_KEY", "sk-mU0z1ROycHdqLqt6nWQaMA")
        self.api_url = os.getenv("LLM_API_URL", "https://grid.ai.juspay.net/v1/chat/completions")
        self.model = os.getenv("LLM_MODEL", "glm-latest")
        self._client = httpx.AsyncClient(timeout=60.0)
        self.max_retries = 3
        self.base_delay = 1.0  # seconds

    async def generate(
        self,
        prompt: str | None = None,
        system_message: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        messages: list[dict] | None = None,
    ) -> str:
        """Generate text using LLM with retry logic.

        Args:
            prompt: User prompt (used if messages not provided).
            system_message: Optional system message.
            temperature: Sampling temperature.
            max_tokens: Maximum tokens to generate.
            messages: Full conversation history (takes precedence over prompt).

        Returns:
            Generated text.
        """
        api_messages = []

        # Add system message if provided
        if system_message:
            api_messages.append({"role": "system", "content": system_message})

        # Use full conversation history if provided, otherwise use single prompt
        if messages:
            api_messages.extend(messages)
        elif prompt:
            api_messages.append({"role": "user", "content": prompt})
        else:
            raise ValueError("Either prompt or messages must be provided")

        payload = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        last_error = None
        for attempt in range(self.max_retries):
            try:
                response = await self._client.post(
                    self.api_url,
                    json=payload,
                    headers=headers,
                )
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"]
            except Exception as e:
                last_error = e
                logger.error(f"LLM generation attempt {attempt + 1} failed: {e}")

                if attempt < self.max_retries - 1:
                    delay = self.base_delay * (2 ** attempt)  # Exponential backoff
                    logger.info(f"Retrying in {delay} seconds...")
                    await asyncio.sleep(delay)

        # All retries exhausted
        logger.error(f"All {self.max_retries} LLM attempts failed")
        raise last_error or Exception("LLM generation failed")

    async def generate_stream(
        self,
        prompt: str | None = None,
        system_message: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1000,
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
        api_messages = []

        # Add system message if provided
        if system_message:
            api_messages.append({"role": "system", "content": system_message})

        # Use full conversation history if provided, otherwise use single prompt
        if messages:
            api_messages.extend(messages)
        elif prompt:
            api_messages.append({"role": "user", "content": prompt})
        else:
            raise ValueError("Either prompt or messages must be provided")

        payload = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        async with self._client.stream("POST", self.api_url, json=payload, headers=headers) as response:
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        break
                    try:
                        import json
                        chunk = json.loads(data)
                        if "choices" in chunk and chunk["choices"]:
                            content = chunk["choices"][0].get("delta", {}).get("content", "")
                            if content:
                                yield content
                    except Exception:
                        pass

    async def close(self):
        await self._client.aclose()


_llm_service: LLMService | None = None


def get_llm_service() -> LLMService:
    """Get or create LLM service singleton."""
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService()
    return _llm_service