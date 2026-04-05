"""Agent Registry.

Central registry for managing agents and creating instances based on configuration.
Follows the same pattern as LLM provider registry.
"""

from typing import Type

from app.core.logging import get_logger
from app.orchestration.agent import AgentConfig, BaseAgent

logger = get_logger(__name__)


# Agent registry mapping
AGENTS: dict[str, Type[BaseAgent]] = {}


def get_agent(config: AgentConfig | str) -> BaseAgent:
    """Get an agent instance based on configuration.

    Args:
        config: Agent configuration or agent name string

    Returns:
        BaseAgent instance

    Raises:
        ValueError: If agent type is not recognized
    """
    # Handle string shorthand
    if isinstance(config, str):
        agent_class = AGENTS.get(config)
        if not agent_class:
            raise ValueError(
                f"Unknown agent: {config}. "
                f"Available: {list(AGENTS.keys())}"
            )
        # Create with default config
        default_config = AgentConfig(
            name=config,
            description=f"{config} agent",
            instructions="",
        )
        return agent_class(default_config)

    # Handle full config
    agent_class = AGENTS.get(config.name)
    if not agent_class:
        raise ValueError(
            f"Unknown agent: {config.name}. "
            f"Available: {list(AGENTS.keys())}"
        )

    logger.info(f"Creating agent: {config.name}")
    return agent_class(config)


def register_agent(name: str, agent_class: Type[BaseAgent]) -> None:
    """Register a new agent type.

    Args:
        name: Agent name
        agent_class: Agent class
    """
    AGENTS[name] = agent_class
    logger.info(f"Registered agent: {name}")


def register_agent_class(agent_class: Type[BaseAgent]) -> Type[BaseAgent]:
    """Decorator to register an agent class.

    Usage:
        @register_agent_class
        class MyAgent(BaseAgent):
            ...

    Args:
        agent_class: Agent class to register

    Returns:
        The same agent class (for decorator pattern)
    """
    # Use the class name as the agent name (can be overridden in config)
    name = agent_class.__name__.replace("Agent", "").lower()
    register_agent(name, agent_class)
    return agent_class


def list_agents() -> list[str]:
    """List all registered agent names.

    Returns:
        List of agent names
    """
    return list(AGENTS.keys())


def has_agent(name: str) -> bool:
    """Check if an agent is registered.

    Args:
        name: Agent name

    Returns:
        True if agent is registered
    """
    return name in AGENTS


def clear_registry() -> None:
    """Clear all registered agents.

    Useful for testing.
    """
    AGENTS.clear()
    logger.debug("Agent registry cleared")
