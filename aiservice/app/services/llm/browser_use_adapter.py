"""Adapter to connect our LLM provider to BrowserUse.

BrowserUse expects a BaseChatModel protocol with an ainvoke method.
This adapter bridges our ChatCompletionsProvider to BrowserUse's interface.

Based on BrowserUse's interface:
- BaseChatModel requires: model, provider, name attributes
- ainvoke() returns ChatInvokeCompletion with: completion, usage
- When output_format is provided, completion should be that Pydantic model
- usage requires: prompt_tokens, completion_tokens, total_tokens, and more
"""

import json
import re
from typing import Any, TypeVar

from pydantic import BaseModel

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.llm import LLMConfig, get_provider

logger = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


class ChatInvokeCompletion(BaseModel):
    """Response object compatible with BrowserUse's ChatInvokeCompletion.

    BrowserUse expects:
    - completion: BaseModel | str - Structured output or text
    - usage: dict - Token usage info as a plain dict
    - thinking: Optional[str] - For thinking models
    - stop_reason: Optional[str] - Why generation stopped
    """

    completion: Any  # Can be BaseModel or str
    usage: dict[str, int] | None = None
    thinking: str | None = None
    stop_reason: str | None = None


class BrowserUseLLMAdapter:
    """Wraps our ChatCompletionsProvider for BrowserUse compatibility.

    BrowserUse uses a BaseChatModel protocol with an async ainvoke method.
    This adapter converts between our LLM service and BrowserUse's expected format.
    """

    _verified_api_keys: bool = True  # BrowserUse checks this

    def __init__(self, config: LLMConfig | None = None):
        """Initialize the adapter.

        Args:
            config: Optional LLM config, defaults to settings
        """
        self._config = config or self._create_default_config()
        self._provider = get_provider(self._config)  # auto-detect based on config

        # BrowserUse BaseChatModel required attributes
        self.model = self._config.model
        self.model_name = self._config.model  # Alias (BrowserUse checks this)

        logger.info(f"BrowserUseLLMAdapter initialized with model={self.model}")

    def _create_default_config(self) -> LLMConfig:
        """Create default config from application settings."""
        settings = get_settings()
        return LLMConfig(
            model=settings.llm_model,
            api_url=settings.llm_api_url,
            api_key=settings.llm_api_key,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            timeout=settings.llm_timeout,
        )

    @property
    def name(self) -> str:
        """Return model name (required by BaseChatModel)."""
        return self._config.model

    @property
    def provider(self) -> str:
        """Return provider name (required by BaseChatModel)."""
        return "juspay-grid"

    def _extract_json(self, text: str) -> str | None:
        """Extract JSON from text that may contain other content.

        Handles:
        - JSON in markdown code blocks
        - JSON mixed with other text
        - Multiple JSON objects (returns the first complete one)

        Args:
            text: Text that may contain JSON

        Returns:
            Extracted JSON string or None
        """
        text = text.strip()

        # First, try direct parse
        try:
            json.loads(text)
            return text
        except json.JSONDecodeError:
            pass

        # Try removing markdown code blocks
        for pattern in [r'```json\s*([\s\S]*?)\s*```', r'```\s*([\s\S]*?)\s*```']:
            match = re.search(pattern, text)
            if match:
                candidate = match.group(1).strip()
                try:
                    json.loads(candidate)
                    return candidate
                except json.JSONDecodeError:
                    pass

        # Find balanced braces for JSON object
        brace_count = 0
        json_start = None
        for i, char in enumerate(text):
            if char == '{':
                if json_start is None:
                    json_start = i
                brace_count += 1
            elif char == '}':
                brace_count -= 1
                if brace_count == 0 and json_start is not None:
                    candidate = text[json_start:i + 1]
                    try:
                        json.loads(candidate)
                        return candidate
                    except json.JSONDecodeError:
                        # Reset and keep looking
                        json_start = None

        return None

    def _get_json_prompt(self, schema: dict) -> str:
        """Build a strong prompt for JSON output.

        Args:
            schema: The JSON schema to follow

        Returns:
            System prompt string
        """
        return f"""You MUST respond with ONLY valid JSON. No other text. No explanations.

REQUIRED JSON SCHEMA:
{json.dumps(schema, indent=2)}

CRITICAL RULES:
1. Your entire response must be a single valid JSON object
2. Do NOT include any text before or after the JSON
3. Do NOT use markdown code blocks
4. Do NOT add explanations or comments
5. All required fields from the schema MUST be present

Start your response with {{ and end with }}"""

    async def ainvoke(
        self,
        messages: list[Any],
        output_format: type[BaseModel] | None = None,
        session_id: str | None = None,
        **kwargs: Any,
    ) -> ChatInvokeCompletion:
        """Invoke the LLM with messages.

        This is the main method BrowserUse calls to get LLM responses.

        Args:
            messages: List of messages (BaseMessage from browser_use.llm.messages)
            output_format: Optional Pydantic model class for structured output
            session_id: Optional session ID from BrowserUse
            **kwargs: Additional kwargs (ignored for compatibility)

        Returns:
            ChatInvokeCompletion with completion (BaseModel if output_format provided) and usage
        """
        # Convert messages to dict format with proper content serialization
        converted_messages = []
        for msg in messages:
            if isinstance(msg, dict):
                content = self._serialize_content(msg.get("content", ""))
                converted_messages.append({
                    "role": msg.get("role", "user"),
                    "content": content,
                })
            elif hasattr(msg, "role") and hasattr(msg, "content"):
                # BrowserUse BaseMessage object
                content = self._serialize_content(msg.content)
                converted_messages.append({
                    "role": msg.role,
                    "content": content,
                })
            else:
                converted_messages.append({
                    "role": "user",
                    "content": str(msg),
                })

        try:
            # Build usage dict for response
            usage_dict = {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "prompt_cached_tokens": 0,
                "prompt_cache_creation_tokens": 0,
                "prompt_image_tokens": 0,
            }

            # If output_format is provided, we need structured output
            if output_format is not None:
                schema = output_format.model_json_schema()
                system_prompt = self._get_json_prompt(schema)

                # Add system message
                messages_with_system = [{"role": "system", "content": system_prompt}] + converted_messages

                response = await self._provider.generate(messages=messages_with_system)
                completion_text = response.content or ""

                # Try to extract and parse JSON
                json_str = self._extract_json(completion_text)

                if json_str:
                    try:
                        parsed = json.loads(json_str)
                        validated_output = output_format.model_validate(parsed)
                        return ChatInvokeCompletion(
                            completion=validated_output,
                            usage=usage_dict,
                            stop_reason="stop",
                        )
                    except Exception as e:
                        logger.warning(f"JSON extracted but validation failed: {e}")

                # Retry with even stronger prompting
                retry_prompt = """Your previous response was NOT valid JSON. You MUST respond with ONLY a JSON object.

Look at the schema again and respond with ONLY the JSON object, nothing else:
""" + json.dumps(schema, indent=2) + """

REMEMBER: Your entire response must be the JSON object only. Start with { end with }"""

                retry_messages = messages_with_system + [
                    {"role": "assistant", "content": completion_text},
                    {"role": "user", "content": retry_prompt},
                ]

                retry_response = await self._provider.generate(messages=retry_messages)
                retry_text = retry_response.content or ""

                json_str = self._extract_json(retry_text)
                if json_str:
                    try:
                        parsed = json.loads(json_str)
                        validated_output = output_format.model_validate(parsed)
                        return ChatInvokeCompletion(
                            completion=validated_output,
                            usage=usage_dict,
                            stop_reason="stop",
                        )
                    except Exception as e:
                        logger.error(f"Retry also failed: {e}")

                # Final attempt: log what we got
                logger.error(f"Could not extract valid JSON. Response was: {completion_text[:500]}")
                raise ValueError(
                    f"LLM failed to return valid JSON after 2 attempts. "
                    f"Response preview: {completion_text[:200]}"
                )

            else:
                # No output format - return plain string
                response = await self._provider.generate(messages=converted_messages)
                completion_text = response.content or ""

                return ChatInvokeCompletion(
                    completion=completion_text,
                    usage=usage_dict,
                    stop_reason="stop" if completion_text else None,
                )

        except Exception as e:
            logger.error(f"BrowserUseLLMAdapter error: {e}")
            raise

    def _serialize_content(self, content: Any) -> str:
        """Convert content to a JSON-serializable string.

        BrowserUse sends content as various types including:
        - str
        - list of content parts (ContentPartTextParam, etc.)
        - dict with text fields

        Args:
            content: Content in any format

        Returns:
            String representation of content
        """
        if content is None:
            return ""
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for part in content:
                if isinstance(part, str):
                    parts.append(part)
                elif isinstance(part, dict):
                    if "text" in part:
                        parts.append(part["text"])
                    elif "content" in part:
                        parts.append(str(part["content"]))
                    else:
                        parts.append(str(part))
                elif hasattr(part, "text"):
                    parts.append(part.text)
                elif hasattr(part, "content"):
                    parts.append(str(part.content))
                else:
                    parts.append(str(part))
            return "\n".join(parts)
        if isinstance(content, dict):
            if "text" in content:
                return content["text"]
            if "content" in content:
                return str(content["content"])
            return str(content)
        return str(content)

    async def close(self):
        """Close the underlying provider connection."""
        await self._provider.close()


def get_browser_use_llm(config: LLMConfig | None = None) -> BrowserUseLLMAdapter:
    """Get a BrowserUse LLM adapter instance.

    Uses the existing glm-latest LLM configuration.

    Args:
        config: Optional LLM config override

    Returns:
        BrowserUseLLMAdapter instance
    """
    return BrowserUseLLMAdapter(config=config)
