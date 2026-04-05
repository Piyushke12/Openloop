"""Send Message Tool - Inter-agent communication.

Allows agents to send messages to other agents' mailboxes for async communication.
"""

from app.core.logging import get_logger
from app.orchestration.mailbox import AgentMailbox
from app.tools.base import BaseTool

logger = get_logger(__name__)


class SendMessageTool(BaseTool):
    """Send a message to another agent's mailbox.

    This tool enables asynchronous communication between agents.
    Agents can send requests, responses, or notifications to each other.

    Common message types:
    - text: General message
    - request: Asking another agent to do something
    - response: Reply to a request
    - shutdown: Request agent to stop
    - plan_approval: Request approval for a plan
    - checkpoint: Notify about checkpoint creation

    Example usage:
        send_message({
            "to_agent": "repo",
            "content": "Please check the auth module for bugs",
            "msg_type": "request"
        })

        send_message({
            "to_agent": "coordinator",
            "content": "Found 3 issues in auth.py",
            "msg_type": "response"
        })
    """

    @property
    def name(self) -> str:
        return "send_message"

    @property
    def description(self) -> str:
        return """Send a message to another agent's mailbox.

Use this tool to communicate with other agents asynchronously.
Messages are stored in the recipient's mailbox and can be read when they check.

WHEN TO USE:
- Request information from another agent
- Send results back to the coordinator
- Notify about status changes
- Request approval or review
- Coordinate between parallel agents

MESSAGE TYPES:
- text: General message or notification
- request: Ask another agent to perform a task
- response: Reply to a previous request
- shutdown: Signal agent to stop (coordinator only)
- plan_approval: Submit plan for approval
- checkpoint: Notify about checkpoint

EXAMPLES:
1. Request help from repo agent:
   send_message({
     "to_agent": "repo",
     "content": "Find all usages of function X in src/",
     "msg_type": "request"
   })

2. Send findings to coordinator:
   send_message({
     "to_agent": "coordinator",
     "content": "Found the bug in line 42 of auth.py",
     "msg_type": "response"
   })

3. Notify parallel agents:
   send_message({
     "to_agent": "verify",
     "content": "Implementation complete, ready for verification",
     "msg_type": "text"
   })
"""

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "to_agent": {
                    "type": "string",
                    "description": "Name of the agent to send message to (e.g., coordinator, repo, explore, verify)"
                },
                "content": {
                    "type": "string",
                    "description": "Message content"
                },
                "msg_type": {
                    "type": "string",
                    "enum": ["text", "request", "response", "shutdown", "plan_approval", "checkpoint"],
                    "description": "Type of message",
                    "default": "text"
                },
                "from_agent": {
                    "type": "string",
                    "description": "Optional: override sender name (defaults to current agent)"
                },
                "metadata": {
                    "type": "object",
                    "description": "Optional: additional metadata for the message"
                }
            },
            "required": ["to_agent", "content"]
        }

    async def execute(
        self,
        repository_id: str,
        to_agent: str,
        content: str,
        msg_type: str = "text",
        from_agent: str | None = None,
        metadata: dict | None = None,
        session_id: str | None = None,
        **kwargs,
    ) -> str:
        """Execute send_message tool.

        Args:
            repository_id: Repository ID
            to_agent: Recipient agent name
            content: Message content
            msg_type: Message type
            from_agent: Optional sender override
            metadata: Optional metadata
            session_id: Session ID (required for mailbox routing)

        Returns:
            Confirmation message
        """
        if not session_id:
            return "Error: session_id is required to send messages"

        if not to_agent:
            return "Error: to_agent is required"

        if not content:
            return "Error: content is required"

        try:
            # Create mailbox for this session
            mailbox = AgentMailbox(session_id=session_id)

            # Send the message
            message_id = await mailbox.send_message(
                from_agent=from_agent or "unknown",
                to_agent=to_agent,
                content=content,
                msg_type=msg_type,
                metadata=metadata or {},
            )

            logger.info(
                f"Message sent: {from_agent or 'unknown'} -> {to_agent} "
                f"(type: {msg_type}, session: {session_id})"
            )

            return f"Message sent to {to_agent} (type: {msg_type}, id: {message_id})"

        except Exception as e:
            logger.error(f"Failed to send message: {e}")
            return f"Error sending message: {str(e)}"


class ReadMessagesTool(BaseTool):
    """Read messages from this agent's mailbox.

    Agents use this tool to check for incoming messages from other agents.
    """

    @property
    def name(self) -> str:
        return "read_messages"

    @property
    def description(self) -> str:
        return """Read messages from your mailbox.

Use this tool to check for messages from other agents.
Messages are returned newest first.

WHEN TO USE:
- At start of execution to check for pending requests
- Periodically during long-running tasks
- When expecting a response from another agent

NOTE: Messages are marked as read when retrieved.
"""

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "agent_name": {
                    "type": "string",
                    "description": "Your agent name (to identify which mailbox to read)"
                },
                "unread_only": {
                    "type": "boolean",
                    "description": "Only return unread messages",
                    "default": False
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum messages to return",
                    "default": 10
                }
            },
            "required": ["agent_name"]
        }

    async def execute(
        self,
        repository_id: str,
        agent_name: str,
        unread_only: bool = False,
        limit: int = 10,
        session_id: str | None = None,
        **kwargs,
    ) -> str:
        """Execute read_messages tool.

        Args:
            repository_id: Repository ID
            agent_name: Agent name whose mailbox to read
            unread_only: Only return unread messages
            limit: Maximum messages to return
            session_id: Session ID

        Returns:
            Formatted list of messages
        """
        if not session_id:
            return "Error: session_id is required to read messages"

        if not agent_name:
            return "Error: agent_name is required"

        try:
            mailbox = AgentMailbox(session_id=session_id)

            messages = await mailbox.read_messages(
                agent_name=agent_name,
                mark_read=True,
                unread_only=unread_only,
                limit=limit,
            )

            if not messages:
                return "No messages in mailbox."

            # Format messages
            lines = [f"You have {len(messages)} message(s):\n"]

            for i, msg in enumerate(messages, 1):
                status = "[NEW]" if not msg.read else "[READ]"
                lines.append(
                    f"{i}. {status} From: {msg.from_agent} | Type: {msg.msg_type}"
                )
                lines.append(f"   Time: {msg.timestamp.strftime('%H:%M:%S')}")
                lines.append(f"   Content: {msg.content[:500]}")
                if len(msg.content) > 500:
                    lines.append("   ... (truncated)")
                lines.append("")

            return "\n".join(lines)

        except Exception as e:
            logger.error(f"Failed to read messages: {e}")
            return f"Error reading messages: {str(e)}"
