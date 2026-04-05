"""Agent implementations for different use cases.

Main Agent (Coordinator):
- CoordinatorAgent: Personal AI assistant that coordinates tasks and delegates to sub-agents

Worker Agents (for orchestration):
- BrowserAgent: For browser automation, web research, social media
- RepoAgent: For code-focused tasks
- ExploreAgent: Fast read-only codebase search specialist
- PlanAgent: Software architect for implementation planning
- VerifyAgent: Independent verification specialist

Aliases:
- GeneralAgent = CoordinatorAgent (backward compatibility)
- LuffyAgent = CoordinatorAgent (backward compatibility)
"""

from app.agents.general import (
    CoordinatorAgent,
    CoordinatorAgentConfig,
    GeneralAgent,
    GeneralAgentConfig,
    LuffyAgent,
    LuffyAgentConfig,
    ChatResult,
)
from app.agents.repo import RepoAgent, RepoAgentConfig
from app.agents.browser import BrowserAgent, BrowserAgentConfig
from app.agents.explore import ExploreAgent, ExploreAgentConfig
from app.agents.plan import PlanAgent, PlanAgentConfig
from app.agents.verify import VerifyAgent, VerifyAgentConfig
from app.agents.general_purpose import GeneralPurposeAgent, GeneralPurposeAgentConfig

__all__ = [
    # Main coordinator agent
    "CoordinatorAgent",
    "CoordinatorAgentConfig",
    # Backward compatibility
    "GeneralAgent",
    "GeneralAgentConfig",
    "LuffyAgent",
    "LuffyAgentConfig",
    "ChatResult",
    # Worker agents
    "BrowserAgent",
    "BrowserAgentConfig",
    "RepoAgent",
    "RepoAgentConfig",
    # Built-in specialized agents
    "ExploreAgent",
    "ExploreAgentConfig",
    "PlanAgent",
    "PlanAgentConfig",
    "VerifyAgent",
    "VerifyAgentConfig",
    # General purpose worker
    "GeneralPurposeAgent",
    "GeneralPurposeAgentConfig",
]
