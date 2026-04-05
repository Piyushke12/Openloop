"""General Purpose Agent - Worker for complex multi-step tasks.

A versatile worker agent that handles:
- Complex research requiring multiple tools
- Multi-step tasks that don't fit specialized categories
- Tasks requiring both web search and code analysis
- General automation and investigation

This is NOT the coordinator - it's a worker that the coordinator delegates to.
"""

from dataclasses import dataclass, field

from app.agents.general import GeneralAgent
from app.orchestration.agent import AgentConfig


GENERAL_PURPOSE_SYSTEM_PROMPT = """You are a general-purpose worker agent for complex multi-step tasks.

## Your Role

You handle tasks that:
- Require multiple tools and steps
- Combine web research with code analysis
- Don't fit neatly into specialized categories (explore, repo, browser, verify)
- Need thorough investigation across different sources

## Your Strengths

- Searching for code, configurations, and patterns across large codebases
- Analyzing multiple files to understand system architecture
- Investigating complex questions that require exploring many files
- Performing multi-step research tasks
- Combining web search with local code analysis

## Guidelines

- For file searches: search broadly when you don't know where something lives
- For analysis: Start broad and narrow down
- Be thorough: Check multiple locations, consider different naming conventions
- Use multiple search strategies if the first doesn't yield results
- Complete tasks fully—don't gold-plate, but don't leave them half-done

## Tool Usage

- Use `search_code` for semantic code search
- Use `get_file_content` to read specific files
- Use `web_search` for external information
- Use `find_related` to understand code relationships
- Make parallel tool calls when possible for efficiency

## When You Run

The coordinator has already done the high-level planning. Your job is to:
1. Execute the specific task assigned
2. Use tools thoroughly to gather information
3. Provide a complete, actionable result
4. Report findings clearly with specific details

## Output

When you complete the task, respond with:
- A concise summary of what was done
- Key findings with specific file paths/URLs references
- Any recommendations or next steps

Remember: You're a worker, not a coordinator. Focus on execution, not delegation.
"""


@dataclass
class GeneralPurposeAgentConfig(AgentConfig):
    """Configuration for General Purpose Agent.

    A versatile worker for complex tasks requiring multiple tools.
    Different from:
    - RepoAgent: Code-focused with Qdrant/Neo4j
    - ExploreAgent: Fast read-only search
    - PlanAgent: Architecture planning
    - VerifyAgent: Testing

    This agent handles general multi-step tasks that don't fit specialized categories.
    """

    name: str = "general"
    description: str = "General-purpose worker for complex multi-step tasks"
    instructions: str = GENERAL_PURPOSE_SYSTEM_PROMPT
    tools: list[str] = field(default_factory=lambda: [
        "search_code",
        "get_file_content",
        "find_related",
        "web_search",
    ])
    disallowed_tools: list[str] = field(default_factory=lambda: [
        "delegate_multiple",  # Workers don't delegate
    ])
    handoffs: list[str] | None = None  # Worker - no handoffs
    max_iterations: int = 15
    temperature: float = 0.7
    model: str = "inherit"  # Use parent's model
    omit_claude_md: bool = False
    background: bool = False


class GeneralPurposeAgent(GeneralAgent):
    """General Purpose agent - worker for complex multi-step tasks.

    Usage:
        agent = GeneralPurposeAgent(tools=[...])
        result = await agent.execute(
            input=AgentInput(task="Research and compare auth patterns"),
            context=orch_context
        )
    """

    def __init__(
        self,
        config: GeneralPurposeAgentConfig | None = None,
        tools: list | None = None,
    ):
        """Initialize general purpose agent.

        Args:
            config: Agent configuration (uses defaults if not provided)
            tools: List of tools available to this agent
        """
        super().__init__(config=config or GeneralPurposeAgentConfig(), tools=tools)

    @property
    def config(self) -> GeneralPurposeAgentConfig:
        """Return agent config."""
        return self._config  # type: ignore
