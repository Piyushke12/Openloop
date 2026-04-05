"""Agent Mailbox - Inter-agent communication system.

Provides Redis-backed mailbox for agents to send messages to each other.
Each agent has its own mailbox for receiving messages from other agents.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.core.logging import LoggerMixin, get_logger
from app.persistence.redis_client import RedisClient

logger = get_logger(__name__)

# Redis key prefixes for mailbox
MAILBOX_PREFIX = "mailbox"
MAILBOX_KEY = "{prefix}:{session_id}:{agent_name}"
AGENT_PRESENCE_KEY = "{prefix}:{session_id}:presence"


@dataclass
class AgentMessage:
    """A message sent between agents."""

    message_id: str
    from_agent: str
    to_agent: str
    content: str
    msg_type: str  # text, request, response, shutdown, plan_approval, etc.
    timestamp: datetime
    metadata: dict[str, Any] = field(default_factory=dict)
    read: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "message_id": self.message_id,
            "from_agent": self.from_agent,
            "to_agent": self.to_agent,
            "content": self.content,
            "msg_type": self.msg_type,
            "timestamp": self.timestamp.isoformat(),
            "metadata": self.metadata,
            "read": self.read,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AgentMessage":
        """Create from dictionary."""
        return cls(
            message_id=data["message_id"],
            from_agent=data["from_agent"],
            to_agent=data["to_agent"],
            content=data["content"],
            msg_type=data["msg_type"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            metadata=data.get("metadata", {}),
            read=data.get("read", False),
        )


class AgentMailbox(LoggerMixin):
    """Redis-backed mailbox for agent-to-agent communication.

    Each agent has its own mailbox (a Redis list) where other agents
    can send messages. Messages are persisted and can be read asynchronously.

    Usage:
        mailbox = AgentMailbox(session_id, redis_client)

        # Send message
        await mailbox.send_message(
            from_agent="coordinator",
            to_agent="repo",
            content="Please check the auth module",
            msg_type="request"
        )

        # Receive messages
        messages = await mailbox.read_messages("repo")
    """

    def __init__(
        self,
        session_id: str,
        redis_client: RedisClient | None = None,
    ) -> None:
        """Initialize mailbox.

        Args:
            session_id: Session identifier
            redis_client: Optional Redis client
        """
        self.session_id = session_id
        self._redis = redis_client
        self._max_messages_per_mailbox = 100

    async def _get_redis(self) -> RedisClient:
        """Get Redis client, creating if needed."""
        if self._redis is None:
            from app.persistence.redis_client import get_redis_client_sync
            self._redis = get_redis_client_sync()
            await self._redis.connect()
        return self._redis

    def _get_mailbox_key(self, agent_name: str) -> str:
        """Get Redis key for agent's mailbox."""
        return MAILBOX_KEY.format(
            prefix=MAILBOX_PREFIX,
            session_id=self.session_id,
            agent_name=agent_name,
        )

    async def send_message(
        self,
        from_agent: str,
        to_agent: str,
        content: str,
        msg_type: str = "text",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """Send a message to another agent's mailbox.

        Args:
            from_agent: Sender agent name
            to_agent: Recipient agent name
            content: Message content
            msg_type: Message type (text, request, response, shutdown, etc.)
            metadata: Optional metadata

        Returns:
            Message ID
        """
        redis = await self._get_redis()

        message = AgentMessage(
            message_id=f"msg_{datetime.utcnow().timestamp()}_{from_agent}_{to_agent}",
            from_agent=from_agent,
            to_agent=to_agent,
            content=content,
            msg_type=msg_type,
            timestamp=datetime.utcnow(),
            metadata=metadata or {},
            read=False,
        )

        mailbox_key = self._get_mailbox_key(to_agent)

        # Push message to recipient's mailbox (left push = newest first)
        await redis.client.lpush(
            mailbox_key,
            json.dumps(message.to_dict())
        )

        # Trim mailbox to max size
        await redis.client.ltrim(
            mailbox_key,
            0,
            self._max_messages_per_mailbox - 1
        )

        self.logger.debug(
            f"Message sent: {from_agent} -> {to_agent} "
            f"(type: {msg_type})"
        )

        return message.message_id

    async def read_messages(
        self,
        agent_name: str,
        mark_read: bool = True,
        unread_only: bool = False,
        limit: int = 50,
    ) -> list[AgentMessage]:
        """Read messages from an agent's mailbox.

        Args:
            agent_name: Agent whose mailbox to read
            mark_read: Whether to mark messages as read
            unread_only: Only return unread messages
            limit: Maximum messages to return

        Returns:
            List of messages (newest first)
        """
        redis = await self._get_redis()
        mailbox_key = self._get_mailbox_key(agent_name)

        # Get all messages from mailbox
        raw_messages = await redis.client.lrange(mailbox_key, 0, limit - 1)

        messages = []
        for raw in raw_messages:
            try:
                data = json.loads(raw)
                msg = AgentMessage.from_dict(data)

                if unread_only and msg.read:
                    continue

                messages.append(msg)

            except (json.JSONDecodeError, KeyError) as e:
                self.logger.error(f"Failed to parse message: {e}")
                continue

        # Mark as read if requested
        if mark_read and messages:
            for msg in messages:
                msg.read = True

            # Update mailbox with read status
            if unread_only:
                # Only update the messages we read
                updated_data = [json.dumps(m.to_dict()) for m in messages]
                # Clear and re-add (inefficient but simple)
                await redis.client.delete(mailbox_key)
                for data in reversed(updated_data):
                    await redis.client.rpush(mailbox_key, data)

        return messages

    async def get_unread_count(self, agent_name: str) -> int:
        """Get count of unread messages for an agent.

        Args:
            agent_name: Agent name

        Returns:
            Number of unread messages
        """
        messages = await self.read_messages(
            agent_name,
            mark_read=False,
            limit=100
        )
        return sum(1 for m in messages if not m.read)

    async def clear_mailbox(self, agent_name: str) -> None:
        """Clear all messages from an agent's mailbox.

        Args:
            agent_name: Agent name
        """
        redis = await self._get_redis()
        mailbox_key = self._get_mailbox_key(agent_name)
        await redis.client.delete(mailbox_key)
        self.logger.info(f"Cleared mailbox for {agent_name}")

    async def broadcast(
        self,
        from_agent: str,
        to_agents: list[str],
        content: str,
        msg_type: str = "broadcast",
        metadata: dict[str, Any] | None = None,
    ) -> list[str]:
        """Broadcast a message to multiple agents.

        Args:
            from_agent: Sender agent name
            to_agents: List of recipient agent names
            content: Message content
            msg_type: Message type
            metadata: Optional metadata

        Returns:
            List of message IDs
        """
        message_ids = []
        for to_agent in to_agents:
            msg_id = await self.send_message(
                from_agent=from_agent,
                to_agent=to_agent,
                content=content,
                msg_type=msg_type,
                metadata=metadata,
            )
            message_ids.append(msg_id)

        self.logger.info(
            f"Broadcast from {from_agent} to {len(to_agents)} agents"
        )

        return message_ids

    async def wait_for_message(
        self,
        agent_name: str,
        timeout: float = 30.0,
        msg_type: str | None = None,
        from_agent: str | None = None,
    ) -> AgentMessage | None:
        """Wait for a message to arrive in an agent's mailbox.

        Args:
            agent_name: Agent to wait for
            timeout: Maximum time to wait (seconds)
            msg_type: Only wait for messages of this type
            from_agent: Only wait for messages from this agent

        Returns:
            Message or None if timeout
        """
        import asyncio

        start_time = datetime.utcnow()

        while True:
            messages = await self.read_messages(
                agent_name,
                mark_read=True,
                limit=10,
            )

            # Filter by criteria
            for msg in messages:
                if msg_type and msg.msg_type != msg_type:
                    continue
                if from_agent and msg.from_agent != from_agent:
                    continue
                return msg

            # Check timeout
            elapsed = (datetime.utcnow() - start_time).total_seconds()
            if elapsed >= timeout:
                return None

            # Wait a bit before checking again
            await asyncio.sleep(0.5)


class MailboxManager(LoggerMixin):
    """Manager for agent mailboxes across sessions.

    Provides a higher-level interface for mailbox operations
    and tracks agent presence.
    """

    def __init__(self, redis_client: RedisClient | None = None) -> None:
        """Initialize mailbox manager.

        Args:
            redis_client: Optional Redis client
        """
        self._redis = redis_client
        self._mailboxes: dict[str, AgentMailbox] = {}

    async def _get_redis(self) -> RedisClient:
        """Get Redis client."""
        if self._redis is None:
            from app.persistence.redis_client import get_redis_client_sync
            self._redis = get_redis_client_sync()
            await self._redis.connect()
        return self._redis

    def get_mailbox(self, session_id: str) -> AgentMailbox:
        """Get or create mailbox for a session.

        Args:
            session_id: Session identifier

        Returns:
            AgentMailbox instance
        """
        if session_id not in self._mailboxes:
            self._mailboxes[session_id] = AgentMailbox(
                session_id=session_id,
                redis_client=self._redis,
            )
        return self._mailboxes[session_id]

    async def register_agent(
        self,
        session_id: str,
        agent_name: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Register an agent as active in a session.

        Args:
            session_id: Session ID
            agent_name: Agent name
            metadata: Optional agent metadata
        """
        redis = await self._get_redis()
        presence_key = AGENT_PRESENCE_KEY.format(
            prefix=MAILBOX_PREFIX,
            session_id=session_id,
        )

        agent_info = {
            "name": agent_name,
            "registered_at": datetime.utcnow().isoformat(),
            "metadata": json.dumps(metadata or {}),
        }

        await redis.client.hset(
            presence_key,
            mapping={agent_name: json.dumps(agent_info)}
        )

        self.logger.debug(f"Registered agent {agent_name} in session {session_id}")

    async def unregister_agent(self, session_id: str, agent_name: str) -> None:
        """Unregister an agent from a session.

        Args:
            session_id: Session ID
            agent_name: Agent name
        """
        redis = await self._get_redis()
        presence_key = AGENT_PRESENCE_KEY.format(
            prefix=MAILBOX_PREFIX,
            session_id=session_id,
        )

        await redis.client.hdel(presence_key, agent_name)

        # Clear the agent's mailbox
        mailbox = self.get_mailbox(session_id)
        await mailbox.clear_mailbox(agent_name)

        self.logger.debug(f"Unregistered agent {agent_name} from session {session_id}")

    async def get_active_agents(self, session_id: str) -> list[dict[str, Any]]:
        """Get list of active agents in a session.

        Args:
            session_id: Session ID

        Returns:
            List of agent info dictionaries
        """
        redis = await self._get_redis()
        presence_key = AGENT_PRESENCE_KEY.format(
            prefix=MAILBOX_PREFIX,
            session_id=session_id,
        )

        agents_data = await redis.client.hgetall(presence_key)
        agents = []

        for agent_name, data in agents_data.items():
            try:
                info = json.loads(data)
                agents.append(info)
            except json.JSONDecodeError:
                continue

        return agents

    async def cleanup_session(self, session_id: str) -> None:
        """Clean up all mailbox data for a session.

        Args:
            session_id: Session ID
        """
        redis = await self._get_redis()

        # Get all active agents
        agents = await self.get_active_agents(session_id)

        # Clear mailboxes
        mailbox = self.get_mailbox(session_id)
        for agent in agents:
            await mailbox.clear_mailbox(agent["name"])

        # Remove presence key
        presence_key = AGENT_PRESENCE_KEY.format(
            prefix=MAILBOX_PREFIX,
            session_id=session_id,
        )
        await redis.client.delete(presence_key)

        # Remove from cache
        if session_id in self._mailboxes:
            del self._mailboxes[session_id]

        self.logger.info(f"Cleaned up mailbox data for session {session_id}")
