"""Orchestration events for SSE streaming and persistence.

Events are emitted during orchestration execution for:
- Real-time SSE streaming to clients
- Persistence to Redis/PostgreSQL for recovery
- Debugging and audit trails
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class OrchestrationEvent:
    """Base event for orchestration streaming.

    All events have a type and timestamp for serialization.
    """

    type: str = "event"
    timestamp: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "type": self.type,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class AgentStartEvent(OrchestrationEvent):
    """Agent begins execution."""

    type: str = "agent_start"
    agent_name: str = ""
    task: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data.update({
            "agent_name": self.agent_name,
            "task": self.task,
        })
        return data


@dataclass
class AgentEndEvent(OrchestrationEvent):
    """Agent completes execution."""

    type: str = "agent_end"
    agent_name: str = ""
    output: str = ""
    iterations: int = 0
    duration_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data.update({
            "agent_name": self.agent_name,
            "output": self.output[:500] if self.output else "",  # Truncate for events
            "iterations": self.iterations,
            "duration_ms": self.duration_ms,
        })
        return data


@dataclass
class ToolExecutionEvent(OrchestrationEvent):
    """Tool called with result."""

    type: str = "tool_execution"
    tool: str = ""
    tool_call_id: str = ""
    agent_name: str = ""  # Agent executing this tool
    input: dict[str, Any] = field(default_factory=dict)
    result: str = ""
    duration_ms: int | None = None
    status: str = "completed"  # pending, running, completed, failed

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data.update({
            "tool": self.tool,
            "tool_call_id": self.tool_call_id,
            "agent_name": self.agent_name,
            "input": self.input,
            "result": self.result[:500] if self.result else "",  # Truncate for events
            "duration_ms": self.duration_ms,
            "status": self.status,
        })
        return data


@dataclass
class HandoffEvent(OrchestrationEvent):
    """Transfer between agents."""

    type: str = "handoff"
    from_agent: str = ""
    to_agent: str = ""
    reason: str = ""
    context: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data.update({
            "from_agent": self.from_agent,
            "to_agent": self.to_agent,
            "reason": self.reason,
            "context": self.context,
        })
        return data


@dataclass
class CheckpointEvent(OrchestrationEvent):
    """Checkpoint created."""

    type: str = "checkpoint"
    checkpoint_id: str = ""
    checkpoint_num: int = 0
    trigger_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data.update({
            "checkpoint_id": self.checkpoint_id,
            "checkpoint_num": self.checkpoint_num,
            "trigger_reason": self.trigger_reason,
        })
        return data


@dataclass
class ErrorEvent(OrchestrationEvent):
    """Error occurred."""

    type: str = "error"
    agent: str = ""
    error: str = ""
    error_type: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data.update({
            "agent": self.agent,
            "error": self.error,
            "error_type": self.error_type,
        })
        return data


@dataclass
class SessionStartEvent(OrchestrationEvent):
    """Session started."""

    type: str = "session_start"
    session_id: str = ""
    orchestrator_type: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data.update({
            "session_id": self.session_id,
            "orchestrator_type": self.orchestrator_type,
        })
        return data


@dataclass
class SessionEndEvent(OrchestrationEvent):
    """Session ended."""

    type: str = "session_end"
    session_id: str = ""
    status: str = ""  # completed, failed, cancelled
    total_turns: int = 0
    total_duration_ms: int | None = None

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data.update({
            "session_id": self.session_id,
            "status": self.status,
            "total_turns": self.total_turns,
            "total_duration_ms": self.total_duration_ms,
        })
        return data
