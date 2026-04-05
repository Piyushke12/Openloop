"""Supervisor Orchestrator.

The primary orchestration pattern where a supervisor agent
delegates tasks to specialized worker agents.

Flow:
1. Supervisor receives user query
2. Supervisor decides to handle it or delegate to a worker
3. If delegating, handoff to worker agent
4. Worker processes and returns result
5. Supervisor continues with worker result
6. Repeat until supervisor provides final answer
"""

from app.core.logging import LoggerMixin, get_logger
from app.orchestration.agent import AgentOutput, BaseAgent
from app.orchestration.context import OrchestrationContext
from app.orchestration.events import AgentEndEvent, AgentStartEvent, ErrorEvent, HandoffEvent, SessionEndEvent, SessionStartEvent
from app.orchestration.orchestrators.base import BaseOrchestrator, OrchestrationInput, OrchestrationOutput
from app.persistence.models import SessionStatus

logger = get_logger(__name__)


class SupervisorOrchestrator(BaseOrchestrator, LoggerMixin):
    """Supervisor pattern orchestrator.

    A supervisor agent coordinates specialized worker agents.
    The supervisor can hand off tasks to workers based on
    the nature of the request.

    Example:
        supervisor = CodeAssistantAgent(...)
        workers = {
            "docs_agent": DocsAgent(...),
            "web_researcher": WebResearcherAgent(...),
        }
        orchestrator = SupervisorOrchestrator(supervisor, workers)
    """

    def __init__(
        self,
        supervisor: BaseAgent,
        workers: dict[str, BaseAgent],
        max_turns: int = 15,
    ) -> None:
        """Initialize supervisor orchestrator.

        Args:
            supervisor: The main supervisor agent
            workers: Dictionary of worker agents (name -> agent)
            max_turns: Maximum turns before forcing completion
        """
        super().__init__(name="supervisor", max_turns=max_turns)
        self.supervisor = supervisor
        self.workers = workers

        # Validate handoffs
        if self.supervisor.handoffs:
            for handoff in self.supervisor.handoffs:
                if handoff not in workers:
                    self.logger.warning(
                        f"Supervisor can hand off to '{handoff}' but no such worker exists"
                    )

    async def run(
        self,
        input: OrchestrationInput,
        context: OrchestrationContext,
    ) -> OrchestrationOutput:
        """Run supervisor orchestration.

        Args:
            input: Orchestration input with query
            context: Orchestration context

        Returns:
            Orchestration output with final content
        """
        # Initialize context
        await context.initialize()
        context.orchestrator_type = "supervisor"

        # Add conversation history to context
        for msg in input.messages:
            await context.add_message(msg["role"], msg["content"])

        # Add current user message
        await context.add_message("user", input.query)

        # Emit session start
        await context.emit_event(SessionStartEvent(
            session_id=context.session_id,
            orchestrator_type="supervisor",
        ))

        total_turns = 0
        agent_outputs: list[AgentOutput] = []
        last_error: str | None = None

        try:
            for turn in range(self.max_turns):
                total_turns = turn + 1
                self.logger.info(f"=== Turn {total_turns} starting ===")

                # Run supervisor
                await context.emit_event(AgentStartEvent(
                    agent_name=self.supervisor.name,
                    task=input.query if turn == 0 else "Continue with worker result",
                ))

                self.logger.info(f"Running supervisor (turn {total_turns})...")
                supervisor_output = await self._run_agent(
                    self.supervisor,
                    context,
                    task=input.query if turn == 0 else None,
                )
                self.logger.info(f"Supervisor output: handoff_to={supervisor_output.handoff_to}, content_len={len(supervisor_output.content) if supervisor_output.content else 0}")

                await context.emit_event(AgentEndEvent(
                    agent_name=self.supervisor.name,
                    output=supervisor_output.content,
                    iterations=turn + 1,
                ))

                agent_outputs.append(supervisor_output)

                # Check for handoff
                if supervisor_output.handoff_to:
                    worker_name = supervisor_output.handoff_to

                    if worker_name not in self.workers:
                        self.logger.error(f"Unknown worker: {worker_name}")
                        await context.emit_event(ErrorEvent(
                            agent=self.supervisor.name,
                            error=f"Unknown worker: {worker_name}",
                            error_type="OrchestrationError",
                        ))
                        continue

                    # Hand off to worker
                    worker = self.workers[worker_name]

                    await context.emit_event(HandoffEvent(
                        from_agent=self.supervisor.name,
                        to_agent=worker_name,
                        reason=supervisor_output.content[:200] if supervisor_output.content else "",
                    ))

                    await context.emit_handoff(
                        from_agent=self.supervisor.name,
                        to_agent=worker_name,
                        reason=supervisor_output.content[:200] if supervisor_output.content else "",
                    )

                    # Run worker
                    await context.emit_event(AgentStartEvent(
                        agent_name=worker_name,
                        task=supervisor_output.content,
                    ))

                    worker_output = await self._run_agent(
                        worker,
                        context,
                        task=supervisor_output.content,
                    )

                    await context.emit_event(AgentEndEvent(
                        agent_name=worker_name,
                        output=worker_output.content,
                    ))

                    agent_outputs.append(worker_output)

                    # Add worker result to messages for supervisor
                    self.logger.info(f"Worker {worker_name} completed with output: {worker_output.content[:200] if worker_output.content else 'empty'}...")
                    await context.add_message(
                        "user",
                        f"[{worker_name}] {worker_output.content}",
                    )

                    # Continue loop - supervisor will process worker result
                    self.logger.info(f"Continuing to turn {turn + 2} for supervisor to process worker result")
                    continue

                # No handoff - supervisor has final answer
                await context.add_message("assistant", supervisor_output.content)
                await context.complete_session(SessionStatus.COMPLETED)

                await context.emit_event(SessionEndEvent(
                    session_id=context.session_id,
                    status="completed",
                    total_turns=total_turns,
                ))

                return OrchestrationOutput(
                    content=supervisor_output.content,
                    session_id=context.session_id,
                    total_turns=total_turns,
                    agent_outputs=agent_outputs,
                )

            # Max turns exceeded - force completion
            self.logger.warning(f"Max turns ({self.max_turns}) exceeded for session {context.session_id}")

            # Get last meaningful output
            final_content = agent_outputs[-1].content if agent_outputs else "I was unable to complete your request."

            await context.add_message("assistant", final_content)
            await context.complete_session(SessionStatus.COMPLETED)

            await context.emit_event(SessionEndEvent(
                session_id=context.session_id,
                status="completed",
                total_turns=total_turns,
            ))

            return OrchestrationOutput(
                content=final_content,
                session_id=context.session_id,
                total_turns=total_turns,
                agent_outputs=agent_outputs,
                metadata={"max_turns_exceeded": True},
            )

        except Exception as e:
            last_error = str(e)
            self.logger.error(f"Error in supervisor orchestration: {e}")

            await context.emit_event(ErrorEvent(
                agent=context.current_agent or "supervisor",
                error=str(e),
                error_type=type(e).__name__,
            ))

            await context.fail_session(str(e))

            await context.emit_event(SessionEndEvent(
                session_id=context.session_id,
                status="failed",
                total_turns=total_turns,
            ))

            return OrchestrationOutput(
                content=f"An error occurred: {e}",
                session_id=context.session_id,
                total_turns=total_turns,
                agent_outputs=agent_outputs,
                metadata={"error": str(e)},
            )