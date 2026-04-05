"""Pydantic models for session persistence."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID, uuid4


class SessionStatus(str, Enum):
    """Status of an orchestration session."""

    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class EventType(str, Enum):
    """Types of events in a session."""

    SESSION_START = "session_start"
    SESSION_END = "session_end"
    AGENT_START = "agent_start"
    AGENT_END = "agent_end"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    HANDOFF = "handoff"
    CHECKPOINT = "checkpoint"
    ERROR = "error"
    MESSAGE = "message"


@dataclass
class SessionState:
    """State of an orchestration session.

    This is the core state object that gets persisted and passed around.
    """

    session_id: str
    status: SessionStatus = SessionStatus.PENDING
    current_agent: str | None = None
    orchestrator_type: str | None = None  # supervisor, parallel, sequential, router
    repository_id: str | None = None
    user_id: str | None = None
    turn_count: int = 0
    messages: list[dict[str, Any]] = field(default_factory=list)
    state: dict[str, Any] = field(default_factory=dict)  # Workflow-specific state
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None
    checkpoint_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "session_id": self.session_id,
            "status": self.status.value,
            "current_agent": self.current_agent,
            "orchestrator_type": self.orchestrator_type,
            "repository_id": self.repository_id,
            "user_id": self.user_id,
            "turn_count": self.turn_count,
            "messages": self.messages,
            "state": self.state,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "error_message": self.error_message,
            "checkpoint_id": self.checkpoint_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SessionState":
        """Create from dictionary."""
        return cls(
            session_id=data["session_id"],
            status=SessionStatus(data.get("status", "pending")),
            current_agent=data.get("current_agent"),
            orchestrator_type=data.get("orchestrator_type"),
            repository_id=data.get("repository_id"),
            user_id=data.get("user_id"),
            turn_count=data.get("turn_count", 0),
            messages=data.get("messages", []),
            state=data.get("state", {}),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.utcnow(),
            updated_at=datetime.fromisoformat(data["updated_at"]) if data.get("updated_at") else datetime.utcnow(),
            started_at=datetime.fromisoformat(data["started_at"]) if data.get("started_at") else None,
            completed_at=datetime.fromisoformat(data["completed_at"]) if data.get("completed_at") else None,
            error_message=data.get("error_message"),
            checkpoint_id=data.get("checkpoint_id"),
        )


@dataclass
class SessionEvent:
    """An event in a session (for event sourcing)."""

    event_id: str = field(default_factory=lambda: str(uuid4()))
    session_id: str = ""
    event_type: EventType = EventType.MESSAGE
    event_num: int = 0  # Sequence number within session
    agent_name: str | None = None
    tool_name: str | None = None
    tool_call_id: str | None = None
    input_data: dict[str, Any] | None = None
    output_data: dict[str, Any] | None = None
    duration_ms: int | None = None
    tokens_used: int | None = None
    created_at: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "event_id": self.event_id,
            "session_id": self.session_id,
            "event_type": self.event_type.value,
            "event_num": self.event_num,
            "agent_name": self.agent_name,
            "tool_name": self.tool_name,
            "tool_call_id": self.tool_call_id,
            "input_data": self.input_data,
            "output_data": self.output_data,
            "duration_ms": self.duration_ms,
            "tokens_used": self.tokens_used,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SessionEvent":
        """Create from dictionary."""
        return cls(
            event_id=data.get("event_id", str(uuid4())),
            session_id=data.get("session_id", ""),
            event_type=EventType(data.get("event_type", "message")),
            event_num=data.get("event_num", 0),
            agent_name=data.get("agent_name"),
            tool_name=data.get("tool_name"),
            tool_call_id=data.get("tool_call_id"),
            input_data=data.get("input_data"),
            output_data=data.get("output_data"),
            duration_ms=data.get("duration_ms"),
            tokens_used=data.get("tokens_used"),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.utcnow(),
        )


@dataclass
class Checkpoint:
    """A checkpoint for session recovery."""

    checkpoint_id: str = field(default_factory=lambda: str(uuid4()))
    session_id: str = ""
    checkpoint_num: int = 0
    state_snapshot: dict[str, Any] = field(default_factory=dict)
    agent_name: str | None = None
    trigger_reason: str = "manual"  # handoff, tool_complete, time_interval, manual
    created_at: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "checkpoint_id": self.checkpoint_id,
            "session_id": self.session_id,
            "checkpoint_num": self.checkpoint_num,
            "state_snapshot": self.state_snapshot,
            "agent_name": self.agent_name,
            "trigger_reason": self.trigger_reason,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Checkpoint":
        """Create from dictionary."""
        return cls(
            checkpoint_id=data.get("checkpoint_id", str(uuid4())),
            session_id=data.get("session_id", ""),
            checkpoint_num=data.get("checkpoint_num", 0),
            state_snapshot=data.get("state_snapshot", {}),
            agent_name=data.get("agent_name"),
            trigger_reason=data.get("trigger_reason", "manual"),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.utcnow(),
        )
