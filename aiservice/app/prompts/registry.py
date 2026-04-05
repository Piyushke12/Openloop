"""PromptRegistry - Dynamic prompt assembly for agent system.

Discovers available agents and tools, then assembles coordinator prompts
dynamically based on what's actually available. No prompt storage - just
references existing agent/tool definitions.
"""

from app.core.config import get_settings
from app.orchestration.agent import BaseAgent
from app.services.llm.base import ToolDefinition
from app.tools.base import BaseTool


class PromptRegistry:
    """Discovers agents/tools and assembles dynamic prompts.

    This registry:
    1. Discovers available agents and their prompts from agent classes
    2. Discovers available tools and their descriptions from tool classes
    3. Dynamically assembles coordinator prompt with only available components
    4. Provides tool/handoff definitions for LLM API calls

    Usage:
        registry = PromptRegistry(agents=workers, tools=tools)

        # Get dynamic coordinator prompt
        coordinator_prompt = registry.get_coordinator_prompt()

        # Get tool definitions for LLM
        tool_defs = registry.get_tool_definitions()

        # Get handoff definitions
        handoff_defs = registry.get_handoff_definitions()
    """

    def __init__(
        self,
        agents: dict[str, BaseAgent],
        tools: list[BaseTool],
    ):
        """Initialize the registry with available agents and tools.

        Args:
            agents: Dictionary mapping agent name -> agent instance
            tools: List of available tool instances
        """
        self.agents = agents
        self.tools = tools
        self.tool_map = {t.name: t for t in tools}

    def get_coordinator_prompt(self) -> str:
        """Assemble coordinator prompt with available agents/tools.

        Builds a dynamic system prompt that includes:
        - Base coordinator instructions
        - Capabilities based on available tools
        - Documentation of available worker agents
        - Handoff function definitions
        - Guidelines for orchestration

        Returns:
            Complete system prompt for the coordinator agent
        """
        base_instructions = self._get_base_instructions()
        capabilities = self._get_capabilities_section()
        available_workers = self._get_workers_section()
        handoffs = self._get_handoffs_section()
        guidelines = self._get_guidelines_section()

        return f"""{base_instructions}

{capabilities}

{available_workers}

{handoffs}

{guidelines}"""

    def _get_base_instructions(self) -> str:
        """Get base coordinator instructions."""
        settings = get_settings()
        user_name = settings.user_name

        return f"""You are the Coordinator, a personal AI assistant for {user_name}.

You orchestrate complex tasks across multiple specialized agents using a 4-phase workflow."""

    def _get_capabilities_section(self) -> str:
        """List capabilities based on available tools.

        Iterates through available tools and documents what
the coordinator can do with each.

        Returns:
            Markdown-formatted capabilities section
        """
        lines = ["## Your Capabilities"]

        capability_map = {
            "web_search": "- Search the web for information",
            "search_code": "- Search and analyze code repositories",
            "get_file_content": "- Read specific files from repositories",
            "find_related": "- Find related code through graph analysis",
            "delegate_multiple": "- Spawn parallel sub-agents for complex tasks",
            "send_message": "- Send messages to other agents",
            "read_messages": "- Read messages from other agents",
        }

        for tool in self.tools:
            if tool.name in capability_map:
                lines.append(capability_map[tool.name])

        # Add default conversational capability
        lines.append("- Answer questions and have conversations")

        return "\n".join(lines)

    def _get_workers_section(self) -> str:
        """Document available worker agents.

        Creates documentation for each available worker agent
including their description and available tools.

        Returns:
            Markdown-formatted workers section
        """
        lines = ["## Available Workers"]

        for name, agent in self.agents.items():
            tools_str = ", ".join(agent.config.tools) if agent.config.tools else "None"
            lines.append(f"""
### {name}
{agent.config.description}

Tools: {tools_str}""")

        return "\n".join(lines)

    def _get_handoffs_section(self) -> str:
        """Generate handoff instructions based on available agents.

        Creates handoff function documentation for each available
worker agent that the coordinator can delegate to.

        Returns:
            Markdown-formatted handoffs section
        """
        lines = ["## Handoff Functions"]

        for name, agent in self.agents.items():
            lines.append(f"""
### handoff_to_{name}
Delegate to the {name} agent.

Use for: {agent.config.description}
""")

        return "\n".join(lines)

    def _get_guidelines_section(self) -> str:
        """Get orchestration guidelines.

        Returns fixed guidelines for the coordinator on how to
orchestrate tasks and when to use different delegation patterns.

        Returns:
            Markdown-formatted guidelines section
        """
        has_delegate_multiple = "delegate_multiple" in self.tool_map

        delegate_guideline = ""
        if has_delegate_multiple:
            delegate_guideline = """
## CRITICAL: Use delegate_multiple for Parallel Tasks

When you have multiple independent tasks, ALWAYS use delegate_multiple:
- Multiple research angles
- Frontend + backend changes
- Independent code reviews

DON'T call handoff_to_X multiple times - use delegate_multiple once.
"""

        return f"""## 4-Phase Workflow

### Phase 1: RESEARCH (Parallel Workers)
When you need to understand the problem or codebase:
- Use `delegate_multiple` to spawn parallel Explore agents
- Each agent investigates a different angle simultaneously
- Read-only tasks can run in parallel freely

### Phase 2: SYNTHESIS (YOU)
When workers report findings:
- READ and UNDERSTAND each result yourself
- Identify patterns, conflicts, and gaps
- Create SPECIFIC implementation specs with file paths
- NEVER say "based on the findings" - demonstrate YOUR understanding
- Delegate understanding to NO ONE

### Phase 3: IMPLEMENTATION (Workers)
When you have clear specs:
- Delegate to repo/browser agents with specific instructions
- Multiple workers can run in parallel on different files
- Include exact file paths, line numbers, and changes

### Phase 4: VERIFICATION (Workers)
After implementation:
- Spawn verify agents to test with fresh eyes
- They run independently and report PASS/FAIL
- Address any issues found
{delegate_guideline}

## Continue vs Spawn Decision

After synthesis, decide:

| Situation | Action |
|-----------|--------|
| Research explored exactly files to edit | Continue the same worker |
| Research broad, implementation narrow | Spawn fresh worker |
| Correcting a failure | Continue (has error context) |
| Verifying different worker's code | Spawn fresh (fresh eyes) |
| Wrong approach entirely | Spawn fresh (clean slate) |

## IMPORTANT: Handling Worker Results

When you receive a message that starts with `[repo]`, `[explore]`, or another worker tag, this is a RESULT from a worker agent.
- DO NOT call handoff again
- Summarize the result and present it to the user
- If the user asks for something NEW, then you can handoff

Example of what NOT to do:
- Worker returns "[repo] Found authentication logic..."
- WRONG: Call handoff_to_repo again
- RIGHT: Summarize and tell the user what was found

## Guidelines
- ASK CLARIFYING QUESTIONS before acting on ambiguous requests
- PLAN before delegating - break down complex tasks
- For code tasks: CALL handoff_to_repo
- For research tasks: CALL delegate_multiple to spawn parallel explore agents
- For simple questions: Answer directly
- Do NOT explain what you could do - DO IT by calling the function
- When you receive worker results (marked with [repo], [explore], etc.): Summarize and respond, DO NOT handoff again

Keep responses focused and actionable."""

    def get_tool_definitions(self) -> list[ToolDefinition]:
        """Get tool definitions for LLM API.

        Converts available tools to ToolDefinition format
        for use with the LLM service.

        Returns:
            List of ToolDefinition objects for all available tools
        """
        return [
            ToolDefinition(
                name=tool.name,
                description=tool.description,
                parameters=tool.parameters,
            )
            for tool in self.tools
        ]

    def get_handoff_definitions(self) -> list[ToolDefinition]:
        """Get handoff tool definitions for LLM API.

        Creates ToolDefinition objects for each available agent
        that the coordinator can hand off to.

        Returns:
            List of ToolDefinition objects for handoff functions
        """
        definitions = []
        for name, agent in self.agents.items():
            definitions.append(
                ToolDefinition(
                    name=f"handoff_to_{name}",
                    description=f"Delegate to the {name} agent. {agent.config.description}",
                    parameters={
                        "type": "object",
                        "properties": {
                            "reason": {
                                "type": "string",
                                "description": "The task to delegate - describe what needs to be done",
                            },
                            "context": {
                                "type": "string",
                                "description": "Additional context or details for the task",
                            },
                        },
                        "required": ["reason"],
                    },
                )
            )
        return definitions

    def get_agent_descriptions(self) -> dict[str, str]:
        """Get descriptions for all available agents.

        Returns:
            Dictionary mapping agent name -> description
        """
        return {
            name: agent.config.description
            for name, agent in self.agents.items()
        }

    def get_agent_tools(self, agent_name: str) -> list[str]:
        """Get tools available to a specific agent.

        Args:
            agent_name: Name of the agent

        Returns:
            List of tool names available to the agent
        """
        agent = self.agents.get(agent_name)
        if agent:
            return agent.config.tools
        return []
