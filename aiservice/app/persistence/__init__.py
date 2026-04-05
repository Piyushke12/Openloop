"""Persistence layer for agent orchestration.

Provides two-tier storage:
- Redis: Hot storage for active session state
- PostgreSQL: Cold storage for durable persistence
"""

# Legacy persistence models (for session/orchestration)
from app.persistence.models import (
    Checkpoint,
    EventType,
    SessionEvent,
    SessionState,
    SessionStatus,
)
from app.persistence.redis_client import RedisClient, get_redis_client, get_redis_client_sync
from app.persistence.redis_store import RedisStateStore
from app.persistence.sync_manager import SyncManager, get_sync_manager
from app.persistence.recovery_manager import RecoveryManager, RecoveryError, get_recovery_manager

__all__ = [
    # Legacy Models
    "Checkpoint",
    "SessionEvent",
    "SessionState",
    "SessionStatus",
    "EventType",
    # Redis
    "RedisClient",
    "get_redis_client",
    "get_redis_client_sync",
    "RedisStateStore",
    # Sync & Recovery
    "SyncManager",
    "get_sync_manager",
    "RecoveryManager",
    "RecoveryError",
    "get_recovery_manager",
]
