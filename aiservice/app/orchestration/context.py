"""Orchestration context for session state and persistence.

The context is passed through the orchestration and provides:
- Session state management
- Event emission (for SSE and persistence)
- Checkpoint creation
- Message management
- Context forking for parallel execution
"""

import asyncio
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from app.core.logging import LoggerMixin, get_logger
from app.orchestration.events import (
    CheckpointEvent,
    HandoffEvent,
    OrchestrationEvent,
)
from app.persistence.models import Checkpoint, SessionEvent, SessionState, SessionStatus, EventType
from app.persistence.redis_store import RedisStateStore

logger = get_logger(__name__)


@dataclass
class OrchestrationContext(LoggerMixin):
    """Context for orchestration execution with fork/merge support.

    Holds session state and provides persistence hooks.
    Passed through all agent and orchestrator operations.
    Supports context forking for parallel agent execution.

    Attributes:
        session_id: Unique session identifier
        repository_id: Optional repository being worked on
        user_id: Optional user identifier
        orchestrator_type: Type of orchestrator (supervisor, parallel, etc.)
        state_store: Redis state store for persistence
        event_callback: Optional callback for SSE streaming
        parent_context: Parent context if this is a forked branch
        branch_id: Unique identifier for this branch
    """

    session_id: str
    repository_id: str | None = None
    user_id: str | None = None
    orchestrator_type: str | None = None
    state_store: RedisStateStore | None = None

    # Event callback for SSE streaming (can be sync or async)
    event_callback: Callable[[OrchestrationEvent], None] | Callable[[OrchestrationEvent], Any] | None = None

    # Fork/merge support for parallel execution
    parent_context: "OrchestrationContext | None" = None
    branch_id: str | None = None

    # Internal state
    _session_state: SessionState | None = field(default=None, repr=False)
    _event_num: int = field(default=0, repr=False)
    _checkpoint_num: int = field(default=0, repr=False)

    # Branch tracking for parallel execution
    _child_contexts: list["OrchestrationContext"] = field(default_factory=list, repr=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    @property
    def state(self) -> dict[str, Any]:
        """Get workflow-specific state."""
        if self._session_state:
            return self._session_state.state
        return {}

    @property
    def messages(self) -> list[dict[str, Any]]:
        """Get conversation messages."""
        if self._session_state:
            return self._session_state.messages
        return []

    @property
    def current_agent(self) -> str | None:
        """Get current agent name."""
        if self._session_state:
            return self._session_state.current_agent
        return None

    @property
    def turn_count(self) -> int:
        """Get current turn count."""
        if self._session_state:
            return self._session_state.turn_count
        return 0

    @property
    def is_forked(self) -> bool:
        """Check if this is a forked (branch) context."""
        return self.parent_context is not None

    @property
    def is_root(self) -> bool:
        """Check if this is the root context (not forked)."""
        return self.parent_context is None

    async def initialize(self) -> None:
        """Initialize or load session state."""
        if self.state_store is None:
            self.logger.warning("No state store configured, persistence disabled")
            self._session_state = SessionState(
                session_id=self.session_id,
                repository_id=self.repository_id,
                user_id=self.user_id,
                orchestrator_type=self.orchestrator_type,
                status=SessionStatus.RUNNING,
                started_at=datetime.utcnow(),
            )
            return

        # Try to load existing state
        existing_state = await self.state_store.load_state(self.session_id)
        if existing_state:
            self._session_state = existing_state
            self._event_num = await self.state_store.get_event_count(self.session_id)
            self.logger.info(f"Loaded existing session {self.session_id}")
        else:
            # Create new session
            self._session_state = SessionState(
                session_id=self.session_id,
                repository_id=self.repository_id,
                user_id=self.user_id,
                orchestrator_type=self.orchestrator_type,
                status=SessionStatus.RUNNING,
                started_at=datetime.utcnow(),
            )
            await self.state_store.save_state(self._session_state)
            self.logger.info(f"Created new session {self.session_id}")

    # ============ Context Forking for Parallel Execution ============

    def fork(self, branch_name: str | None = None) -> "OrchestrationContext":
        """Create a forked sub-context for parallel branch execution.

        The forked context:
        - Shares the same session_id (with branch suffix)
        - Gets a copy of current state (isolated from parent)
        - Can be merged back to parent after execution
        - Has its own event tracking

        Args:
            branch_name: Optional name for this branch

        Returns:
            New OrchestrationContext that is a child of this context
        """
        branch_id = branch_name or f"branch_{uuid.uuid4().hex[:8]}"

        # Create forked session state (shallow copy)
        forked_state = None
        if self._session_state:
            forked_state = SessionState(
                session_id=f"{self.session_id}/{branch_id}",
                repository_id=self._session_state.repository_id,
                user_id=self._session_state.user_id,
                orchestrator_type=self._session_state.orchestrator_type,
                status=SessionStatus.RUNNING,
                started_at=datetime.utcnow(),
                state=self._session_state.state.copy(),  # Isolated copy
                messages=self._session_state.messages.copy(),  # Copy message history
                turn_count=0,  # Reset for branch
                current_agent=None,
            )

        child = OrchestrationContext(
            session_id=f"{self.session_id}/{branch_id}",
            repository_id=self.repository_id,
            user_id=self.user_id,
            orchestrator_type=self.orchestrator_type,
            state_store=self.state_store,
            event_callback=self.event_callback,  # Share event callback
            parent_context=self,
            branch_id=branch_id,
            _session_state=forked_state,
            _event_num=0,
            _checkpoint_num=0,
        )

        self._child_contexts.append(child)
        self.logger.info(f"Forked context {self.session_id} -> {child.session_id}")
        return child

    async def merge_branch(
        self,
        child_context: "OrchestrationContext",
        include_messages: bool = True,
    ) -> dict[str, Any]:
        """Merge a child branch context back into this parent context.

        Args:
            child_context: The forked context to merge
            include_messages: Whether to include branch messages in parent

        Returns:
            Summary of merged results
        """
        if child_context.parent_context is not self:
            raise ValueError("Cannot merge: child context was not forked from this context")

        async with self._lock:
            summary = {
                "branch_id": child_context.branch_id,
                "agent": child_context.current_agent,
                "turns": child_context.turn_count,
                "messages_added": 0,
            }

            if self._session_state and child_context._session_state:
                # Merge state updates (child wins on conflicts)
                self._session_state.state.update(child_context._session_state.state)

                # Add branch completion message
                branch_result = self._format_branch_result(child_context)
                await self.add_message(
                    role="system",
                    content=branch_result,
                    metadata={
                        "type": "branch_result",
                        "branch_id": child_context.branch_id,
                    }
                )
                summary["messages_added"] = 1

                # Persist to Redis
                if self.state_store:
                    await self.state_store.save_state(self._session_state)

            self.logger.info(f"Merged branch {child_context.branch_id} into {self.session_id}")
            return summary

    def _format_branch_result(self, child: "OrchestrationContext") -> str:
        """Format branch execution result for parent context."""
        if not child._session_state:
            return f"[Branch {child.branch_id}]: No results"

        # Get last assistant message as result
        messages = child._session_state.messages
        assistant_msgs = [m for m in messages if m.get("role") == "assistant"]

        if assistant_msgs:
            last_result = assistant_msgs[-1].get("content", "")
            return f"""[Branch {child.branch_id} - {child.current_agent or 'unknown'}]:
{last_result[:2000]}{"..." if len(last_result) > 2000 else ""}"""

        return f"[Branch {child.branch_id}]: Completed with no output"

    async def merge_all_branches(self) -> list[dict[str, Any]]:
        """Merge all child branches back into this context."""
        summaries = []
        for child in self._child_contexts:
            summary = await self.merge_branch(child)
            summaries.append(summary)
        return summaries

    # ============ State Management ============

    def set_state(self, key: str, value: Any) -> None:
        """Set a value in workflow state.

        Args:
            key: State key
            value: State value
        """
        if self._session_state:
            self._session_state.state[key] = value

    def get_state(self, key: str, default: Any = None) -> Any:
        """Get a value from workflow state.

        Args:
            key: State key
            default: Default value if not found

        Returns:
            State value or default
        """
        if self._session_state:
            return self._session_state.state.get(key, default)
        return default

    async def set_current_agent(self, agent_name: str) -> None:
        """Set the current active agent.

        Args:
            agent_name: Name of the current agent
        """
        if self._session_state:
            self._session_state.current_agent = agent_name
            if self.state_store:
                await self.state_store.update_state(
                    self.session_id,
                    {"current_agent": agent_name},
                )

    async def increment_turn(self) -> int:
        """Increment turn count.

        Returns:
            New turn count
        """
        if self._session_state:
            self._session_state.turn_count += 1
            if self.state_store:
                await self.state_store.update_state(
                    self.session_id,
                    {"turn_count": self._session_state.turn_count},
                )
        return self.turn_count

    # ============ Message Management ============

    async def add_message(
        self,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any
    ) -> None:
        """Add a message to the conversation.

        Args:
            role: Message role (user, assistant, system, tool)
            content: Message content
            metadata: Optional metadata about the message
            **kwargs: Additional message fields (tool_calls, tool_call_id, etc.)
        """
        message = {"role": role, "content": content, "metadata": metadata, **kwargs}

        if self._session_state:
            self._session_state.messages.append(message)

            if self.state_store:
                await self.state_store.append_message(self.session_id, message)

    def get_messages(self, limit: int | None = None) -> list[dict[str, Any]]:
        """Get conversation messages.

        Args:
            limit: Maximum messages to return (most recent)

        Returns:
            List of messages
        """
        messages = self.messages
        if limit and len(messages) > limit:
            return messages[-limit:]
        return messages

    def get_messages_for_agent(self) -> list[dict[str, Any]]:
        """Get messages formatted for agent consumption.

        Filters out internal system messages and branch metadata.
        """
        filtered = []
        for msg in self.messages:
            # Skip internal branch result messages for non-coordinator agents
            if msg.get("metadata", {}).get("type") == "branch_result":
                continue
            filtered.append({
                "role": msg["role"],
                "content": msg["content"],
            })
        return filtered

    # ============ Event Emission ============

    async def emit_event(self, event: OrchestrationEvent) -> None:
        """Emit an event for SSE streaming and persistence.

        Args:
            event: Event to emit
        """
        # Add branch context to event if forked
        if self.branch_id and hasattr(event, "metadata"):
            event.metadata = event.metadata or {}
            event.metadata["branch_id"] = self.branch_id

        # Call SSE callback if set (handles both sync and async callbacks)
        if self.event_callback:
            try:
                import inspect
                if inspect.iscoroutinefunction(self.event_callback):
                    await self.event_callback(event)
                else:
                    self.event_callback(event)
            except Exception as e:
                self.logger.error(f"Error in event callback: {e}")

        # Persist to Redis if state store is configured
        if self.state_store:
            session_event = SessionEvent(
                session_id=self.session_id,
                event_type=EventType(event.type),
                event_num=self._event_num,
                agent_name=getattr(event, "agent_name", None),
                tool_name=getattr(event, "tool", None),
                input_data=getattr(event, "input", None),
                output_data={"result": getattr(event, "result", None)} if hasattr(event, "result") else None,
                duration_ms=getattr(event, "duration_ms", None),
            )
            self._event_num += 1
            await self.state_store.append_event(self.session_id, session_event)

    # ============ Checkpoint Management ============

    async def save_checkpoint(self, reason: str = "manual") -> str | None:
        """Create a checkpoint for recovery.

        Args:
            reason: Reason for checkpoint (handoff, tool_complete, manual, etc.)

        Returns:
            Checkpoint ID or None if persistence disabled
        """
        if not self.state_store or not self._session_state:
            return None

        self._checkpoint_num += 1

        checkpoint = Checkpoint(
            session_id=self.session_id,
            checkpoint_num=self._checkpoint_num,
            state_snapshot=self._session_state.to_dict(),
            agent_name=self.current_agent,
            trigger_reason=reason,
        )

        checkpoint_id = await self.state_store.save_checkpoint(checkpoint)

        # Emit checkpoint event
        await self.emit_event(CheckpointEvent(
            checkpoint_id=checkpoint_id,
            checkpoint_num=self._checkpoint_num,
            trigger_reason=reason,
        ))

        self.logger.info(f"Created checkpoint {self._checkpoint_num} for session {self.session_id}")
        return checkpoint_id

    # ============ Session Lifecycle ============

    async def complete_session(self, status: SessionStatus = SessionStatus.COMPLETED) -> None:
        """Mark session as complete.

        Args:
            status: Final status (completed, failed, cancelled)
        """
        if self._session_state:
            self._session_state.status = status
            self._session_state.completed_at = datetime.utcnow()

            if self.state_store:
                await self.state_store.update_state(
                    self.session_id,
                    {
                        "status": status.value,
                        "completed_at": self._session_state.completed_at.isoformat(),
                    },
                )

        # Save final checkpoint
        await self.save_checkpoint(reason="session_end")

    async def fail_session(self, error_message: str) -> None:
        """Mark session as failed.

        Args:
            error_message: Error description
        """
        if self._session_state:
            self._session_state.error_message = error_message

            if self.state_store:
                await self.state_store.update_state(
                    self.session_id,
                    {
                        "status": SessionStatus.FAILED.value,
                        "error_message": error_message,
                    },
                )

        await self.complete_session(SessionStatus.FAILED)

    # ============ Handoff Helper ============

    async def emit_handoff(
        self,
        from_agent: str,
        to_agent: str,
        reason: str = "",
        context: str = "",
    ) -> None:
        """Emit a handoff event and create checkpoint.

        Args:
            from_agent: Source agent name
            to_agent: Target agent name
            reason: Reason for handoff
            context: Context to pass to next agent
        """
        await self.emit_event(HandoffEvent(
            from_agent=from_agent,
            to_agent=to_agent,
            reason=reason,
            context=context,
        ))

        # Create checkpoint on handoff
        await self.save_checkpoint(reason="handoff")
