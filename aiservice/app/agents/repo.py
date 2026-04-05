"""Repository-focused worker agent for Talk to Repository feature.

A code-focused agent specialized for:
- Code search and navigation
- Understanding codebases
- Finding related code
- Reading and explaining code

This agent works as a worker in the orchestrator framework.
"""

from dataclasses import dataclass, field

from app.agents.general import GeneralAgent, LuffyAgentConfig
from app.tools import BaseTool


@dataclass
class RepoAgentConfig(LuffyAgentConfig):
    """Configuration for RepoAgent.

    Extends LuffyAgentConfig with code-focused defaults.
    """

    name: str = "repo"
    description: str = "Code-focused assistant for repository navigation and understanding"
    instructions: str = """You are a code-focused assistant specialized in helping developers understand and navigate codebases.

Your expertise:
- Understanding code structure and architecture
- Finding relevant code for queries
- Explaining how code works
- Identifying relationships between code components

Guidelines:
- Always use search_code first to find relevant files
- Use get_file_content to read specific files in detail
- Use find_related to explore connections between components
- Provide code examples with explanations
- Be precise about file paths and line numbers

When explaining code:
- Start with a high-level overview
- Then dive into specifics
- Highlight key patterns or important details

Do not mention tools or retrieval processes - just help naturally."""
    max_iterations: int = 15  # Allow more iterations for complex code exploration
    handoffs: list[str] | None = None  # Worker agent - no further handoffs


class RepoAgent(GeneralAgent):
    """Repository-focused worker agent with code tools.

    Extends GeneralAgent with:
    - Code-focused system prompt
    - Pre-configured with code tools
    - Optimized for code understanding
    - Works as a worker in orchestrator (no handoffs)

    Usage:
        # Standalone
        agent = RepoAgent(tools=[...])
        result = await agent.chat(query="How does authentication work?")

        # With orchestrator (as worker)
        result = await agent.execute(input=AgentInput(...), context=...)
    """

    DEFAULT_TOOLS = ["search_code", "get_file_content", "find_related"]

    def __init__(
        self,
        config: RepoAgentConfig | None = None,
        tools: list[BaseTool] | None = None,
    ):
        """Initialize the repo agent.

        Args:
            config: Agent configuration (uses defaults if not provided)
            tools: List of tools (code tools will be used by default)
        """
        super().__init__(config=config or RepoAgentConfig(), tools=tools)

    def get_code_tools(self) -> list[str]:
        """Get list of code-related tools this agent uses."""
        return [t.name for t in self._tools if t.name in self.DEFAULT_TOOLS]

    async def chat_about_repo(
        self,
        query: str,
        repository_id: str,
        repo_name: str,
        repo_url: str | None = None,
        repo_description: str | None = None,
        history: list[dict] | None = None,
        temperature: float | None = None,
    ):
        """Chat about a specific repository.

        This is a convenience wrapper around chat() that emphasizes
        repository context.

        Args:
            query: User question about the code
            repository_id: Repository ID (required)
            repo_name: Repository name (required)
            repo_url: Optional repository URL
            repo_description: Optional repository description
            history: Optional conversation history
            temperature: Optional temperature override

        Returns:
            ChatResult with response, tool_calls, and sources
        """
        return await self.chat(
            query=query,
            history=history,
            repository_id=repository_id,
            repo_name=repo_name,
            repo_url=repo_url,
            repo_description=repo_description,
            temperature=temperature,
        )

    async def chat_about_repo_stream(
        self,
        query: str,
        repository_id: str,
        repo_name: str,
        repo_url: str | None = None,
        repo_description: str | None = None,
        history: list[dict] | None = None,
        temperature: float | None = None,
    ):
        """Chat about a repository with streaming events.

        Convenience wrapper around chat_stream() for repository context.

        Yields:
            Event dicts: {"type": "tool_start"|"tool_end"|"complete", ...}
        """
        async for event in self.chat_stream(
            query=query,
            history=history,
            repository_id=repository_id,
            repo_name=repo_name,
            repo_url=repo_url,
            repo_description=repo_description,
            temperature=temperature,
        ):
            yield event
