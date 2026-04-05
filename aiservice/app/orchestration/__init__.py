"""Agent orchestration framework.

This module provides the core abstractions for building
multi-agent systems with persistence and recovery.

Key concepts:
- Agent: Autonomous unit with instructions + tools + optional handoffs
- Orchestrator: Coordinates multiple agents (supervisor, parallel, etc.)
- Session: A single execution run with persistence
"""

from app.orchestration.agent import (
    AgentConfig,
    AgentInput,
    AgentOutput,
    BaseAgent,
)
from app.orchestration.context import OrchestrationContext
from app.orchestration.events import (
    AgentEndEvent,
    AgentStartEvent,
    CheckpointEvent,
    ErrorEvent,
    HandoffEvent,
    OrchestrationEvent,
    SessionEndEvent,
    SessionStartEvent,
    ToolExecutionEvent,
)
from app.orchestration.handoff import (
    create_handoff_tool_call,
    detect_handoff,
    execute_handoff,
    extract_handoff_context,
    extract_handoff_reason,
)
from app.orchestration.mailbox import (
    AgentMailbox,
    AgentMessage,
    MailboxManager,
)
from app.orchestration.orchestrators import (
    BaseOrchestrator,
    OrchestrationInput,
    OrchestrationOutput,
    SupervisorOrchestrator,
)
from app.orchestration.orchestrators.coordinator import (
    CoordinatorOrchestrator,
    ParallelResult,
    Subtask,
)
from app.orchestration.registry import get_agent, list_agents, register_agent, register_agent_class

__all__ = [
    # Agent
    "BaseAgent",
    "AgentConfig",
    "AgentInput",
    "AgentOutput",
    # Context
    "OrchestrationContext",
    # Events
    "OrchestrationEvent",
    "AgentStartEvent",
    "AgentEndEvent",
    "ToolExecutionEvent",
    "HandoffEvent",
    "CheckpointEvent",
    "ErrorEvent",
    "SessionStartEvent",
    "SessionEndEvent",
    # Handoff
    "detect_handoff",
    "execute_handoff",
    "extract_handoff_reason",
    "extract_handoff_context",
    "create_handoff_tool_call",
    # Mailbox
    "AgentMailbox",
    "AgentMessage",
    "MailboxManager",
    # Orchestrators
    "BaseOrchestrator",
    "OrchestrationInput",
    "OrchestrationOutput",
    "SupervisorOrchestrator",
    "CoordinatorOrchestrator",
    "ParallelResult",
    "Subtask",
    # Registry
    "register_agent",
    "register_agent_class",
    "get_agent",
    "list_agents",
]