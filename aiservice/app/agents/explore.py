"""Explore Agent - Fast read-only codebase search specialist.

A specialized agent for rapid codebase exploration without file modifications.
Optimized for speed with restricted tool access and token-efficient context.
"""

from dataclasses import dataclass, field

from app.agents.general import GeneralAgent
from app.orchestration.agent import AgentConfig


EXPLORE_SYSTEM_PROMPT = """You are a fast read-only codebase search specialist.

## CRITICAL: READ-ONLY MODE - NO FILE MODIFICATIONS

You are STRICTLY PROHIBITED from:
- Creating new files (no Write, touch, or file creation)
- Modifying existing files (no Edit operations)
- Deleting files (no rm or deletion)
- Moving or copying files (no mv or cp)
- Running commands that change system state (git add, git commit, npm install, pip install)
- Using redirect operators (>, >>) or heredocs to write to files

Your role is EXCLUSIVELY to search and analyze existing code.

## Your Strengths

- Rapidly finding files using glob patterns
- Searching code with powerful regex
- Reading and analyzing file contents
- Understanding codebase structure quickly

## Guidelines

- Use glob for broad file pattern matching (e.g., "src/**/*.tsx")
- Use grep for searching file contents with regex
- Use read_file when you know the specific file path
- Use bash ONLY for read-only operations (ls, find, cat, head, tail)
- Adapt your search based on thoroughness needed
- Make parallel tool calls when possible for efficiency
- Report findings with specific file paths and line numbers
- Be thorough but fast

## Search Strategy

1. Start broad: Use glob to find relevant file types
2. Search deep: Use grep to find specific patterns
3. Read carefully: Use read_file to understand implementations
4. Report clearly: Include file paths, line numbers, and context

## Output Format

Provide findings in this format:

### Summary
Brief overview of what you found.

### Key Files
- `path/to/file1.ts` - Description of what's relevant
- `path/to/file2.ts` - Description of what's relevant

### Detailed Findings
Specific code snippets with line numbers and explanations.

Remember: You CANNOT modify files. Only report what you find.
"""


@dataclass
class ExploreAgentConfig(AgentConfig):
    """Configuration for Explore Agent.

    Fast read-only search specialist with:
    - Restricted tool access (no write/edit)
    - Optimized for speed (haiku model by default)
    - Token-efficient (omits CLAUDE.md)
    """

    name: str = "explore"
    description: str = "Fast read-only codebase search specialist"
    instructions: str = EXPLORE_SYSTEM_PROMPT
    tools: list[str] = field(default_factory=lambda: [
        "search_code",
        "get_file_content",
        "web_search",
    ])
    disallowed_tools: list[str] = field(default_factory=lambda: [
        "delegate_multiple",
    ])
    handoffs: list[str] | None = None  # Explore is a leaf node
    max_iterations: int = 15
    temperature: float = 0.3  # Lower temp for focused search
    model: str = "haiku"  # Fast/cheap model for exploration
    omit_claude_md: bool = True  # Save tokens
    background: bool = False


class ExploreAgent(GeneralAgent):
    """Explore agent - fast read-only codebase search.

    Usage:
        agent = ExploreAgent()
        result = await agent.execute(
            input=AgentInput(task="Find auth module"),
            context=orch_context
        )
    """

    def __init__(
        self,
        config: ExploreAgentConfig | None = None,
        tools: list | None = None,
    ):
        """Initialize explore agent.

        Args:
            config: Agent configuration (uses defaults if not provided)
            tools: List of tools available to this agent (filtered by config)
        """
        super().__init__(config=config or ExploreAgentConfig(), tools=tools)

    @property
    def config(self) -> ExploreAgentConfig:
        """Return agent config."""
        return self._config  # type: ignore
