"""Worker agents for Tasks feature.

Specialized agents that can be orchestrated by SupervisorOrchestrator:
- ResearchAgent: Web search, news APIs, information gathering
- ContentAgent: Writing, formatting, content creation
- CodeAgent: Code-related tasks (extends RepoAgent)
- PublisherAgent: Social media and external service publishing
"""

from app.agents.workers.research import ResearchAgent, ResearchAgentConfig
from app.agents.workers.content import ContentAgent, ContentAgentConfig
from app.agents.workers.code import CodeAgent, CodeAgentConfig
from app.agents.workers.publisher import PublisherAgent, PublisherAgentConfig

__all__ = [
    "ResearchAgent",
    "ResearchAgentConfig",
    "ContentAgent",
    "ContentAgentConfig",
    "CodeAgent",
    "CodeAgentConfig",
    "PublisherAgent",
    "PublisherAgentConfig",
]
