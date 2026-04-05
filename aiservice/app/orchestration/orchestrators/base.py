"""Base orchestrator abstraction.

An orchestrator coordinates multiple agents:
- Controls the flow of execution
- Manages state across agent interactions
- Handles handoffs between agents
- Integrates with persistence layer
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from app.orchestration.agent import AgentInput, AgentOutput, BaseAgent
from app.orchestration.context import OrchestrationContext
from app.orchestration.events import OrchestrationEvent


@dataclass
class OrchestrationInput:
    """Input for orchestration execution.

    Attributes:
        query: User query/task
        messages: Conversation history
        repository_id: Optional repository context
        metadata: Additional metadata
    """

    query: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    repository_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class OrchestrationOutput:
    """Output from orchestration execution.

    Attributes:
        content: Final response content
        session_id: Session identifier
        total_turns: Total turns taken
        agent_outputs: Outputs from each agent
        metadata: Additional metadata
    """

    content: str
    session_id: str = ""
    total_turns: int = 0
    agent_outputs: list[AgentOutput] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseOrchestrator(ABC):
    """Abstract base class for orchestrators.

    An orchestrator coordinates multiple agents and handles:
    - Agent selection and invocation
    - State management across turns
    - Persistence integration
    - Event emission for streaming
    """

    def __init__(
        self,
        name: str = "orchestrator",
        max_turns: int = 15,
    ) -> None:
        """Initialize the orchestrator.

        Args:
            name: Orchestrator name
            max_turns: Maximum turns before forcing completion
        """
        self.name = name
        self.max_turns = max_turns

    @abstractmethod
    async def run(
        self,
        input: OrchestrationInput,
        context: OrchestrationContext,
    ) -> OrchestrationOutput:
        """Run the orchestration.

        Args:
            input: Orchestration input
            context: Orchestration context with state

        Returns:
            Orchestration output
        """
        pass

    async def run_stream(
        self,
        input: OrchestrationInput,
        context: OrchestrationContext,
    ) -> AsyncIterator[OrchestrationEvent]:
        """Run the orchestration with streaming events.

        Args:
            input: Orchestration input
            context: Orchestration context with state

        Yields:
            Orchestration events for SSE streaming
        """
        # Default implementation wraps run() - subclasses can override for true streaming
        # Set up event collection
        events: list[OrchestrationEvent] = []

        def collect_event(event: OrchestrationEvent) -> None:
            events.append(event)

        original_callback = context.event_callback
        context.event_callback = collect_event

        try:
            # Run orchestration
            output = await self.run(input, context)

            # Yield collected events
            for event in events:
                yield event

            # Yield final output as event (handled by caller)

        finally:
            context.event_callback = original_callback

    async def _run_agent(
        self,
        agent: BaseAgent,
        context: OrchestrationContext,
        task: str | None = None,
    ) -> AgentOutput:
        """Run a single agent with context and lifecycle management.

        Args:
            agent: Agent to run
            context: Orchestration context
            task: Optional task description

        Returns:
            Agent output
        """
        # Set current agent
        await context.set_current_agent(agent.name)

        try:
            # Build agent input from context
            agent_input = AgentInput(
                messages=context.get_messages(),
                task=task,
                context=context.state,
            )

            # Execute agent
            output = await agent.execute(agent_input, context)

            return output
        finally:
            # ALWAYS cleanup agent resources and increment turn
            try:
                await agent.cleanup()
            except Exception as e:
                # Log but don't raise - cleanup should be best-effort
                import logging
                logging.getLogger(__name__).warning(f"Agent cleanup error (non-critical): {e}")

            await context.increment_turn()

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name!r}, max_turns={self.max_turns})"
