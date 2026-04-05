"""Coordinator Orchestrator.

Implements the 4-phase workflow with parallel execution:
1. Research - Parallel workers investigate different angles
2. Synthesis - Coordinator reads findings and crafts implementation specs
3. Implementation - Workers execute changes (can be parallel by file group)
4. Verification - Independent verify agents test results

Flow:
1. Coordinator receives user query
2. Coordinator analyzes and may spawn parallel research agents
3. Coordinator synthesizes findings into specific implementation specs
4. Coordinator spawns implementation workers
5. Coordinator spawns verification workers (fresh eyes)
6. Coordinator reports final results
"""

import asyncio
from dataclasses import dataclass
from typing import Any

from app.core.logging import LoggerMixin, get_logger
from app.orchestration.agent import AgentInput, AgentOutput, BaseAgent
from app.orchestration.context import OrchestrationContext
from app.orchestration.events import (
    AgentEndEvent,
    AgentStartEvent,
    ErrorEvent,
    HandoffEvent,
    SessionEndEvent,
    SessionStartEvent,
    ToolExecutionEvent,
)
from app.orchestration.orchestrators.base import BaseOrchestrator, OrchestrationInput, OrchestrationOutput
from app.persistence.models import SessionStatus

logger = get_logger(__name__)


@dataclass
class Subtask:
    """A subtask for parallel execution."""

    agent_type: str
    task: str
    purpose: str
    name: str | None = None


@dataclass
class ParallelResult:
    """Result from a parallel agent execution."""

    subtask: Subtask
    output: AgentOutput
    duration_ms: float
    success: bool
    error: str | None = None


class CoordinatorOrchestrator(BaseOrchestrator, LoggerMixin):
    """Coordinator pattern orchestrator with parallel execution.

    The coordinator is responsible for:
    - Analyzing user requests
    - Planning and decomposing into parallel subtasks
    - Synthesizing results from multiple agents
    - Delegating implementation to specialized workers
    - Verifying results with fresh eyes

    Unlike SupervisorOrchestrator which is sequential,
    CoordinatorOrchestrator runs independent agents in parallel.
    """

    def __init__(
        self,
        coordinator: BaseAgent,
        workers: dict[str, BaseAgent],
        max_turns: int = 20,
        max_parallel_agents: int = 5,
    ) -> None:
        """Initialize coordinator orchestrator.

        Args:
            coordinator: The main coordinator agent
            workers: Dictionary of worker agents (name -> agent)
            max_turns: Maximum turns before forcing completion
            max_parallel_agents: Maximum agents to run in parallel
        """
        super().__init__(name="coordinator", max_turns=max_turns)
        self.coordinator = coordinator
        self.workers = workers
        self.max_parallel_agents = max_parallel_agents

        # Track agent registry for name-based communication
        self._agent_registry: dict[str, BaseAgent] = {}
        self._running_agents: dict[str, asyncio.Task] = {}

    async def run(
        self,
        input: OrchestrationInput,
        context: OrchestrationContext,
    ) -> OrchestrationOutput:
        """Run coordinator orchestration with 4-phase workflow.

        Args:
            input: Orchestration input with query
            context: Orchestration context

        Returns:
            Orchestration output with final content
        """
        await context.initialize()
        context.orchestrator_type = "coordinator"

        # Add conversation history to context
        for msg in input.messages:
            await context.add_message(msg["role"], msg["content"])

        # Add current user message
        await context.add_message("user", input.query)

        # Emit session start
        await context.emit_event(SessionStartEvent(
            session_id=context.session_id,
            orchestrator_type="coordinator",
        ))

        total_turns = 0
        phase = "research"  # Start in research phase

        try:
            for turn in range(self.max_turns):
                total_turns = turn + 1
                self.logger.info(f"=== Turn {total_turns} | Phase: {phase} ===")

                # Run coordinator
                await context.emit_event(AgentStartEvent(
                    agent_name=self.coordinator.name,
                    task=input.query if turn == 0 else f"Continue in {phase} phase",
                ))

                coordinator_output = await self._run_coordinator(
                    context,
                    phase=phase,
                    task=input.query if turn == 0 else None,
                )

                await context.emit_event(AgentEndEvent(
                    agent_name=self.coordinator.name,
                    output=coordinator_output.content,
                    iterations=turn + 1,
                ))

                # Check for parallel subtask delegation
                if coordinator_output.tool_calls:
                    parallel_tasks = self._extract_parallel_tasks(coordinator_output.tool_calls)

                    if parallel_tasks:
                        self.logger.info(f"Executing {len(parallel_tasks)} parallel subtasks")

                        # Run parallel agents
                        results = await self._run_parallel_agents(
                            parallel_tasks,
                            context,
                        )

                        # Synthesize results
                        synthesis = await self._synthesize_results(
                            input.query,
                            results,
                            context,
                        )

                        # Add synthesized result to context
                        await context.add_message(
                            role="user",
                            content=f"[Synthesized Findings]\n{synthesis}",
                        )

                        # Transition to next phase
                        phase = self._next_phase(phase)
                        continue

                # Check for handoff to single worker
                if coordinator_output.handoff_to:
                    worker_name = coordinator_output.handoff_to

                    if worker_name not in self.workers:
                        self.logger.error(f"Unknown worker: {worker_name}")
                        await context.emit_event(ErrorEvent(
                            agent=self.coordinator.name,
                            error=f"Unknown worker: {worker_name}",
                            error_type="OrchestrationError",
                        ))
                        continue

                    # Run single worker
                    worker = self.workers[worker_name]
                    worker_output = await self._run_single_worker(
                        worker,
                        worker_name,
                        context,
                        coordinator_output.content,
                    )

                    # Add worker result
                    await context.add_message(
                        role="user",
                        content=f"[{worker_name}] {worker_output.content}",
                    )

                    # Check if we're done
                    if phase == "verification":
                        # Final answer after verification
                        final_output = await self._generate_final_answer(
                            input.query,
                            context,
                        )
                        return await self._complete_session(
                            context,
                            final_output,
                            total_turns,
                        )

                    phase = self._next_phase(phase)
                    continue

                # No handoff - coordinator has final answer
                if phase == "verification" or turn >= self.max_turns - 1:
                    return await self._complete_session(
                        context,
                        coordinator_output.content,
                        total_turns,
                    )

                # Continue to next phase
                phase = self._next_phase(phase)

            # Max turns exceeded
            return await self._complete_session(
                context,
                "Maximum turns exceeded. Task incomplete.",
                total_turns,
                max_turns_exceeded=True,
            )

        except Exception as e:
            self.logger.error(f"Error in coordinator orchestration: {e}")
            await context.emit_event(ErrorEvent(
                agent=context.current_agent or "coordinator",
                error=str(e),
                error_type=type(e).__name__,
            ))
            await context.fail_session(str(e))
            return OrchestrationOutput(
                content=f"An error occurred: {e}",
                session_id=context.session_id,
                total_turns=total_turns,
                metadata={"error": str(e)},
            )

    async def _run_coordinator(
        self,
        context: OrchestrationContext,
        phase: str,
        task: str | None = None,
    ) -> AgentOutput:
        """Run the coordinator agent.

        Args:
            context: Orchestration context
            phase: Current workflow phase
            task: Optional specific task

        Returns:
            Coordinator agent output
        """
        await context.set_current_agent(self.coordinator.name)

        # Build input with phase context
        messages = context.get_messages()

        phase_prompt = self._get_phase_prompt(phase)
        if phase_prompt:
            messages.append({
                "role": "system",
                "content": f"[Current Phase: {phase.upper()}]\n{phase_prompt}",
            })

        agent_input = AgentInput(
            messages=messages,
            task=task,
            context={"phase": phase, "available_workers": list(self.workers.keys())},
        )

        return await self.coordinator.execute(agent_input, context)

    async def _run_parallel_agents(
        self,
        subtasks: list[Subtask],
        parent_context: OrchestrationContext,
    ) -> list[ParallelResult]:
        """Execute multiple subtasks in parallel with lifecycle management.

        Args:
            subtasks: List of subtasks to execute
            parent_context: Parent orchestration context

        Returns:
            List of parallel execution results
        """
        # Limit parallel agents
        subtasks = subtasks[:self.max_parallel_agents]

        # Create forked contexts for each subtask
        forked_contexts = [parent_context.fork(st.name or f"task_{i}") for i, st in enumerate(subtasks)]

        # Create coroutines for each agent
        coroutines = []
        for subtask, forked_ctx in zip(subtasks, forked_contexts):
            coro = self._execute_subtask(subtask, forked_ctx)
            coroutines.append(coro)

        # Run all agents concurrently with timeout protection
        self.logger.info(f"Starting {len(coroutines)} parallel agents")
        try:
            # Add overall timeout for parallel execution (5 minutes per subtask)
            timeout_seconds = max(300, len(subtasks) * 60)
            results = await asyncio.wait_for(
                asyncio.gather(*coroutines, return_exceptions=True),
                timeout=timeout_seconds
            )
        except asyncio.TimeoutError:
            self.logger.error(f"Parallel agent execution timed out after {timeout_seconds}s")
            # Cancel any running tasks
            await self._cancel_running_agents()
            # Return error results for all subtasks
            return [
                ParallelResult(
                    subtask=st,
                    output=AgentOutput(content="", agent_name=st.agent_type),
                    duration_ms=timeout_seconds * 1000,
                    success=False,
                    error=f"Timeout: Agent execution exceeded {timeout_seconds}s",
                )
                for st in subtasks
            ]

        # Merge results back to parent
        for i, (subtask, forked_ctx, result) in enumerate(zip(subtasks, forked_contexts, results)):
            if isinstance(result, Exception):
                self.logger.error(f"Subtask {subtask.name or i} failed: {result}")
                parallel_result = ParallelResult(
                    subtask=subtask,
                    output=AgentOutput(content="", agent_name=subtask.agent_type),
                    duration_ms=0,
                    success=False,
                    error=str(result),
                )
            else:
                parallel_result = result
                # Merge successful branch back to parent
                await parent_context.merge_branch(forked_ctx)

            results[i] = parallel_result

        return results

    async def _execute_subtask(
        self,
        subtask: Subtask,
        context: OrchestrationContext,
    ) -> ParallelResult:
        """Execute a single subtask with proper lifecycle management.

        Args:
            subtask: Subtask definition
            context: Forked orchestration context

        Returns:
            Parallel execution result
        """
        import time

        start_time = time.time()
        worker = None
        task_id = f"{subtask.agent_type}_{id(subtask)}"

        try:
            # Get worker agent
            worker = self.workers.get(subtask.agent_type)
            if not worker:
                raise ValueError(f"Unknown worker type: {subtask.agent_type}")

            await context.emit_event(AgentStartEvent(
                agent_name=subtask.agent_type,
                task=subtask.task,
            ))

            # Initialize forked context
            await context.initialize()

            # Add task purpose to context
            await context.add_message(
                role="system",
                content=f"Purpose: {subtask.purpose}",
            )

            # Run worker
            agent_input = AgentInput(
                messages=context.get_messages(),
                task=subtask.task,
            )

            output = await worker.execute(agent_input, context)

            duration_ms = (time.time() - start_time) * 1000

            await context.emit_event(AgentEndEvent(
                agent_name=subtask.agent_type,
                output=output.content,
                duration_ms=duration_ms,
            ))

            return ParallelResult(
                subtask=subtask,
                output=output,
                duration_ms=duration_ms,
                success=True,
            )

        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            self.logger.error(f"Subtask execution failed: {e}")

            # Emit agent end event even on failure
            await context.emit_event(AgentEndEvent(
                agent_name=subtask.agent_type,
                output=f"Error: {str(e)}",
                duration_ms=duration_ms,
            ))

            return ParallelResult(
                subtask=subtask,
                output=AgentOutput(content="", agent_name=subtask.agent_type),
                duration_ms=duration_ms,
                success=False,
                error=str(e),
            )
        finally:
            # ALWAYS cleanup worker resources
            if worker:
                try:
                    await worker.cleanup()
                    self.logger.debug(f"Cleaned up worker: {subtask.agent_type}")
                except Exception as cleanup_error:
                    self.logger.warning(f"Worker cleanup error (non-critical): {cleanup_error}")

            # Remove from running agents tracking
            if task_id in self._running_agents:
                del self._running_agents[task_id]

    async def _cancel_running_agents(self) -> None:
        """Cancel all currently running agent tasks.

        Called on timeout or when orchestration needs to shut down.
        """
        if not self._running_agents:
            return

        self.logger.info(f"Cancelling {len(self._running_agents)} running agents")

        # Cancel all tracked tasks
        for task_id, task in list(self._running_agents.items()):
            if not task.done():
                task.cancel()
                self.logger.debug(f"Cancelled task: {task_id}")

        # Wait briefly for cancellations to complete
        if self._running_agents:
            pending = [t for t in self._running_agents.values() if not t.done()]
            if pending:
                try:
                    await asyncio.wait(pending, timeout=5.0)
                except asyncio.TimeoutError:
                    self.logger.warning("Some agent tasks did not cancel within timeout")

        # Clear the tracking dict
        self._running_agents.clear()

    async def _run_single_worker(
        self,
        worker: BaseAgent,
        worker_name: str,
        context: OrchestrationContext,
        task: str,
    ) -> AgentOutput:
        """Run a single worker agent with lifecycle management.

        Args:
            worker: Worker agent instance
            worker_name: Worker agent name
            context: Orchestration context
            task: Task description

        Returns:
            Worker agent output
        """
        await context.emit_event(HandoffEvent(
            from_agent=self.coordinator.name,
            to_agent=worker_name,
            reason=task[:200],
        ))

        await context.emit_event(AgentStartEvent(
            agent_name=worker_name,
            task=task,
        ))

        try:
            agent_input = AgentInput(
                messages=context.get_messages(),
                task=task,
            )

            output = await worker.execute(agent_input, context)

            await context.emit_event(AgentEndEvent(
                agent_name=worker_name,
                output=output.content,
            ))

            return output
        finally:
            # ALWAYS cleanup worker resources
            try:
                await worker.cleanup()
                self.logger.debug(f"Cleaned up single worker: {worker_name}")
            except Exception as cleanup_error:
                self.logger.warning(f"Single worker cleanup error (non-critical): {cleanup_error}")

    async def _synthesize_results(
        self,
        original_query: str,
        results: list[ParallelResult],
        context: OrchestrationContext,
    ) -> str:
        """Synthesize results from parallel agents.

        Args:
            original_query: Original user query
            results: List of parallel execution results
            context: Orchestration context

        Returns:
            Synthesized understanding
        """
        # Build synthesis prompt
        synthesis_input = f"""Original Query: {original_query}

Parallel Agent Results:

"""

        for i, result in enumerate(results, 1):
            synthesis_input += f"""
--- Agent {i}: {result.subtask.agent_type} ---
Purpose: {result.subtask.purpose}
Task: {result.subtask.task}
Success: {result.success}
Duration: {result.duration_ms:.0f}ms

Result:
{result.output.content if result.success else f"Error: {result.error}"}

"""

        synthesis_input += """
Your task:
1. Read and UNDERSTAND each agent's findings
2. Identify patterns, conflicts, and gaps between results
3. Create a SPECIFIC synthesis with file paths and actionable insights
4. NEVER say "based on the findings" - demonstrate YOUR understanding
5. If agents found different/conflicting information, reconcile it

Provide your synthesized understanding:"""

        # For now, return structured synthesis
        # In production, this would call an LLM
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]

        synthesis = f"""Synthesized findings from {len(successful)} successful agents ({len(failed)} failed):

"""

        for result in successful:
            synthesis += f"""
## {result.subtask.agent_type.upper()}: {result.subtask.purpose}
{result.output.content[:1000]}
"""

        if failed:
            synthesis += f"""

## Failed Agents:
"""
            for result in failed:
                synthesis += f"- {result.subtask.agent_type}: {result.error}\n"

        return synthesis

    def _extract_parallel_tasks(self, tool_calls: list[dict]) -> list[Subtask]:
        """Extract parallel subtasks from tool calls.

        Args:
            tool_calls: Tool calls from coordinator

        Returns:
            List of subtasks for parallel execution
        """
        subtasks = []
        import json

        self.logger.debug(f"Extracting parallel tasks from {len(tool_calls)} tool calls")

        for tc in tool_calls:
            # Handle both formats: {name, arguments} and {tool, input, output}
            tool_name = tc.get("name") or tc.get("tool", "")

            # Check for delegate_multiple tool
            if tool_name == "delegate_multiple":
                self.logger.debug("Found delegate_multiple tool call")

                # First try to extract from output (which contains the marker)
                output = tc.get("output", "")
                if isinstance(output, str) and "__PARALLEL_TASKS__:" in output:
                    try:
                        # Extract JSON after the marker
                        marker_json = output.split("__PARALLEL_TASKS__:", 1)[1]
                        marker_data = json.loads(marker_json)

                        subtask_list = marker_data.get("subtasks", [])
                        for st in subtask_list:
                            subtasks.append(Subtask(
                                agent_type=st.get("agent"),
                                task=st.get("task"),
                                purpose=st.get("purpose", ""),
                                name=st.get("name"),
                            ))
                        self.logger.info(f"Extracted {len(subtasks)} parallel subtasks from delegate_multiple marker")
                        continue
                    except Exception as e:
                        self.logger.error(f"Failed to parse parallel tasks marker: {e}")

                # Fallback: check input/arguments directly
                args = tc.get("input") or tc.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except:
                        args = {}

                subtask_list = args.get("subtasks", [])
                if subtask_list:
                    self.logger.info(f"Found {len(subtask_list)} subtasks in delegate_multiple arguments")
                    for st in subtask_list:
                        subtasks.append(Subtask(
                            agent_type=st.get("agent"),
                            task=st.get("task"),
                            purpose=st.get("purpose", ""),
                            name=st.get("name"),
                        ))

            # Check for individual handoffs that can be parallelized
            elif tool_name.startswith("handoff_to_"):
                agent_type = tool_name.replace("handoff_to_", "")
                args = tc.get("input") or tc.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except:
                        args = {}

                subtasks.append(Subtask(
                    agent_type=agent_type,
                    task=args.get("reason", ""),
                    purpose=args.get("context", ""),
                ))
                self.logger.info(f"Extracted handoff subtask for {agent_type}")

        if subtasks:
            self.logger.info(f"Total parallel subtasks to execute: {len(subtasks)}")
        return subtasks

    def _get_phase_prompt(self, phase: str) -> str:
        """Get system prompt for current phase.

        Args:
            phase: Current workflow phase

        Returns:
            Phase-specific prompt
        """
        prompts = {
            "research": """You are in the RESEARCH phase.
- Use delegate_multiple to spawn parallel agents for investigation
- Each agent should explore a different angle
- Do NOT implement changes yet - only gather information
- Available research agents: explore, repo, browser

After research, you will synthesize findings and move to implementation.""",

            "synthesis": """You are in the SYNTHESIS phase.
- Read and UNDERSTAND the research findings
- Identify specific file paths and line numbers
- Create a detailed implementation plan
- Demonstrate YOUR understanding - never delegate synthesis""",

            "implementation": """You are in the IMPLEMENTATION phase.
- Delegate to implementation workers with SPECIFIC specs
- Include exact file paths, line numbers, and changes
- Multiple workers can run in parallel on different files
- Available implementation agents: repo, browser""",

            "verification": """You are in the VERIFICATION phase.
- Spawn verification agents to test the implementation
- They should have fresh eyes (no implementation context)
- Verify: tests pass, typechecks, edge cases work
- Report PASS/FAIL with evidence""",
        }

        return prompts.get(phase, "")

    def _next_phase(self, current_phase: str) -> str:
        """Get next workflow phase.

        Args:
            current_phase: Current phase

        Returns:
            Next phase
        """
        phases = ["research", "synthesis", "implementation", "verification"]

        try:
            idx = phases.index(current_phase)
            if idx < len(phases) - 1:
                return phases[idx + 1]
            return "complete"
        except ValueError:
            return "research"

    async def _generate_final_answer(
        self,
        query: str,
        context: OrchestrationContext,
    ) -> str:
        """Generate final answer to user.

        Args:
            query: Original query
            context: Orchestration context

        Returns:
            Final answer
        """
        # Get last coordinator output as final answer
        messages = context.get_messages()
        for msg in reversed(messages):
            if msg.get("role") == "assistant":
                return msg.get("content", "")

        return "Task completed."

    async def _complete_session(
        self,
        context: OrchestrationContext,
        content: str,
        total_turns: int,
        max_turns_exceeded: bool = False,
    ) -> OrchestrationOutput:
        """Complete the session and return final output.

        Args:
            context: Orchestration context
            content: Final content
            total_turns: Total turns executed
            max_turns_exceeded: Whether max turns was exceeded

        Returns:
            Orchestration output
        """
        await context.add_message("assistant", content)
        await context.complete_session(SessionStatus.COMPLETED)

        await context.emit_event(SessionEndEvent(
            session_id=context.session_id,
            status="completed",
            total_turns=total_turns,
        ))

        metadata = {}
        if max_turns_exceeded:
            metadata["max_turns_exceeded"] = True

        return OrchestrationOutput(
            content=content,
            session_id=context.session_id,
            total_turns=total_turns,
            metadata=metadata,
        )
