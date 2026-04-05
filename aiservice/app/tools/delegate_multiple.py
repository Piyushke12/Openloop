"""Delegate Multiple Tool - Parallel subtask delegation.

Allows the coordinator agent to break a complex task into multiple
parallel subtasks that run concurrently.
"""

from app.tools.base import BaseTool
from app.core.logging import get_logger

logger = get_logger(__name__)


class DelegateMultipleTool(BaseTool):
    """Break a task into multiple parallel subtasks for execution.

    This is the coordinator's primary tool for parallel execution.
    When the coordinator needs to investigate multiple angles or
    work on different parts of a problem simultaneously, it uses
    this tool to spawn parallel agents.

    The valid agents are configured dynamically based on available workers.
    To disable an agent, simply remove it from the workers dict in chat.py.

    Example usage:
        delegate_multiple({
            "subtasks": [
                {
                    "agent": "explore",
                    "task": "Find auth-related code in src/auth/",
                    "purpose": "Understanding auth module structure",
                    "name": "auth_explorer"
                },
                {
                    "agent": "repo",
                    "task": "Search for token storage patterns",
                    "purpose": "Finding secure token storage examples",
                    "name": "token_researcher"
                }
            ]
        })
    """

    def __init__(self, valid_agents: list[str] | None = None):
        """Initialize with list of valid agent types.

        Args:
            valid_agents: List of valid agent names (e.g., ["explore", "repo"])
                         If None, defaults to all standard agents
        """
        self._valid_agents = set(valid_agents) if valid_agents else {
            "explore", "repo", "browser", "verify", "plan", "general"
        }

    @property
    def name(self) -> str:
        return "delegate_multiple"

    @property
    def description(self) -> str:
        # Build dynamic agent list for description
        agent_descriptions = {
            "explore": "Fast read-only search specialist (for research)",
            "repo": "Code-focused worker (for implementation)",
            "browser": "Web automation (for external data)",
            "verify": "Independent verification (for testing)",
            "plan": "Software architect (for planning)",
            "general": "General-purpose worker (for complex tasks)",
        }

        available_agents = "\n".join(
            f"- {agent}: {agent_descriptions.get(agent, 'Worker agent')}"
            for agent in sorted(self._valid_agents)
        )

        return f"""Break a complex task into multiple parallel subtasks.

Use this when you need to investigate multiple aspects of a problem simultaneously
or when independent tasks can run in parallel.

WHEN TO USE:
- Multiple independent research tasks (e.g., investigate auth bug AND research token storage)
- Parallel implementation on different file groups
- Covering multiple angles of a question
- Any situation where work can be parallelized

CONCURRENCY RULES:
- Read-only tasks (research) - run in parallel freely
- Write-heavy tasks (implementation) - one at a time per set of files
- Verification can run alongside implementation on different file areas

AVAILABLE AGENTS:
{available_agents}

EXAMPLES:
1. Research phase:
   delegate_multiple({{
     "subtasks": [
       {{"agent": "explore", "task": "Find auth module", "purpose": "Locate auth code"}},
       {{"agent": "explore", "task": "Find user model", "purpose": "Understand user data"}}
     ]
   }})

2. Parallel implementation:
   delegate_multiple({{
     "subtasks": [
       {{"agent": "repo", "task": "Fix frontend auth", "purpose": "Frontend changes"}},
       {{"agent": "repo", "task": "Fix backend auth", "purpose": "Backend changes"}}
     ]
   }})
"""

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "subtasks": {
                    "type": "array",
                    "description": "List of subtasks to execute in parallel",
                    "items": {
                        "type": "object",
                        "properties": {
                            "agent": {
                                "type": "string",
                                "enum": sorted(self._valid_agents),
                                "description": "Type of agent to spawn for this subtask"
                            },
                            "task": {
                                "type": "string",
                                "description": "The specific task for this agent to perform"
                            },
                            "purpose": {
                                "type": "string",
                                "description": "Brief purpose/context so the agent understands the goal (5-10 words)"
                            },
                            "name": {
                                "type": "string",
                                "description": "Optional name for this subtask (for identification in results)"
                            }
                        },
                        "required": ["agent", "task", "purpose"]
                    }
                }
            },
            "required": ["subtasks"]
        }

    async def execute(
        self,
        repository_id: str,
        subtasks: list[dict],
        **kwargs,
    ) -> str:
        """Execute delegate_multiple tool.

        Note: This tool doesn't actually execute the subtasks directly.
        Instead, it returns a special marker that the orchestrator detects
        to trigger parallel execution.

        Args:
            repository_id: Repository ID
            subtasks: List of subtask definitions

        Returns:
            Special marker that triggers parallel execution
        """
        import json

        if not subtasks:
            return "Error: No subtasks provided"

        if len(subtasks) > 5:
            return f"Error: Too many subtasks (max 5, got {len(subtasks)})"

        # Validate subtasks against configured valid agents
        for i, st in enumerate(subtasks):
            agent = st.get("agent")
            task = st.get("task")

            if not agent:
                return f"Error: Subtask {i} missing 'agent' field"
            if not task:
                return f"Error: Subtask {i} missing 'task' field"
            if agent not in self._valid_agents:
                return f"Error: Unknown agent '{agent}' in subtask {i}. Valid: {sorted(self._valid_agents)}"

        # Return marker that orchestrator will detect
        # The actual parallel execution happens in CoordinatorOrchestrator
        marker = {
            "__parallel_tasks__": True,
            "count": len(subtasks),
            "subtasks": subtasks,
        }

        logger.info(f"DelegateMultipleTool: Queued {len(subtasks)} parallel subtasks")
        return f"__PARALLEL_TASKS__:{json.dumps(marker)}"
