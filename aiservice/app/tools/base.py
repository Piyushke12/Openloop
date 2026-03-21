"""Base tool interface for agentic tools."""

from abc import ABC, abstractmethod
from typing import Any


class BaseTool(ABC):
    """Abstract base class for agentic tools."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Tool name used by LLM."""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Detailed description for LLM to understand when to use this tool."""
        pass

    @property
    def parameters(self) -> dict:
        """JSON schema for tool inputs (OpenAI format)."""
        return {
            "type": "object",
            "properties": {},
            "required": [],
        }

    def to_openai_format(self) -> dict:
        """Convert tool to OpenAI function calling format."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    @abstractmethod
    async def execute(
        self,
        repository_id: str,
        **kwargs,
    ) -> str:
        """Execute the tool and return result as string.

        Args:
            repository_id: Repository to operate on
            **kwargs: Tool-specific parameters

        Returns:
            Result string for LLM to consume
        """
        pass
