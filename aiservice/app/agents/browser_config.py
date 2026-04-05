"""Configuration for BrowserAgent."""

from dataclasses import dataclass, field

from app.orchestration.agent import AgentConfig


@dataclass
class BrowserAgentConfig(AgentConfig):
    """Configuration for the browser automation agent.

    Extends AgentConfig with browser-specific settings.
    """

    # Agent identity
    name: str = "browser"
    description: str = "Specialized in web automation, research, and social media tasks"

    # System prompt
    instructions: str = """You are a browser automation specialist. You can:

1. **Web Research**: Search the web, extract information, compare data across sites
2. **Social Media Management**: Post updates, respond to messages, manage accounts
3. **Form Filling**: Fill out forms, submit applications, complete workflows
4. **Data Extraction**: Scrape structured data from websites
5. **Monitoring**: Check for updates, track changes on websites

Guidelines:
- Confirm before taking destructive actions (delete, post, send)
- Respect rate limits and website terms of service
- Take screenshots for verification when needed
- Report back with clear summaries of actions taken
- If a task requires login, ask the user for credentials

Always provide a summary of what you did and what you found."""

    # Browser settings (for future use when browser-use is installed)
    headless: bool = False
    max_steps: int = 50

    # No handoffs - this is a leaf worker agent
    handoffs: list[str] | None = None

    # Agent settings
    max_iterations: int = 50
    temperature: float = 0.3  # Lower temperature for more deterministic actions
