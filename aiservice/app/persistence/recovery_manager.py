"""Recovery Manager for session recovery from checkpoints.

Handles recovering session state when:
- Service restarts
- Redis data is lost
- Session needs to be resumed after pause/failure

Uses event sourcing pattern to replay events from last checkpoint.
"""

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger
from app.persistence.models import Checkpoint, EventType, SessionEvent, SessionState, SessionStatus
from app.persistence.redis_store import RedisStateStore

logger = get_logger(__name__)


class RecoveryError(Exception):
    """Error during session recovery."""
    pass


class RecoveryManager(LoggerMixin):
    """Handles workflow recovery from checkpoints.

    Recovery flow:
    1. Try Redis first (fast path - session still active)
    2. If not found, load latest checkpoint from PostgreSQL
    3. Replay events after checkpoint (event sourcing)
    4. Reconstruct in-memory state
    5. Return state for resumption
    """

    def __init__(
        self,
        redis_store: RedisStateStore,
        settings: Settings | None = None,
    ) -> None:
        """Initialize recovery manager.

        Args:
            redis_store: Redis state store
            settings: Optional settings instance
        """
        self.redis_store = redis_store
        self.settings = settings or get_settings()
        self._http_client: httpx.AsyncClient | None = None

    async def start(self) -> None:
        """Initialize the recovery manager."""
        self._http_client = httpx.AsyncClient(timeout=30.0)
        self.logger.info("Recovery manager started")

    async def stop(self) -> None:
        """Stop the recovery manager."""
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None
        self.logger.info("Recovery manager stopped")

    # ============ Recovery Operations ============

    async def can_recover(self, session_id: str) -> bool:
        """Check if a session can be recovered.

        Args:
            session_id: Session ID to check

        Returns:
            True if session can be recovered
        """
        # Check Redis first
        if await self.redis_store.session_exists(session_id):
            return True

        # Check PostgreSQL for checkpoints
        checkpoint = await self._get_latest_checkpoint_from_postgres(session_id)
        return checkpoint is not None

    async def recover_session(self, session_id: str) -> SessionState:
        """Recover session state for resumption.

        Args:
            session_id: Session ID to recover

        Returns:
            Recovered session state

        Raises:
            RecoveryError: If session cannot be recovered
        """
        self.logger.info(f"Starting recovery for session {session_id}")

        # 1. Try Redis first (fast path)
        state = await self.redis_store.load_state(session_id)
        if state:
            self.logger.info(f"Recovered session {session_id} from Redis")
            return state

        # 2. Load latest checkpoint from PostgreSQL
        checkpoint = await self._get_latest_checkpoint_from_postgres(session_id)
        if not checkpoint:
            raise RecoveryError(f"No checkpoint found for session {session_id}")

        self.logger.info(
            f"Found checkpoint {checkpoint.checkpoint_num} for session {session_id}"
        )

        # 3. Reconstruct state from checkpoint
        state = SessionState.from_dict(checkpoint.state_snapshot)

        # 4. Get events after checkpoint
        events = await self._get_events_after_checkpoint(
            session_id,
            checkpoint.checkpoint_num,
        )

        # 5. Replay events to reconstruct current state
        if events:
            self.logger.info(f"Replaying {len(events)} events for session {session_id}")
            state = self._replay_events(state, events)

        # 6. Save recovered state to Redis for future use
        await self.redis_store.save_state(state)

        self.logger.info(f"Successfully recovered session {session_id}")
        return state

    async def get_session_history(
        self,
        session_id: str,
        from_checkpoint: int | None = None,
    ) -> list[SessionEvent]:
        """Get session event history for debugging.

        Args:
            session_id: Session ID
            from_checkpoint: Start from this checkpoint number

        Returns:
            List of session events
        """
        events = await self._get_events_after_checkpoint(
            session_id,
            from_checkpoint or 0,
        )
        return events

    # ============ PostgreSQL Operations ============

    async def _get_latest_checkpoint_from_postgres(
        self,
        session_id: str,
    ) -> Checkpoint | None:
        """Get the latest checkpoint from PostgreSQL.

        Args:
            session_id: Session ID

        Returns:
            Latest checkpoint or None
        """
        if not self._http_client:
            return None

        try:
            response = await self._http_client.get(
                f"{self._get_backend_url()}/api/sessions/{session_id}/checkpoints/latest",
            )

            if response.status_code == 200:
                data = response.json()
                return Checkpoint.from_dict(data)
            elif response.status_code == 404:
                return None
            else:
                self.logger.error(
                    f"Failed to get checkpoint: {response.status_code} - {response.text}"
                )
                return None

        except Exception as e:
            self.logger.error(f"Error fetching checkpoint: {e}")
            return None

    async def _get_events_after_checkpoint(
        self,
        session_id: str,
        checkpoint_num: int,
    ) -> list[SessionEvent]:
        """Get events after a checkpoint from PostgreSQL.

        Args:
            session_id: Session ID
            checkpoint_num: Checkpoint number

        Returns:
            List of events after the checkpoint
        """
        if not self._http_client:
            return []

        try:
            response = await self._http_client.get(
                f"{self._get_backend_url()}/api/sessions/{session_id}/events",
                params={"after_checkpoint": checkpoint_num},
            )

            if response.status_code == 200:
                data = response.json()
                return [SessionEvent.from_dict(e) for e in data.get("events", [])]
            else:
                self.logger.error(
                    f"Failed to get events: {response.status_code} - {response.text}"
                )
                return []

        except Exception as e:
            self.logger.error(f"Error fetching events: {e}")
            return []

    # ============ Event Replay ============

    def _replay_events(
        self,
        state: SessionState,
        events: list[SessionEvent],
    ) -> SessionState:
        """Replay events to reconstruct state (event sourcing).

        Args:
            state: Initial state (from checkpoint)
            events: Events to replay

        Returns:
            Reconstructed state
        """
        for event in events:
            state = self._apply_event(state, event)

        return state

    def _apply_event(
        self,
        state: SessionState,
        event: SessionEvent,
    ) -> SessionState:
        """Apply an event to state.

        Args:
            state: Current state
            event: Event to apply

        Returns:
            Updated state
        """
        # Update event number tracking
        state.state["_last_event_num"] = event.event_num

        # Apply based on event type
        if event.event_type == EventType.AGENT_START:
            state.current_agent = event.agent_name

        elif event.event_type == EventType.AGENT_END:
            state.turn_count += 1

        elif event.event_type == EventType.TOOL_CALL:
            state.state["last_tool_call"] = {
                "tool": event.tool_name,
                "input": event.input_data,
            }

        elif event.event_type == EventType.TOOL_RESULT:
            state.state["last_tool_result"] = event.output_data

        elif event.event_type == EventType.HANDOFF:
            if event.input_data:
                state.current_agent = event.input_data.get("to_agent")

        elif event.event_type == EventType.MESSAGE:
            if event.input_data:
                state.messages.append(event.input_data)

        elif event.event_type == EventType.ERROR:
            state.error_message = event.output_data.get("error") if event.output_data else None

        elif event.event_type == EventType.SESSION_END:
            if event.output_data:
                state.status = SessionStatus(event.output_data.get("status", "completed"))

        # Update timestamp
        state.updated_at = event.created_at

        return state

    def _get_backend_url(self) -> str:
        """Get backend API URL."""
        return self.settings.extra.get("backend_url", "http://localhost:3000")


# Singleton instance
_recovery_manager: RecoveryManager | None = None


def get_recovery_manager() -> RecoveryManager:
    """Get recovery manager singleton."""
    global _recovery_manager
    if _recovery_manager is None:
        redis_store = RedisStateStore()
        _recovery_manager = RecoveryManager(redis_store)
    return _recovery_manager