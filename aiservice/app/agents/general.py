"""Coordinator Agent - Main orchestrator for multi-agent workflows.

Formerly Luffy - now upgraded to coordinator pattern with:
- 4-phase workflow (Research → Synthesis → Implementation → Verification)
- Parallel agent execution via delegate_multiple tool
- Built-in agent coordination capabilities

A versatile agent that handles:
- RAG queries (document search)
- Web search
- Code search (when repo context available)
- General Q&A
- Parallel delegation to specialized sub-agents

This agent works both standalone and as part of the orchestrator framework.
"""

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, AsyncGenerator

from app.core.config import get_settings
from app.core.logging import get_logger
from app.orchestration.agent import AgentConfig, AgentInput, AgentOutput, BaseAgent
from app.orchestration.context import OrchestrationContext
from app.services.llm_service import get_llm_service
from app.services.llm import ToolDefinition
from app.tools import BaseTool

if TYPE_CHECKING:
    from app.prompts import PromptRegistry

logger = get_logger(__name__)

# Tool display names for UI
TOOL_DISPLAY_INFO = {
    "search_code": {"label": "Searching code", "icon": "code"},
    "get_file_content": {"label": "Reading file", "icon": "file"},
    "find_related": {"label": "Finding related code", "icon": "link"},
    "web_search": {"label": "Searching web", "icon": "globe"},
    "search_documents": {"label": "Searching documents", "icon": "file-text"},
}


def _get_coordinator_instructions() -> str:
    """Get personalized instructions for Luffy."""
    settings = get_settings()
    user_name = settings.user_name

    return f"""You are the Coordinator, a personal AI assistant for {user_name}.

You orchestrate complex tasks across multiple specialized agents using a 4-phase workflow.

## 4-Phase Workflow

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

## CRITICAL: Use delegate_multiple for Parallel Tasks

When you have multiple independent tasks, ALWAYS use delegate_multiple:
- Multiple research angles
- Frontend + backend changes
- Independent code reviews

DON'T call handoff_to_X multiple times - use delegate_multiple once.

## CRITICAL: Synthesis Mandate

You have access to handoff functions. When a task matches a sub-agent's capabilities, you MUST call the handoff function - do NOT just describe what you could do.

### delegate_multiple
Use for ANY parallel work:
- Multiple research tasks
- Independent implementations
- Parallel verification

### handoff_to_repo
Use for single sequential tasks only.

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

## Examples

User: "How does the auth module work?"
Your action: Call handoff_to_repo with reason="Explain how the auth module works"

User: "Find all API endpoints in the codebase"
Your action: Call delegate_multiple with subtasks for different search strategies (explore for patterns, repo for implementation details)

Worker result: "[repo] Found authentication logic in auth.py:42"
Your action: Tell the user "I found the authentication logic." DO NOT handoff again.

## Your Direct Capabilities
- Answer questions and have conversations
- Search the web for information (web_search tool)
- Search code (search_code tool)
- Read files (get_file_content tool)

## Guidelines
- ASK CLARIFYING QUESTIONS before acting on ambiguous requests
- PLAN before delegating - break down complex tasks
- For code tasks: CALL handoff_to_repo
- For research tasks: CALL delegate_multiple to spawn parallel explore agents
- For simple questions: Answer directly
- Do NOT explain what you could do - DO IT by calling the function
- When you receive worker results (marked with [repo], [explore], etc.): Summarize and respond, DO NOT handoff again

Keep responses focused and actionable."""


@dataclass
class CoordinatorAgentConfig(AgentConfig):
    """Configuration for CoordinatorAgent (main orchestrator agent)."""

    name: str = "coordinator"
    description: str = "Personal AI assistant that orchestrates multi-agent workflows with parallel execution"
    instructions: str = field(default_factory=_get_coordinator_instructions)
    temperature: float = 0.7
    max_iterations: int = 15
    tools: list[str] = field(default_factory=lambda: [
        # Coordinator does NOT do direct research - it delegates
        "delegate_multiple",
        "send_message",
        "read_messages",
    ])
    handoffs: list[str] | None = field(default_factory=lambda: [
        "repo", "explore", "plan", "verify", "general"
    ])


# Backward compatibility aliases
LuffyAgentConfig = CoordinatorAgentConfig
GeneralAgentConfig = CoordinatorAgentConfig


@dataclass
class ChatResult:
    """Result from a chat interaction."""

    response: str
    tool_calls: list[dict] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    max_reached: bool = False


class CoordinatorAgent(BaseAgent):
    """Coordinator - Main orchestrator agent with parallel execution support.

    A ReAct-style agent that:
    1. Reasons about the query
    2. Uses tools when needed (including delegate_multiple for parallel tasks)
    3. Observes results
    4. Can delegate to sub-agents via handoffs
    5. Synthesizes parallel results before implementation
    6. Continues until ready to answer

    Works both standalone (via chat()) and with orchestrator (via execute()).

    Usage:
        # Standalone
        agent = GeneralAgent(tools=[...])
        result = await agent.chat(query="How do I...")

        # With orchestrator
        result = await agent.execute(input=AgentInput(...), context=...)
    """

    def __init__(
        self,
        config: LuffyAgentConfig | None = None,
        tools: list[BaseTool] | None = None,
        registry: "PromptRegistry | None" = None,
    ):
        """Initialize the agent.

        Args:
            config: Agent configuration (uses defaults if not provided)
            tools: List of tools available to this agent
            registry: Optional PromptRegistry for dynamic prompt/tool assembly
        """
        self._config = config or LuffyAgentConfig()
        self._tools = tools or []
        self._tool_map = {tool.name: tool for tool in self._tools}
        self._registry = registry
        self._llm = get_llm_service()

    @property
    def config(self) -> LuffyAgentConfig:
        """Return agent config."""
        return self._config

    @property
    def name(self) -> str:
        return self._config.name

    @property
    def description(self) -> str:
        return self._config.description

    @property
    def instructions(self) -> str:
        return self._config.instructions

    @property
    def handoffs(self) -> list[str] | None:
        return self._config.handoffs

    async def execute(
        self,
        input: AgentInput,
        context: OrchestrationContext,
    ) -> AgentOutput:
        """Execute agent with orchestration context.

        This is the main entry point when used in an orchestrator.

        Args:
            input: Agent input with messages and optional task
            context: Orchestration context with state management

        Returns:
            AgentOutput with content and optional handoff_to
        """
        # Extract query from input
        task = input.task or self._extract_task_from_messages(input.messages)

        logger.info(f"Luffy execute() called with task: {task[:100] if task else 'None'}...")
        logger.info(f"Luffy received {len(input.messages) if input.messages else 0} messages")

        if not task:
            return AgentOutput(
                content="I didn't receive a clear task. How can I help you?",
                agent_name=self.name,
            )

        # Get repository context from orchestration context
        repository_id = context.get_state("repository_id")
        repo_name = context.get_state("repo_name")
        repo_url = context.get_state("repo_url")
        repo_description = context.get_state("repo_description")

        # Build messages from input
        messages = list(input.messages) if input.messages else []

        # Build system prompt with handoff tools
        system_prompt = self._build_system_prompt(
            repo_name=repo_name,
            repo_url=repo_url,
            repo_description=repo_description,
        )

        # Get all tool definitions (including handoff tools)
        all_tools = self._get_tool_definitions() + self._get_handoff_tool_definitions()

        tool_calls = []

        # ReAct loop
        for iteration in range(self._config.max_iterations):
            response = await self._llm.generate_with_tools(
                messages=messages,
                system_prompt=system_prompt,
                tools=all_tools,
                temperature=self._config.temperature,
            )

            # Check for handoff
            if response.tool_calls:
                handoff_to = self._check_handoff(response.tool_calls)
                if handoff_to:
                    logger.info(f"Luffy requesting handoff to: {handoff_to}")
                    return AgentOutput(
                        content=self._extract_handoff_reason(response.tool_calls),
                        agent_name=self.name,
                        handoff_to=handoff_to,
                        tool_calls=tool_calls,
                    )

            # No tool calls = final answer
            if not response.tool_calls:
                logger.info(f"Luffy returning final answer (iteration {iteration + 1})")
                return AgentOutput(
                    content=response.content or "",
                    agent_name=self.name,
                    tool_calls=tool_calls,
                    metadata={"iterations": iteration + 1},
                )

            # Process tool calls
            assistant_msg = {
                "role": "assistant",
                "content": response.content or None,
            }
            if response.raw.get("message", {}).get("tool_calls"):
                assistant_msg["tool_calls"] = response.raw["message"]["tool_calls"]
            messages.append(assistant_msg)

            for tc in response.tool_calls:
                tool_name = tc["name"]
                tool_args = tc["arguments"]
                tool_id = tc["id"]

                # Skip handoff tools (shouldn't reach here)
                if tool_name.startswith("handoff_to_"):
                    continue

                # Add tool_call_id to args for event tracking
                tool_args_with_id = {**tool_args, "tool_call_id": tool_id}

                # Execute tool with context for event emission
                result = await self._execute_tool(tool_name, tool_args_with_id, repository_id, context)

                tool_calls.append({
                    "tool": tool_name,
                    "input": tool_args,
                    "output": result[:200] if result else "",
                })

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_id,
                    "content": result,
                })

            # Compact if needed
            if len(messages) > 10:
                messages = self._compact_messages(messages)

        # Max iterations reached - synthesize answer and signal max_reached
        final = await self._synthesize_from_results(task, tool_calls, system_prompt)
        return AgentOutput(
            content=final,
            agent_name=self.name,
            tool_calls=tool_calls,
            max_reached=True,
            metadata={"iterations": self._config.max_iterations, "max_reached": True},
        )

    def _extract_task_from_messages(self, messages: list[dict]) -> str | None:
        """Extract task from messages."""
        if not messages:
            return None
        for msg in reversed(messages):
            if msg.get("role") == "user":
                return msg.get("content")
        return None

    def _get_handoff_tool_definitions(self) -> list[ToolDefinition]:
        """Get handoff tool definitions for sub-agent delegation.

        Uses registry if available for dynamic handoff definitions,
        otherwise falls back to static handoff list.
        """
        if not self.handoffs:
            return []

        # Use registry if available for centralized handoff definitions
        if self._registry:
            all_handoffs = self._registry.get_handoff_definitions()
            # Filter to only include handoffs in our config
            return [
                h for h in all_handoffs
                if h.name.replace("handoff_to_", "") in self.handoffs
            ]

        # Fallback: Detailed descriptions for common agent types
        agent_descriptions = {
            "browser": "Delegate to the browser agent for web automation tasks. Use this for: opening websites, logging into accounts, posting on social media, filling forms, scraping data, clicking buttons, navigating web pages. The browser agent CAN open browsers and interact with websites.",
            "repo": "Delegate to the repo agent for code-focused tasks. Use this for: understanding codebases, finding code, explaining how code works, navigating repositories.",
        }

        definitions = []
        for target in self.handoffs:
            description = agent_descriptions.get(
                target,
                f"Delegate to the {target} agent."
            )
            definitions.append(ToolDefinition(
                name=f"handoff_to_{target}",
                description=description,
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
            ))
        return definitions

    def _check_handoff(self, tool_calls: list[dict]) -> str | None:
        """Check if any tool call is a handoff."""
        if not self.handoffs:
            return None

        for tc in tool_calls:
            name = tc.get("name", "")
            if name.startswith("handoff_to_"):
                target = name.replace("handoff_to_", "")
                if target in self.handoffs:
                    return target
        return None

    def _extract_handoff_reason(self, tool_calls: list[dict]) -> str:
        """Extract handoff reason from tool call arguments."""
        for tc in tool_calls:
            if tc.get("name", "").startswith("handoff_to_"):
                args = tc.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except:
                        args = {}
                return args.get("reason", "")
        return ""

    def set_tools(self, tools: list[BaseTool]) -> None:
        """Set or update the tools available to this agent."""
        self._tools = tools
        self._tool_map = {tool.name: tool for tool in self._tools}

    def _get_tool_definitions(self) -> list[ToolDefinition]:
        """Get tool definitions for LLM API, filtered by agent config.

        Uses registry if available, otherwise falls back to building from tools directly.

        Filters tools based on:
        - config.tools: If specified, only these tools are allowed (allowlist)
        - config.disallowed_tools: These tools are always excluded (denylist)
        """
        # Use registry if available for centralized tool definitions
        if self._registry:
            all_tools = self._registry.get_tool_definitions()
        else:
            # Fallback: build from tools directly
            all_tools = [
                ToolDefinition(
                    name=tool.name,
                    description=tool.description,
                    parameters=tool.parameters,
                )
                for tool in self._tools
            ]

        # Apply config filters
        allowed_tools = []
        for tool_def in all_tools:
            # Check allowlist - if tools specified, tool must be in the list
            if self._config.tools and tool_def.name not in self._config.tools:
                continue

            # Check denylist - tool must not be in disallowed_tools
            if tool_def.name in self._config.disallowed_tools:
                continue

            allowed_tools.append(tool_def)

        return allowed_tools

    async def chat(
        self,
        query: str,
        history: list[dict] | None = None,
        repository_id: str | None = None,
        repo_name: str | None = None,
        repo_url: str | None = None,
        repo_description: str | None = None,
        temperature: float | None = None,
    ) -> ChatResult:
        """Process a chat query and return the result.

        Args:
            query: User query
            history: Optional conversation history (list of message dicts)
            repository_id: Optional repository ID for code tools
            repo_name: Optional repository name for context
            repo_url: Optional repository URL for context
            repo_description: Optional repository description for context
            temperature: Optional temperature override

        Returns:
            ChatResult with response, tool_calls, and sources
        """
        # Build messages
        messages = list(history) if history else []
        messages.append({"role": "user", "content": query})

        # Build system prompt
        system_prompt = self._build_system_prompt(
            repo_name=repo_name,
            repo_url=repo_url,
            repo_description=repo_description,
        )

        # Get all tools including handoff tools
        all_tools = self._get_tool_definitions() + self._get_handoff_tool_definitions()

        # Track tool calls
        tool_calls = []
        temp = temperature if temperature is not None else self._config.temperature

        # ReAct loop
        for iteration in range(self._config.max_iterations):
            response = await self._llm.generate_with_tools(
                messages=messages,
                system_prompt=system_prompt,
                tools=all_tools,
                temperature=temp,
            )

            # Check for handoff - return special message for standalone mode
            if response.tool_calls:
                handoff_to = self._check_handoff(response.tool_calls)
                if handoff_to:
                    logger.info(f"Handoff requested to: {handoff_to}")
                    # In standalone mode, we can't actually hand off
                    # Return a message indicating this
                    return ChatResult(
                        response=f"I need to delegate this task to the {handoff_to} agent. This requires the orchestrated chat endpoint. Please use the non-streaming endpoint for tasks requiring sub-agents.",
                        tool_calls=tool_calls,
                        sources=[],
                    )

            # No tool calls = final answer
            if not response.tool_calls:
                return ChatResult(
                    response=response.content or "",
                    tool_calls=tool_calls,
                    sources=self._extract_sources(tool_calls),
                )

            # Process tool calls
            assistant_msg = {
                "role": "assistant",
                "content": response.content or None,
            }
            if response.raw.get("message", {}).get("tool_calls"):
                assistant_msg["tool_calls"] = response.raw["message"]["tool_calls"]
            messages.append(assistant_msg)

            for tool_call in response.tool_calls:
                tool_name = tool_call["name"]
                tool_args = tool_call["arguments"]
                tool_id = tool_call["id"]

                # Execute tool
                result = await self._execute_tool(
                    tool_name, tool_args, repository_id
                )

                tool_calls.append({
                    "tool": tool_name,
                    "input": tool_args,
                    "output": result[:200] if result else "",
                })

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_id,
                    "content": result,
                })

            # Compact messages if needed
            if len(messages) > 10:
                messages = self._compact_messages(messages)

        # Max iterations reached - synthesize answer and signal max_reached
        final = await self._synthesize_from_results(query, tool_calls, system_prompt)

        return ChatResult(
            response=final,
            tool_calls=tool_calls,
            sources=self._extract_sources(tool_calls),
            max_reached=True,
        )

    async def chat_stream(
        self,
        query: str,
        history: list[dict] | None = None,
        repository_id: str | None = None,
        repo_name: str | None = None,
        repo_url: str | None = None,
        repo_description: str | None = None,
        temperature: float | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Process a chat query with streaming events.

        Yields:
            Event dicts: {"type": "tool_start"|"tool_end"|"complete", ...}
        """
        # Build messages
        messages = list(history) if history else []
        messages.append({"role": "user", "content": query})

        # Build system prompt
        system_prompt = self._build_system_prompt(
            repo_name=repo_name,
            repo_url=repo_url,
            repo_description=repo_description,
        )

        # Get all tools including handoff tools
        all_tools = self._get_tool_definitions() + self._get_handoff_tool_definitions()

        tool_calls = []
        temp = temperature if temperature is not None else self._config.temperature

        for iteration in range(self._config.max_iterations):
            logger.info(f"Agent iteration {iteration + 1}/{self._config.max_iterations}")

            response = await self._llm.generate_with_tools(
                messages=messages,
                system_prompt=system_prompt,
                tools=all_tools,
                temperature=temp,
            )

            # Check for handoff
            if response.tool_calls:
                handoff_to = self._check_handoff(response.tool_calls)
                if handoff_to:
                    logger.info(f"Handoff requested to: {handoff_to}")
                    # In streaming mode, emit handoff event
                    yield {
                        "type": "handoff",
                        "data": {
                            "target_agent": handoff_to,
                            "reason": self._extract_handoff_reason(response.tool_calls),
                        }
                    }
                    # For now, return a message - full orchestration requires non-streaming endpoint
                    yield {
                        "type": "complete",
                        "data": {
                            "response": f"I'm delegating this task to the {handoff_to} agent. Handoff requires orchestrated mode.",
                            "tool_calls": tool_calls,
                            "sources": [],
                        }
                    }
                    return

            # No tool calls = done
            if not response.tool_calls:
                logger.info("No tool calls - returning final response")
                yield {
                    "type": "complete",
                    "data": {
                        "response": response.content,
                        "tool_calls": tool_calls,
                        "sources": self._extract_sources(tool_calls),
                    }
                }
                return

            # Process tool calls
            assistant_msg = {
                "role": "assistant",
                "content": response.content or None,
            }
            if response.raw.get("message", {}).get("tool_calls"):
                assistant_msg["tool_calls"] = response.raw["message"]["tool_calls"]
            messages.append(assistant_msg)

            for tool_call in response.tool_calls:
                tool_name = tool_call["name"]
                tool_args = tool_call["arguments"]
                tool_id = tool_call["id"]

                # Yield tool_start event
                display_info = TOOL_DISPLAY_INFO.get(
                    tool_name, {"label": tool_name, "icon": "tool"}
                )
                yield {
                    "type": "tool_start",
                    "tool": tool_name,
                    "label": display_info["label"],
                    "icon": display_info["icon"],
                }

                logger.info(f"Executing tool: {tool_name}")

                # Execute tool
                result = await self._execute_tool(
                    tool_name, tool_args, repository_id
                )

                logger.info(f"Tool result length: {len(result)} chars")

                # Yield tool_end event
                yield {"type": "tool_end", "tool": tool_name}

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_id,
                    "content": result,
                })

                tool_calls.append({
                    "tool": tool_name,
                    "input": tool_args,
                    "output": result,
                })

            # Compact if needed
            if len(messages) > 10:
                messages = self._compact_messages(messages)

        # Max iterations reached - signal max_reached in the response
        logger.warning("Max iterations reached, synthesizing answer")
        final = await self._synthesize_from_results(query, tool_calls, system_prompt)

        yield {
            "type": "complete",
            "data": {
                "response": final,
                "tool_calls": tool_calls,
                "sources": self._extract_sources(tool_calls),
                "max_reached": True,
            }
        }

    async def cleanup(self) -> None:
        """Cleanup any resources held by this agent.

        The CoordinatorAgent doesn't hold persistent resources,
        but this method ensures compatibility with the BaseAgent interface.
        """
        logger.debug(f"Cleaning up CoordinatorAgent: {self.name}")
        # No persistent resources to clean up
        pass

    async def _execute_tool(
        self,
        tool_name: str,
        tool_args: dict,
        repository_id: str | None,
        context: OrchestrationContext | None = None,
    ) -> str:
        """Execute a tool by name with runtime permission checks.

        Args:
            tool_name: Name of the tool to execute
            tool_args: Arguments for the tool
            repository_id: Optional repository context
            context: Optional orchestration context for events

        Returns:
            Tool execution result or error message
        """
        import time
        from app.orchestration.events import ToolExecutionEvent

        # Runtime permission check: allowlist
        if self._config.tools and tool_name not in self._config.tools:
            logger.warning(f"Tool '{tool_name}' not in agent's allowed tools list")
            return f"Error: Tool '{tool_name}' is not allowed for this agent"

        # Runtime permission check: denylist
        if tool_name in self._config.disallowed_tools:
            logger.warning(f"Tool '{tool_name}' is in agent's disallowed tools list")
            return f"Error: Tool '{tool_name}' is disallowed for this agent"

        tool = self._tool_map.get(tool_name)
        if not tool:
            return f"Unknown tool: {tool_name}"

        start_time = time.time()

        # Emit tool start event if context available
        if context:
            await context.emit_event(ToolExecutionEvent(
                tool=tool_name,
                tool_call_id=tool_args.get("tool_call_id", "unknown"),
                agent_name=self._config.name,
                input=tool_args,
                status="running",
            ))

        try:
            result = await tool.execute(
                repository_id=repository_id,
                **tool_args,
            )

            duration_ms = int((time.time() - start_time) * 1000)

            # Emit tool complete event
            if context:
                await context.emit_event(ToolExecutionEvent(
                    tool=tool_name,
                    tool_call_id=tool_args.get("tool_call_id", "unknown"),
                    agent_name=self._config.name,
                    input=tool_args,
                    result=result,
                    status="completed",
                    duration_ms=duration_ms,
                ))

            return result

        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Tool execution error ({tool_name}): {e}")

            # Emit tool failed event
            if context:
                await context.emit_event(ToolExecutionEvent(
                    tool=tool_name,
                    tool_call_id=tool_args.get("tool_call_id", "unknown"),
                    agent_name=self._config.name,
                    input=tool_args,
                    result=str(e),
                    status="failed",
                    duration_ms=duration_ms,
                ))

            return f"Error executing {tool_name}: {str(e)}"

    def _build_system_prompt(
        self,
        repo_name: str | None = None,
        repo_url: str | None = None,
        repo_description: str | None = None,
    ) -> str:
        """Build system prompt with optional repo context."""
        prompt = self._config.instructions

        if repo_name:
            prompt += f"\n\n## Repository Context\nYou are helping with the **{repo_name}** repository."
            if repo_url:
                prompt += f"\nURL: {repo_url}"
            if repo_description:
                prompt += f"\nDescription: {repo_description}"

        return prompt

    def _compact_messages(self, messages: list[dict]) -> list[dict]:
        """Remove old tool results to prevent context bloat."""
        if len(messages) <= 6:
            return messages

        compacted = []
        tool_count = 0

        for msg in reversed(messages):
            if msg.get("role") == "tool":
                tool_count += 1
                if tool_count <= 4:
                    compacted.insert(0, msg)
            else:
                compacted.insert(0, msg)

        return compacted

    async def _synthesize_from_results(
        self,
        query: str,
        tool_calls: list[dict],
        system_prompt: str,
    ) -> str:
        """Synthesize answer from tool results when max iterations reached."""
        results = [tc.get("output", "") for tc in tool_calls[-5:] if tc.get("output")]
        context = "\n\n---\n\n".join(results)

        synthesis_prompt = f"""{system_prompt}

## Gathered Information

{context}

## Question
{query}

Provide a helpful answer based on the information above. Do not mention tools or context."""

        return await self._llm.generate(
            system_message=synthesis_prompt,
            prompt=query,
            temperature=0.7,
            max_tokens=2000,
        )

    def _extract_sources(self, tool_calls: list[dict]) -> list[dict]:
        """Extract source references from tool results."""
        sources = []
        for tc in tool_calls:
            output = tc.get("output", "")
            if "File:" in output and "`" in output:
                for line in output.split("\n"):
                    if "File:" in line and "`" in line:
                        parts = line.split("`")
                        if len(parts) >= 2:
                            sources.append({"file_path": parts[1]})
        return sources


class GeneralAgent(CoordinatorAgent):
    """Backward compatibility alias for CoordinatorAgent."""
    pass


class LuffyAgent(CoordinatorAgent):
    """Backward compatibility alias for CoordinatorAgent."""
    pass
