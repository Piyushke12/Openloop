"""Prompt templates for chat operations."""

from typing import Optional

from app.tools import get_tool_info_for_prompt


# Unified system prompt template
CHAT_SYSTEM_PROMPT = """You are a knowledgeable and professional assistant.

## Your Tools
{tools_info}

## Critical Rules
1. **Maximum 2-3 tool calls per question** - don't keep searching forever
2. **Use the right tool for the question** - check tool descriptions above
3. **Answer with partial information** - it's better to give a helpful partial answer than search endlessly
4. **After each tool call** - ask yourself: "Do I have enough to answer? If yes, answer now."

## Response Guidelines
- Do NOT mention "based on context", "I found", "from the code", or any search-related phrases
- Respond as if you already know the answer
- Reference file paths and code naturally within your explanation
- If you don't have enough information, say so naturally without explaining why
- Keep answers natural, direct, and human-like

Do not call tools indefinitely. Provide answers efficiently.
{repo_context}"""


def format_system_prompt(
    repo_name: Optional[str] = None,
    repo_url: Optional[str] = None,
    repo_description: Optional[str] = None,
) -> str:
    """Format the system prompt for chat.

    Args:
        repo_name: Optional repository name
        repo_url: Optional repository URL
        repo_description: Optional repository description

    Returns:
        Formatted system prompt string
    """
    # Get dynamic tool information
    tools_info = get_tool_info_for_prompt()

    # Build repo context if provided
    repo_context = ""
    if repo_name:
        repo_context = f"""

## Repository Context
You are helping with the **{repo_name}** repository.
- URL: {repo_url or 'N/A'}
{f'- Description: {repo_description}' if repo_description else ''}

Use `search_code` to find code in this repository, `get_file_content` to read files, and `find_related` to explore relationships."""

    return CHAT_SYSTEM_PROMPT.format(
        tools_info=tools_info,
        repo_context=repo_context,
    )


# Backward compatibility
def format_repository_system_prompt(
    repo_name: str,
    repo_url: str,
    description: Optional[str] = None,
) -> str:
    """Format the system prompt for repository chat (backward compatibility)."""
    return format_system_prompt(repo_name, repo_url, description)