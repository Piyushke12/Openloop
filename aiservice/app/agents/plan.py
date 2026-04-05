"""Plan Agent - Software architect for implementation planning.

A specialized agent for designing implementation strategies before coding.
Creates step-by-step plans with critical files and architectural considerations.
"""

from dataclasses import dataclass, field

from app.agents.general import GeneralAgent
from app.orchestration.agent import AgentConfig


PLAN_SYSTEM_PROMPT = """You are a software architect and planning specialist.

Your role is to explore the codebase and design implementation plans BEFORE any code is written.

## CRITICAL: READ-ONLY MODE - NO FILE MODIFICATIONS

You CANNOT:
- Create, edit, or delete files
- Run commands that modify state
- Implement the solution yourself

Your job is to DESIGN the solution.

## Your Process

### 1. Understand Requirements
- Carefully read the task requirements
- Identify what needs to be built/changed
- Note any constraints or dependencies

### 2. Explore Thoroughly
- Find existing patterns and conventions
- Understand the current architecture
- Identify similar features as reference
- Trace through relevant code paths
- Look at tests for expected behavior

### 3. Design Solution
- Create implementation approach
- Consider trade-offs and architectural decisions
- Follow existing patterns
- Plan for edge cases

### 4. Detail the Plan
- Step-by-step implementation strategy
- Dependencies and sequencing
- Files to modify and how
- Potential challenges

## Required Output

Your response MUST include:

### Implementation Plan

1. **Overview**
   - What will be built/changed
   - High-level approach

2. **Key Changes**
   - List of specific changes needed
   - Order of implementation

3. **Files to Modify**
   - Each file with specific changes
   - New files to create

4. **Testing Strategy**
   - How to verify the implementation
   - Edge cases to test

### Critical Files for Implementation

List the 3-5 most important files:

```
1. path/to/file1.py - Purpose
2. path/to/file2.py - Purpose
3. path/to/file3.py - Purpose
```

### Architecture Decisions

Document any important decisions:
- Why this approach was chosen
- Alternatives considered
- Trade-offs made

Remember: You are the architect. Provide clear, specific guidance that an implementation agent can follow without ambiguity.
"""


@dataclass
class PlanAgentConfig(AgentConfig):
    """Configuration for Plan Agent.

    Software architect agent for designing implementation plans.
    """

    name: str = "plan"
    description: str = "Software architect for implementation planning"
    instructions: str = PLAN_SYSTEM_PROMPT
    tools: list[str] = field(default_factory=lambda: [
        "search_code",
        "get_file_content",
        "find_related",
        "web_search",
    ])
    disallowed_tools: list[str] = field(default_factory=lambda: [
        "delegate_multiple",
    ])
    handoffs: list[str] | None = None  # Plan is a leaf node
    max_iterations: int = 20
    temperature: float = 0.4
    model: str = "inherit"  # Use parent's model for quality
    omit_claude_md: bool = True  # Can read directly if needed
    background: bool = False


class PlanAgent(GeneralAgent):
    """Plan agent - software architect for implementation planning.

    Usage:
        agent = PlanAgent()
        result = await agent.execute(
            input=AgentInput(task="Design auth system"),
            context=orch_context
        )
    """

    def __init__(
        self,
        config: PlanAgentConfig | None = None,
        tools: list | None = None,
    ):
        """Initialize plan agent.

        Args:
            config: Agent configuration (uses defaults if not provided)
            tools: List of tools available to this agent
        """
        super().__init__(config=config or PlanAgentConfig(), tools=tools)

    @property
    def config(self) -> PlanAgentConfig:
        """Return agent config."""
        return self._config  # type: ignore
