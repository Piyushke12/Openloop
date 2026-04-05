"""Redis client for session persistence.

Provides connection management and basic Redis operations
for the orchestration persistence layer.
"""

import json
from typing import Any, AsyncIterator

import redis.asyncio as redis

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger

logger = get_logger(__name__)


class RedisClient(LoggerMixin):
    """Redis client for session state management.

    Handles connection lifecycle and provides low-level Redis operations.
    Uses Redis Streams for event sourcing and Hashes for state storage.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize Redis client.

        Args:
            settings: Optional settings instance. Uses global if not provided.
        """
        self.settings = settings or get_settings()
        self._client: redis.Redis | None = None
        self._db = self.settings.redis_session_db

    @property
    def client(self) -> redis.Redis:
        """Get the Redis client instance.

        Returns:
            redis.Redis: The async Redis client.

        Raises:
            RuntimeError: If client not initialized.
        """
        if self._client is None:
            raise RuntimeError("Redis client not initialized. Use async context manager.")
        return self._client

    async def __aenter__(self) -> "RedisClient":
        """Async context manager entry."""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit."""
        await self.close()

    async def connect(self) -> None:
        """Initialize connection to Redis server."""
        if self._client is not None:
            return

        self.logger.info(f"Connecting to Redis at {self.settings.redis_url} (db={self._db})")

        try:
            self._client = redis.from_url(
                self.settings.redis_url,
                db=self._db,
                decode_responses=True,
                encoding="utf-8",
            )

            # Verify connection
            await self._client.ping()
            self.logger.info("Successfully connected to Redis")

        except Exception as e:
            self.logger.error(f"Failed to connect to Redis: {e}")
            raise

    async def close(self) -> None:
        """Close connection to Redis server."""
        if self._client is not None:
            self.logger.info("Closing Redis connection")
            await self._client.aclose()
            self._client = None

    async def health_check(self) -> bool:
        """Check if Redis is accessible.

        Returns:
            True if Redis is healthy, False otherwise.
        """
        try:
            await self.client.ping()
            return True
        except Exception as e:
            self.logger.error(f"Redis health check failed: {e}")
            return False

    # ============ Hash Operations (for state) ============

    async def hset(self, key: str, mapping: dict[str, Any]) -> int:
        """Set hash fields.

        Args:
            key: Hash key.
            mapping: Field-value mapping.

        Returns:
            Number of fields added.
        """
        # Serialize values to JSON strings
        serialized = {
            k: json.dumps(v) if not isinstance(v, str) else v
            for k, v in mapping.items()
        }
        return await self.client.hset(key, mapping=serialized)

    async def hgetall(self, key: str) -> dict[str, Any]:
        """Get all hash fields.

        Args:
            key: Hash key.

        Returns:
            Dictionary of field-value pairs.
        """
        data = await self.client.hgetall(key)
        # Deserialize values from JSON strings
        result = {}
        for k, v in data.items():
            try:
                result[k] = json.loads(v)
            except (json.JSONDecodeError, TypeError):
                result[k] = v
        return result

    async def hget(self, key: str, field: str) -> Any:
        """Get a single hash field.

        Args:
            key: Hash key.
            field: Field name.

        Returns:
            Field value or None.
        """
        value = await self.client.hget(key, field)
        if value is None:
            return None
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return value

    async def hdel(self, key: str, *fields: str) -> int:
        """Delete hash fields.

        Args:
            key: Hash key.
            fields: Field names to delete.

        Returns:
            Number of fields deleted.
        """
        return await self.client.hdel(key, *fields)

    # ============ List Operations (for messages) ============

    async def rpush(self, key: str, value: Any, maxlen: int | None = None) -> int:
        """Push to list (right side).

        Args:
            key: List key.
            value: Value to push.
            maxlen: Maximum list length (trims from left).

        Returns:
            New list length.
        """
        serialized = json.dumps(value) if not isinstance(value, str) else value
        result = await self.client.rpush(key, serialized)

        if maxlen and result > maxlen:
            await self.client.ltrim(key, -maxlen, -1)

        return result

    async def lrange(self, key: str, start: int = 0, end: int = -1) -> list[Any]:
        """Get list range.

        Args:
            key: List key.
            start: Start index.
            end: End index (-1 for last).

        Returns:
            List of values.
        """
        data = await self.client.lrange(key, start, end)
        result = []
        for item in data:
            try:
                result.append(json.loads(item))
            except (json.JSONDecodeError, TypeError):
                result.append(item)
        return result

    async def llen(self, key: str) -> int:
        """Get list length.

        Args:
            key: List key.

        Returns:
            List length.
        """
        return await self.client.llen(key)

    # ============ Stream Operations (for events) ============

    async def xadd(
        self,
        key: str,
        fields: dict[str, Any],
        maxlen: int | None = None,
    ) -> str:
        """Add entry to stream.

        Args:
            key: Stream key.
            fields: Entry fields.
            maxlen: Maximum stream length.

        Returns:
            Entry ID.
        """
        serialized = {
            k: json.dumps(v) if not isinstance(v, str) else v
            for k, v in fields.items()
        }

        kwargs = {}
        if maxlen:
            kwargs["maxlen"] = maxlen

        return await self.client.xadd(key, serialized, **kwargs)

    async def xread(
        self,
        key: str,
        last_id: str = "0",
        count: int | None = None,
    ) -> list[tuple[str, dict[str, Any]]]:
        """Read from stream.

        Args:
            key: Stream key.
            last_id: Last read ID (0 for all).
            count: Maximum entries to read.

        Returns:
            List of (entry_id, fields) tuples.
        """
        kwargs = {}
        if count:
            kwargs["count"] = count

        result = await self.client.xread({key: last_id}, **kwargs)

        if not result:
            return []

        # Parse results
        entries = []
        for stream_key, stream_entries in result:
            for entry_id, fields in stream_entries:
                parsed_fields = {}
                for k, v in fields.items():
                    try:
                        parsed_fields[k] = json.loads(v)
                    except (json.JSONDecodeError, TypeError):
                        parsed_fields[k] = v
                entries.append((entry_id, parsed_fields))

        return entries

    async def xdel(self, key: str, *ids: str) -> int:
        """Delete entries from stream.

        Args:
            key: Stream key.
            ids: Entry IDs to delete.

        Returns:
            Number of entries deleted.
        """
        return await self.client.xdel(key, *ids)

    # ============ Key Operations ============

    async def exists(self, *keys: str) -> int:
        """Check if keys exist.

        Args:
            keys: Keys to check.

        Returns:
            Number of existing keys.
        """
        return await self.client.exists(*keys)

    async def delete(self, *keys: str) -> int:
        """Delete keys.

        Args:
            keys: Keys to delete.

        Returns:
            Number of keys deleted.
        """
        return await self.client.delete(*keys)

    async def expire(self, key: str, seconds: int) -> bool:
        """Set key expiration.

        Args:
            key: Key to expire.
            seconds: Expiration time in seconds.

        Returns:
            True if expiration was set.
        """
        return await self.client.expire(key, seconds)

    async def ttl(self, key: str) -> int:
        """Get key TTL.

        Args:
            key: Key to check.

        Returns:
            TTL in seconds (-1 if no expiry, -2 if doesn't exist).
        """
        return await self.client.ttl(key)


# Singleton instance
_redis_client: RedisClient | None = None


async def get_redis_client() -> AsyncIterator[RedisClient]:
    """Get Redis client as an async context manager.

    Usage:
        async with get_redis_client() as redis:
            await redis.hset(...)
    """
    client = RedisClient()
    await client.connect()
    try:
        yield client
    finally:
        await client.close()


def get_redis_client_sync() -> RedisClient:
    """Get Redis client singleton (for sync contexts).

    Note: Must call connect() before use.
    """
    global _redis_client
    if _redis_client is None:
        _redis_client = RedisClient()
    return _redis_client
