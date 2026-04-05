"""Handoff mechanism between agents.

Handoffs allow agents to delegate tasks to other specialized agents.
This module provides utilities for detecting and handling handoffs.
"""

from typing import Any

from app.orchestration.agent import AgentOutput
from app.orchestration.context import OrchestrationContext


def detect_handoff(tool_calls: list[dict[str, Any]], agent_handoffs: list[str] | None) -> str | None:
    """Detect if a tool call represents a handoff.

    Args:
        tool_calls: List of tool calls from LLM response
        agent_handoffs: List of valid handoff targets

    Returns:
        Target agent name if handoff detected, None otherwise
    """
    if not agent_handoffs:
        return None

    for tool_call in tool_calls:
        tool_name = tool_call.get("function", {}).get("name", "")

        # Check if this is a handoff tool
        if tool_name.startswith("handoff_to_"):
            target = tool_name.replace("handoff_to_", "")
            if target in agent_handoffs:
                return target

    return None


def extract_handoff_reason(tool_call: dict[str, Any]) -> str:
    """Extract the reason for handoff from tool call arguments.

    Args:
        tool_call: Tool call dict

    Returns:
        Handoff reason string
    """
    import json

    arguments = tool_call.get("function", {}).get("arguments", "{}")

    try:
        if isinstance(arguments, str):
            args = json.loads(arguments)
        else:
            args = arguments
        return args.get("reason", "")
    except (json.JSONDecodeError, TypeError):
        return ""


def extract_handoff_context(tool_call: dict[str, Any]) -> str:
    """Extract the context to pass during handoff.

    Args:
        tool_call: Tool call dict

    Returns:
        Context string
    """
    import json

    arguments = tool_call.get("function", {}).get("arguments", "{}")

    try:
        if isinstance(arguments, str):
            args = json.loads(arguments)
        else:
            args = arguments
        return args.get("context", "")
    except (json.JSONDecodeError, TypeError):
        return ""


async def execute_handoff(
    context: OrchestrationContext,
    from_agent: str,
    to_agent: str,
    reason: str = "",
    handoff_context: str = "",
) -> None:
    """Execute a handoff between agents.

    Args:
        context: Orchestration context
        from_agent: Source agent name
        to_agent: Target agent name
        reason: Reason for handoff
        handoff_context: Context to pass to next agent
    """
    from app.orchestration.events import HandoffEvent

    # Emit handoff event
    await context.emit_event(HandoffEvent(
        from_agent=from_agent,
        to_agent=to_agent,
        reason=reason,
        context=handoff_context,
    ))

    # Create checkpoint on handoff
    await context.save_checkpoint(reason="handoff")

    # Add handoff message to context
    await context.add_message(
        "system",
        f"[Handoff from {from_agent} to {to_agent}] Reason: {reason}",
    )


def create_handoff_tool_call(agent_name: str, reason: str, context: str = "") -> dict[str, Any]:
    """Create a synthetic handoff tool call.

    Useful for programmatic handoffs.

    Args:
        agent_name: Target agent name
        reason: Reason for handoff
        context: Context to pass

    Returns:
        Tool call dict in OpenAI format
    """
    import json
    import uuid

    return {
        "id": f"call_{uuid.uuid4().hex[:24]}",
        "type": "function",
        "function": {
            "name": f"handoff_to_{agent_name}",
            "arguments": json.dumps({
                "reason": reason,
                "context": context,
            }),
        },
    }
