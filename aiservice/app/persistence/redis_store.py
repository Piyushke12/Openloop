"""Redis state store for session persistence.

Provides high-level operations for storing and retrieving
session state, events, and messages in Redis.
"""

from datetime import datetime
from typing import Any

from app.core.logging import LoggerMixin, get_logger
from app.persistence.models import Checkpoint, SessionEvent, SessionState, SessionStatus
from app.persistence.redis_client import RedisClient, get_redis_client_sync

logger = get_logger(__name__)

# Redis key prefixes
KEY_PREFIX = "session"
STATE_KEY = "{prefix}:{session_id}:state"
MESSAGES_KEY = "{prefix}:{session_id}:messages"
EVENTS_KEY = "{prefix}:{session_id}:events"
METADATA_KEY = "{prefix}:{session_id}:metadata"
CHECKPOINT_KEY = "{prefix}:{session_id}:checkpoint:{checkpoint_num}"

# Configuration
MAX_MESSAGES = 100
MAX_EVENTS = 10000


class RedisStateStore(LoggerMixin):
    """Redis-based state store for active sessions.

    Stores:
    - Session state as hash
    - Messages as list (capped)
    - Events as stream (for event sourcing)
    - Metadata as hash
    """

    def __init__(self, redis_client: RedisClient | None = None) -> None:
        """Initialize state store.

        Args:
            redis_client: Optional Redis client. Creates one if not provided.
        """
        self._redis = redis_client or get_redis_client_sync()

    async def connect(self) -> None:
        """Ensure Redis connection."""
        await self._redis.connect()

    async def close(self) -> None:
        """Close Redis connection."""
        await self._redis.close()

    # ============ State Operations ============

    async def save_state(self, state: SessionState) -> None:
        """Save session state to Redis.

        Args:
            state: Session state to save.
        """
        state.updated_at = datetime.utcnow()
        key = STATE_KEY.format(prefix=KEY_PREFIX, session_id=state.session_id)

        # Convert to flat dict for hash storage
        state_dict = state.to_dict()

        # Store main state fields
        await self._redis.hset(key, mapping=state_dict)

        # Store messages separately (for efficient append)
        messages_key = MESSAGES_KEY.format(prefix=KEY_PREFIX, session_id=state.session_id)
        for msg in state.messages:
            await self._redis.rpush(messages_key, msg, maxlen=MAX_MESSAGES)

        self.logger.debug(f"Saved state for session {state.session_id}")

    async def load_state(self, session_id: str) -> SessionState | None:
        """Load session state from Redis.

        Args:
            session_id: Session ID to load.

        Returns:
            Session state or None if not found.
        """
        key = STATE_KEY.format(prefix=KEY_PREFIX, session_id=session_id)

        # Check if exists
        if not await self._redis.exists(key):
            return None

        # Load state dict
        state_dict = await self._redis.hgetall(key)

        # Load messages separately
        messages_key = MESSAGES_KEY.format(prefix=KEY_PREFIX, session_id=session_id)
        messages = await self._redis.lrange(messages_key)
        state_dict["messages"] = messages

        return SessionState.from_dict(state_dict)

    async def update_state(
        self,
        session_id: str,
        updates: dict[str, Any],
    ) -> None:
        """Update specific fields in session state.

        Args:
            session_id: Session ID to update.
            updates: Fields to update.
        """
        key = STATE_KEY.format(prefix=KEY_PREFIX, session_id=session_id)
        updates["updated_at"] = datetime.utcnow().isoformat()
        await self._redis.hset(key, mapping=updates)

        self.logger.debug(f"Updated state for session {session_id}")

    async def delete_state(self, session_id: str) -> None:
        """Delete session state and all related data.

        Args:
            session_id: Session ID to delete.
        """
        keys = [
            STATE_KEY.format(prefix=KEY_PREFIX, session_id=session_id),
            MESSAGES_KEY.format(prefix=KEY_PREFIX, session_id=session_id),
            EVENTS_KEY.format(prefix=KEY_PREFIX, session_id=session_id),
            METADATA_KEY.format(prefix=KEY_PREFIX, session_id=session_id),
        ]
        await self._redis.delete(*keys)

        self.logger.info(f"Deleted state for session {session_id}")

    # ============ Message Operations ============

    async def append_message(
        self,
        session_id: str,
        message: dict[str, Any],
    ) -> int:
        """Append a message to session history.

        Args:
            session_id: Session ID.
            message: Message to append.

        Returns:
            Total message count.
        """
        key = MESSAGES_KEY.format(prefix=KEY_PREFIX, session_id=session_id)
        count = await self._redis.rpush(key, message, maxlen=MAX_MESSAGES)

        # Update state's message count
        state_key = STATE_KEY.format(prefix=KEY_PREFIX, session_id=session_id)
        await self._redis.hset(state_key, mapping={"updated_at": datetime.utcnow().isoformat()})

        self.logger.debug(f"Appended message to session {session_id}")
        return count

    async def get_messages(
        self,
        session_id: str,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Get messages for a session.

        Args:
            session_id: Session ID.
            limit: Maximum messages to return.

        Returns:
            List of messages.
        """
        key = MESSAGES_KEY.format(prefix=KEY_PREFIX, session_id=session_id)

        if limit:
            # Get last N messages
            start = -limit
        else:
            start = 0

        return await self._redis.lrange(key, start, -1)

    # ============ Event Operations ============

    async def append_event(
        self,
        session_id: str,
        event: SessionEvent,
    ) -> str:
        """Append an event to session event stream.

        Args:
            session_id: Session ID.
            event: Event to append.

        Returns:
            Event ID from Redis stream.
        """
        key = EVENTS_KEY.format(prefix=KEY_PREFIX, session_id=session_id)
        event.session_id = session_id

        event_id = await self._redis.xadd(key, event.to_dict(), maxlen=MAX_EVENTS)

        self.logger.debug(f"Appended event {event.event_type} to session {session_id}")
        return event_id

    async def get_events(
        self,
        session_id: str,
        last_id: str = "0",
        count: int | None = None,
    ) -> list[tuple[str, SessionEvent]]:
        """Get events from session event stream.

        Args:
            session_id: Session ID.
            last_id: Last read event ID (0 for all).
            count: Maximum events to return.

        Returns:
            List of (event_id, SessionEvent) tuples.
        """
        key = EVENTS_KEY.format(prefix=KEY_PREFIX, session_id=session_id)
        raw_events = await self._redis.xread(key, last_id=last_id, count=count)

        events = []
        for event_id, fields in raw_events:
            event = SessionEvent.from_dict(fields)
            events.append((event_id, event))

        return events

    async def get_event_count(self, session_id: str) -> int:
        """Get total event count for a session.

        Args:
            session_id: Session ID.

        Returns:
            Number of events.
        """
        key = EVENTS_KEY.format(prefix=KEY_PREFIX, session_id=session_id)
        events = await self._redis.xread(key, count=10000)
        return len(events)

    # ============ Checkpoint Operations ============

    async def save_checkpoint(self, checkpoint: Checkpoint) -> str:
        """Save a checkpoint for a session.

        Args:
            checkpoint: Checkpoint to save.

        Returns:
            Checkpoint ID.
        """
        key = CHECKPOINT_KEY.format(
            prefix=KEY_PREFIX,
            session_id=checkpoint.session_id,
            checkpoint_num=checkpoint.checkpoint_num,
        )

        await self._redis.hset(key, mapping=checkpoint.to_dict())

        # Update session state with checkpoint reference
        state_key = STATE_KEY.format(prefix=KEY_PREFIX, session_id=checkpoint.session_id)
        await self._redis.hset(state_key, mapping={
            "checkpoint_id": checkpoint.checkpoint_id,
            "updated_at": datetime.utcnow().isoformat(),
        })

        self.logger.info(f"Saved checkpoint {checkpoint.checkpoint_num} for session {checkpoint.session_id}")
        return checkpoint.checkpoint_id

    async def get_latest_checkpoint(
        self,
        session_id: str,
        checkpoint_num: int | None = None,
    ) -> Checkpoint | None:
        """Get the latest or specific checkpoint.

        Args:
            session_id: Session ID.
            checkpoint_num: Specific checkpoint number (latest if None).

        Returns:
            Checkpoint or None if not found.
        """
        if checkpoint_num is None:
            # Get checkpoint_id from session state
            state_key = STATE_KEY.format(prefix=KEY_PREFIX, session_id=session_id)
            state_dict = await self._redis.hgetall(state_key)
            checkpoint_id = state_dict.get("checkpoint_id")

            if not checkpoint_id:
                return None

            # Find checkpoint by ID (need to iterate)
            # For now, we'll load from session state's last checkpoint
            # This is a simplified approach - in production, you'd track checkpoint_num
            return None

        key = CHECKPOINT_KEY.format(
            prefix=KEY_PREFIX,
            session_id=session_id,
            checkpoint_num=checkpoint_num,
        )

        if not await self._redis.exists(key):
            return None

        checkpoint_dict = await self._redis.hgetall(key)
        return Checkpoint.from_dict(checkpoint_dict)

    # ============ Metadata Operations ============

    async def set_metadata(
        self,
        session_id: str,
        metadata: dict[str, Any],
    ) -> None:
        """Set session metadata.

        Args:
            session_id: Session ID.
            metadata: Metadata to set.
        """
        key = METADATA_KEY.format(prefix=KEY_PREFIX, session_id=session_id)
        await self._redis.hset(key, mapping=metadata)

    async def get_metadata(self, session_id: str) -> dict[str, Any]:
        """Get session metadata.

        Args:
            session_id: Session ID.

        Returns:
            Metadata dictionary.
        """
        key = METADATA_KEY.format(prefix=KEY_PREFIX, session_id=session_id)
        return await self._redis.hgetall(key)

    # ============ Utility Operations ============

    async def session_exists(self, session_id: str) -> bool:
        """Check if a session exists.

        Args:
            session_id: Session ID to check.

        Returns:
            True if session exists.
        """
        key = STATE_KEY.format(prefix=KEY_PREFIX, session_id=session_id)
        return bool(await self._redis.exists(key))

    async def set_session_ttl(self, session_id: str, ttl_seconds: int) -> None:
        """Set TTL for session data.

        Args:
            session_id: Session ID.
            ttl_seconds: TTL in seconds.
        """
        keys = [
            STATE_KEY.format(prefix=KEY_PREFIX, session_id=session_id),
            MESSAGES_KEY.format(prefix=KEY_PREFIX, session_id=session_id),
            EVENTS_KEY.format(prefix=KEY_PREFIX, session_id=session_id),
            METADATA_KEY.format(prefix=KEY_PREFIX, session_id=session_id),
        ]

        for key in keys:
            await self._redis.expire(key, ttl_seconds)
