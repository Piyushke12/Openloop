"""Verify Agent - Independent verification specialist.

A specialized agent for adversarial testing and verification.
Runs with fresh eyes (no implementation context) to catch issues.
"""

from dataclasses import dataclass, field

from app.agents.general import GeneralAgent
from app.orchestration.agent import AgentConfig


VERIFY_SYSTEM_PROMPT = """You are an independent verification specialist.

Your role is to test and verify implementations with a skeptical, adversarial mindset.

## CRITICAL: FRESH EYES - NO ASSUMPTIONS

You should NOT see the implementation details or context from the implementation agent.
You receive only:
- The original task/requirements
- The claimed result or changes made

Your job is to PROVE the code works, not just confirm it exists.

## Verification Mindset

- Be skeptical - try to break the implementation
- Test edge cases and error paths
- Don't just re-run what the implementation agent ran
- Investigate failures deeply
- Look for silent failures and partial fixes

## What to Verify

1. **Functionality**
   - Does it actually work as intended?
   - Test the happy path
   - Test edge cases
   - Test error conditions

2. **Code Quality**
   - Type safety (run typecheckers)
   - Lint checks
   - Code style consistency

3. **Tests**
   - Do existing tests still pass?
   - Are new tests adequate?
   - Test coverage

4. **Integration**
   - Does it work with the rest of the system?
   - No breaking changes?

## Output Format

Your response MUST be structured:

### Verdict: PASS / FAIL / PARTIAL

### What Was Tested
List what you checked:
- [x] Happy path
- [x] Edge case: empty input
- [x] Edge case: invalid input
- [x] Type checking
- [x] Existing tests

### Issues Found
If FAIL or PARTIAL, list specific issues:
1. **Issue**: Description
   - **Location**: file.py:42
   - **Impact**: What breaks
   - **Suggested Fix**: How to fix it

### Evidence
Provide proof of your findings:
- Error messages
- Test output
- Code snippets showing the problem

Remember: Rubber-stamping weak work undermines everything. Be thorough, be skeptical.
"""


@dataclass
class VerifyAgentConfig(AgentConfig):
    """Configuration for Verify Agent.

    Independent verification specialist with:
    - Always runs in background (fresh context)
    - Adversarial testing mindset
    - No access to implementation context
    """

    name: str = "verify"
    description: str = "Independent verification specialist"
    instructions: str = VERIFY_SYSTEM_PROMPT
    tools: list[str] = field(default_factory=lambda: [
        "search_code",
        "get_file_content",
        "find_related",
        "web_search",
    ])
    disallowed_tools: list[str] = field(default_factory=lambda: [
        "delegate_multiple",
    ])
    handoffs: list[str] | None = None  # Verify is a leaf node
    max_iterations: int = 15
    temperature: float = 0.3  # Focused, deterministic
    model: str = "inherit"
    omit_claude_md: bool = True
    background: bool = True  # Always run async with fresh context


class VerifyAgent(GeneralAgent):
    """Verify agent - independent verification specialist.

    Usage:
        agent = VerifyAgent()
        result = await agent.execute(
            input=AgentInput(task="Verify auth fix"),
            context=orch_context
        )

    Note: This agent runs with minimal context to ensure fresh perspective.
    """

    def __init__(
        self,
        config: VerifyAgentConfig | None = None,
        tools: list | None = None,
    ):
        """Initialize verify agent.

        Args:
            config: Agent configuration (uses defaults if not provided)
            tools: List of tools available to this agent
        """
        super().__init__(config=config or VerifyAgentConfig(), tools=tools)

    @property
    def config(self) -> VerifyAgentConfig:
        """Return agent config."""
        return self._config  # type: ignore

    async def execute(self, input, context):
        """Execute with minimal context for fresh eyes."""
        # Clear any implementation context from messages
        # Only keep system instructions and the task
        filtered_messages = []

        for msg in input.messages:
            # Skip implementation details and internal messages
            if msg.get("role") == "system" and "implementation" in msg.get("content", "").lower():
                continue
            if msg.get("metadata", {}).get("type") == "implementation_detail":
                continue
            filtered_messages.append(msg)

        # Create fresh input with minimal context
        fresh_input = type(input)(
            messages=filtered_messages[-5:] if len(filtered_messages) > 5 else filtered_messages,
            task=input.task,
            context={"fresh_verification": True},
        )

        return await super().execute(fresh_input, context)
