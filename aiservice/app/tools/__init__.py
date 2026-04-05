"""Tool registry for agentic chat."""

from typing import TYPE_CHECKING

from app.tools.base import BaseTool
from app.tools.search_code import SearchCodeTool
from app.tools.get_file_content import GetFileContentTool
from app.tools.find_related import FindRelatedTool
from app.tools.web_search import WebSearchTool
from app.tools.delegate_multiple import DelegateMultipleTool
from app.tools.send_message import SendMessageTool, ReadMessagesTool

if TYPE_CHECKING:
    from app.db.qdrant_client import QdrantManager
    from app.db.neo4j_client import Neo4jManager

# List of all tool classes (for dynamic discovery)
TOOL_CLASSES = [
    SearchCodeTool,
    GetFileContentTool,
    FindRelatedTool,
    WebSearchTool,
    DelegateMultipleTool,
    SendMessageTool,
    ReadMessagesTool,
]

# Export tool classes
__all__ = [
    "BaseTool",
    "SearchCodeTool",
    "GetFileContentTool",
    "FindRelatedTool",
    "WebSearchTool",
    "DelegateMultipleTool",
    "SendMessageTool",
    "ReadMessagesTool",
    "TOOL_CLASSES",
    "get_tools",
    "get_tool_definitions",
    "get_tool_info_for_prompt",
]


def get_tools(
    qdrant: "QdrantManager",
    neo4j: "Neo4jManager",
) -> list[BaseTool]:
    """Create tool instances with dependencies.

    Args:
        qdrant: Qdrant manager for vector operations
        neo4j: Neo4j manager for graph operations

    Returns:
        List of initialized tool instances
    """
    return [
        SearchCodeTool(qdrant, neo4j),
        GetFileContentTool(qdrant),
        FindRelatedTool(neo4j),
        WebSearchTool(),
        DelegateMultipleTool(),
        SendMessageTool(),
        ReadMessagesTool(),
    ]


def get_tool_definitions() -> list[dict]:
    """Get tool definitions for LLM API (without dependencies).

    Use this when you only need the schema, not the execution logic.

    Returns:
        List of tool definitions in OpenAI format
    """
    return [_get_schema_only_tool(cls) for cls in TOOL_CLASSES]


def get_tool_info_for_prompt() -> str:
    """Get formatted tool information for system prompt.

    Returns:
        Formatted string with all tools and their descriptions.
    """
    lines = []
    for tool_class in TOOL_CLASSES:
        instance = object.__new__(tool_class)
        lines.append(f"### `{instance.name}`")
        lines.append(instance.description.strip())
        lines.append("")  # Empty line between tools

    return "\n".join(lines)


def _get_schema_only_tool(tool_class: type) -> dict:
    """Get tool schema without initializing dependencies.

    Args:
        tool_class: Tool class to get schema for

    Returns:
        Tool definition in OpenAI format
    """
    # Create instance without calling __init__
    instance = object.__new__(tool_class)
    # Access properties directly (they don't need __init__)
    return {
        "type": "function",
        "function": {
            "name": instance.name,
            "description": instance.description,
            "parameters": instance.parameters,
        },
    }
