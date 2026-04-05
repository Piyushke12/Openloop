"""Base agent abstraction for orchestration.

An agent is an autonomous unit that:
- Has its own instructions (system prompt)
- Has access to specific tools
- Can reason and take actions
- Can optionally delegate to other agents via handoffs
"""

import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from app.services.llm.base import LLMConfig


@dataclass
class AgentConfig:
    """Configuration for an agent.

    Attributes:
        name: Unique agent identifier
        description: Human-readable description
        instructions: System prompt template
        tools: List of tool names this agent can use (allowlist)
        disallowed_tools: List of tool names this agent CANNOT use (denylist)
        handoffs: List of agent names this agent can delegate to
        llm_config: Optional LLM config override
        max_iterations: Maximum iterations for agent loop
        temperature: LLM temperature
        model: Model override ('inherit' to use parent's model, 'haiku'/'sonnet'/'opus' for specific)
        omit_claude_md: Whether to skip CLAUDE.md context (saves tokens for read-only agents)
        background: Whether this agent always runs in background
        max_turns: Maximum turns before stopping this agent
    """

    name: str
    description: str
    instructions: str  # System prompt template
    tools: list[str] = field(default_factory=list)
    disallowed_tools: list[str] = field(default_factory=list)
    handoffs: list[str] | None = None
    llm_config: LLMConfig | None = None
    max_iterations: int = 10
    temperature: float = 0.7
    model: str = "inherit"  # 'inherit', 'haiku', 'sonnet', 'opus'
    omit_claude_md: bool = False
    background: bool = False
    max_turns: int | None = None


@dataclass
class AgentInput:
    """Input for agent execution.

    Attributes:
        messages: Conversation messages
        task: Specific task description (optional)
        context: Additional context data
    """

    messages: list[dict[str, Any]] = field(default_factory=list)
    task: str | None = None
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentOutput:
    """Output from agent execution.

    Attributes:
        content: Response content
        agent_name: Name of the agent that produced this output
        handoff_to: Agent name to hand off to (if any)
        tool_calls: Tool calls made during execution
        max_reached: Whether max iterations was reached
        complete: Whether the agent explicitly completed the task
        metadata: Additional metadata (iterations, tokens, etc.)
    """

    content: str
    agent_name: str = ""
    handoff_to: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    max_reached: bool = False
    complete: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseAgent(ABC):
    """Abstract base class for all agents.

    An agent encapsulates:
    - Identity (name, description)
    - Behavior (instructions, tools)
    - Delegation capability (handoffs)
    - Resource cleanup (via cleanup() and context manager)

    Follow the pattern from BaseLLMProvider for consistency.
    """

    def __init__(self, config: AgentConfig):
        """Initialize the agent with configuration.

        Args:
            config: Agent configuration
        """
        self.config = config
        self._resources: list[Any] = []
        self._tasks: list[asyncio.Task] = []

    async def __aenter__(self) -> "BaseAgent":
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit - ensures cleanup is called."""
        await self.cleanup()

    @abstractmethod
    async def cleanup(self) -> None:
        """Cleanup all resources held by this agent.

        This method MUST be called when the agent is done executing
        to ensure proper resource cleanup (browser instances, tasks, etc.)

        Implementations should:
        1. Cancel any running tasks
        2. Close any open resources
        3. Handle exceptions gracefully (don't raise)
        """
        pass

    @property
    def name(self) -> str:
        """Return the agent name."""
        return self.config.name

    @property
    def description(self) -> str:
        """Return the agent description."""
        return self.config.description

    @property
    def instructions(self) -> str:
        """Return the agent instructions."""
        return self.config.instructions

    @property
    def tools(self) -> list[str]:
        """Return the list of tool names this agent can use."""
        return self.config.tools

    @property
    def handoffs(self) -> list[str] | None:
        """Return the list of agent names this agent can hand off to."""
        return self.config.handoffs

    @abstractmethod
    async def execute(
        self,
        input: AgentInput,
        context: "OrchestrationContext",
    ) -> AgentOutput:
        """Execute the agent with the given input.

        Args:
            input: Agent input with messages and optional task
            context: Orchestration context with state and persistence

        Returns:
            AgentOutput with content and optional handoff
        """
        pass

    def get_handoff_tool_definitions(self) -> list[dict[str, Any]]:
        """Generate tool definitions for handoffs.

        Returns:
            List of tool definitions in OpenAI format for handoff tools.
        """
        if not self.handoffs:
            return []

        tools = []
        for agent_name in self.handoffs:
            tools.append({
                "type": "function",
                "function": {
                    "name": f"handoff_to_{agent_name}",
                    "description": f"Hand off the conversation to the {agent_name} agent. Use this when the user's request requires {agent_name}'s expertise.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "reason": {
                                "type": "string",
                                "description": f"Reason for handing off to {agent_name}",
                            },
                            "context": {
                                "type": "string",
                                "description": "Context to pass to the next agent",
                            },
                        },
                        "required": ["reason"],
                    },
                },
            })

        return tools

    def __repr__(self) -> str:
        return f"Agent(name={self.name!r}, tools={self.tools!r}, handoffs={self.handoffs!r})"
