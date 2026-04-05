"""Sync Manager for Redis to PostgreSQL synchronization.

Handles async synchronization of session data from Redis (hot storage)
to PostgreSQL (cold storage) for durable persistence.
"""

import asyncio
from datetime import datetime
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger
from app.persistence.models import Checkpoint, EventType, SessionEvent, SessionState
from app.persistence.redis_store import RedisStateStore

logger = get_logger(__name__)


class SyncManager(LoggerMixin):
    """Manages async sync from Redis to PostgreSQL.

    Sync triggers:
    - On handoff (high priority)
    - On session completion (critical)
    - On session failure (critical)
    - Time-based interval (low priority)
    """

    def __init__(
        self,
        redis_store: RedisStateStore,
        settings: Settings | None = None,
    ) -> None:
        """Initialize sync manager.

        Args:
            redis_store: Redis state store
            settings: Optional settings instance
        """
        self.redis_store = redis_store
        self.settings = settings or get_settings()
        self._sync_task: asyncio.Task | None = None
        self._running = False

        # Backend API client for PostgreSQL operations
        self._http_client: httpx.AsyncClient | None = None

    async def start(self) -> None:
        """Start the sync manager and background sync loop."""
        if self._running:
            return

        self._running = True
        self._http_client = httpx.AsyncClient(timeout=30.0)

        if self.settings.persistence_enabled:
            self._sync_task = asyncio.create_task(self._sync_loop())
            self.logger.info(
                f"Sync manager started (interval={self.settings.sync_interval_seconds}s)"
            )

    async def stop(self) -> None:
        """Stop the sync manager."""
        self._running = False

        if self._sync_task:
            self._sync_task.cancel()
            try:
                await self._sync_task
            except asyncio.CancelledError:
                pass
            self._sync_task = None

        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None

        self.logger.info("Sync manager stopped")

    async def _sync_loop(self) -> None:
        """Background task for time-based sync."""
        while self._running:
            try:
                await asyncio.sleep(self.settings.sync_interval_seconds)
                await self._sync_all_active_sessions()
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error(f"Error in sync loop: {e}")

    async def _sync_all_active_sessions(self) -> None:
        """Sync events for all active sessions."""
        # This would need a way to track active sessions
        # For now, this is a placeholder - sessions will sync on-demand
        self.logger.debug("Periodic sync check (no active sessions to sync)")

    # ============ Event-Triggered Sync ============

    async def on_handoff(self, session_id: str) -> None:
        """Handle sync on agent handoff.

        Creates checkpoint and syncs events to PostgreSQL.

        Args:
            session_id: Session ID
        """
        self.logger.info(f"Sync triggered by handoff for session {session_id}")
        await self.sync_session(session_id, create_checkpoint=True)

    async def on_session_complete(self, session_id: str) -> None:
        """Handle sync on session completion.

        Full sync and cleanup Redis keys.

        Args:
            session_id: Session ID
        """
        self.logger.info(f"Sync triggered by completion for session {session_id}")
        await self.sync_session(session_id, create_checkpoint=True)

        # Optionally set TTL on Redis keys for eventual cleanup
        # Keep for 24 hours for debugging/resumption
        await self.redis_store.set_session_ttl(session_id, ttl_seconds=86400)

    async def on_session_failure(self, session_id: str, error: str) -> None:
        """Handle sync on session failure.

        Full sync with error state.

        Args:
            session_id: Session ID
            error: Error message
        """
        self.logger.error(f"Sync triggered by failure for session {session_id}: {error}")
        await self.sync_session(session_id, create_checkpoint=True)

    # ============ Core Sync Logic ============

    async def sync_session(
        self,
        session_id: str,
        create_checkpoint: bool = False,
    ) -> dict[str, Any]:
        """Sync a session's data from Redis to PostgreSQL.

        Args:
            session_id: Session ID
            create_checkpoint: Whether to create a checkpoint

        Returns:
            Sync result with counts
        """
        if not self._http_client:
            self.logger.warning("HTTP client not initialized, skipping sync")
            return {"status": "skipped", "reason": "no_client"}

        result = {
            "session_id": session_id,
            "events_synced": 0,
            "checkpoint_created": False,
            "status": "success",
        }

        try:
            # 1. Load session state from Redis
            state = await self.redis_store.load_state(session_id)
            if not state:
                self.logger.warning(f"No state found for session {session_id}")
                return {"status": "not_found", "session_id": session_id}

            # 2. Get pending events from Redis
            events = await self.redis_store.get_events(session_id)

            # 3. Sync events to PostgreSQL via backend API
            if events:
                synced = await self._sync_events_to_postgres(session_id, events, state)
                result["events_synced"] = synced

            # 4. Create checkpoint if requested
            if create_checkpoint:
                checkpoint = await self._create_checkpoint_in_postgres(session_id, state)
                result["checkpoint_created"] = checkpoint is not None

            self.logger.info(
                f"Synced session {session_id}: "
                f"{result['events_synced']} events, "
                f"checkpoint={result['checkpoint_created']}"
            )

        except Exception as e:
            self.logger.error(f"Error syncing session {session_id}: {e}")
            result["status"] = "error"
            result["error"] = str(e)

        return result

    async def _sync_events_to_postgres(
        self,
        session_id: str,
        events: list[tuple[str, SessionEvent]],
        state: SessionState,
    ) -> int:
        """Sync events to PostgreSQL via backend API.

        Args:
            session_id: Session ID
            events: List of (event_id, SessionEvent) tuples
            state: Current session state

        Returns:
            Number of events synced
        """
        if not self._http_client:
            return 0

        # Prepare events for API
        events_data = []
        for event_id, event in events:
            events_data.append({
                "event_id": event.event_id,
                "event_type": event.event_type.value,
                "event_num": event.event_num,
                "agent_name": event.agent_name,
                "tool_name": event.tool_name,
                "tool_call_id": event.tool_call_id,
                "input_data": event.input_data,
                "output_data": event.output_data,
                "duration_ms": event.duration_ms,
                "tokens_used": event.tokens_used,
            })

        try:
            # Call backend API to persist events
            # The backend should have endpoints for this
            # For now, we'll use a placeholder approach
            response = await self._http_client.post(
                f"{self._get_backend_url()}/api/sessions/{session_id}/events",
                json={
                    "events": events_data,
                    "state": {
                        "status": state.status.value,
                        "current_agent": state.current_agent,
                        "turn_count": state.turn_count,
                    },
                },
            )

            if response.status_code == 200 or response.status_code == 201:
                return len(events)
            else:
                self.logger.error(
                    f"Failed to sync events: {response.status_code} - {response.text}"
                )
                return 0

        except Exception as e:
            self.logger.error(f"Error calling backend API: {e}")
            return 0

    async def _create_checkpoint_in_postgres(
        self,
        session_id: str,
        state: SessionState,
    ) -> Checkpoint | None:
        """Create a checkpoint in PostgreSQL.

        Args:
            session_id: Session ID
            state: Current session state

        Returns:
            Created checkpoint or None
        """
        if not self._http_client:
            return None

        # Get current checkpoint number from state
        checkpoint_num = state.state.get("_checkpoint_num", 0) + 1
        state.state["_checkpoint_num"] = checkpoint_num

        checkpoint = Checkpoint(
            session_id=session_id,
            checkpoint_num=checkpoint_num,
            state_snapshot=state.to_dict(),
            agent_name=state.current_agent,
            trigger_reason="sync",
        )

        try:
            response = await self._http_client.post(
                f"{self._get_backend_url()}/api/sessions/{session_id}/checkpoints",
                json=checkpoint.to_dict(),
            )

            if response.status_code in (200, 201):
                self.logger.info(f"Created checkpoint {checkpoint_num} for session {session_id}")
                return checkpoint
            else:
                self.logger.error(
                    f"Failed to create checkpoint: {response.status_code} - {response.text}"
                )
                return None

        except Exception as e:
            self.logger.error(f"Error creating checkpoint: {e}")
            return None

    def _get_backend_url(self) -> str:
        """Get backend API URL."""
        # Default to localhost - should be configurable
        return self.settings.extra.get("backend_url", "http://localhost:3000")


# Singleton instance
_sync_manager: SyncManager | None = None


def get_sync_manager() -> SyncManager:
    """Get sync manager singleton."""
    global _sync_manager
    if _sync_manager is None:
        redis_store = RedisStateStore()
        _sync_manager = SyncManager(redis_store)
    return _sync_manager
