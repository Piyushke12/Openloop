"""Unified chat endpoint using CoordinatorOrchestrator."""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from app.agents import (
    CoordinatorAgent,
    CoordinatorAgentConfig,
    RepoAgent,
    RepoAgentConfig,
    BrowserAgent,
    BrowserAgentConfig,
    ExploreAgent,
    ExploreAgentConfig,
    PlanAgent,
    PlanAgentConfig,
    VerifyAgent,
    VerifyAgentConfig,
    GeneralPurposeAgent,
    GeneralPurposeAgentConfig,
)
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.qdrant_client import QdrantManager
from app.db.neo4j_client import Neo4jManager
from app.models.requests import ChatRequest
from app.orchestration import OrchestrationContext, CoordinatorOrchestrator, OrchestrationInput
from app.orchestration.mailbox import MailboxManager
from app.prompts import PromptRegistry

logger = get_logger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])
settings = get_settings()


def _create_workers_tools_and_registry(
    qdrant, neo4j
) -> tuple[dict[str, Any], list, PromptRegistry]:
    """Create worker agents, tools, and prompt registry.

    This creates workers first, then creates tools with the valid agent list,
    so DelegateMultipleTool knows which agents are available.

    Args:
        qdrant: Qdrant manager for vector operations
        neo4j: Neo4j manager for graph operations

    Returns:
        Tuple of (workers dict, tools list, PromptRegistry)
    """
    # Create all potential agent instances first (without tools for now)
    # We need to determine which agents are enabled
    from app.agents import (
        RepoAgent, RepoAgentConfig,
        BrowserAgent, BrowserAgentConfig,
        ExploreAgent, ExploreAgentConfig,
        PlanAgent, PlanAgentConfig,
        VerifyAgent, VerifyAgentConfig,
        GeneralPurposeAgent, GeneralPurposeAgentConfig,
    )

    # Create agent configs
    repo_config = RepoAgentConfig()
    browser_config = BrowserAgentConfig()
    explore_config = ExploreAgentConfig()
    plan_config = PlanAgentConfig()
    verify_config = VerifyAgentConfig()
    general_config = GeneralPurposeAgentConfig()

    # ============================================================
    # ENABLED AGENTS - Comment out lines to disable agents
    # ============================================================
    # Format: "name": (AgentClass, config, needs_tools)
    _agent_definitions = {
        # "browser": (BrowserAgent, browser_config, False),
        "repo": (RepoAgent, repo_config, True),
        "explore": (ExploreAgent, explore_config, True),
        "plan": (PlanAgent, plan_config, True),
        "verify": (VerifyAgent, verify_config, True),
        "general": (GeneralPurposeAgent, general_config, True),
    }
    # ============================================================

    # First pass: Create workers dict with only enabled agents
    # (Tools will be created after we know which agents exist)
    workers = {}
    enabled_agent_names = set()

    for name, (AgentClass, config, needs_tools) in _agent_definitions.items():
        # Create agent instance
        if needs_tools:
            # Will update tools later
            agent = AgentClass(config=config, tools=[])
        else:
            agent = AgentClass(config=config)
        workers[name] = agent
        enabled_agent_names.add(name)

    # Create tools with valid agent list from workers
    from app.tools import (
        SearchCodeTool,
        GetFileContentTool,
        FindRelatedTool,
        WebSearchTool,
        DelegateMultipleTool,
        SendMessageTool,
        ReadMessagesTool,
    )

    tools = [
        SearchCodeTool(qdrant, neo4j),
        GetFileContentTool(qdrant),
        FindRelatedTool(neo4j),
        WebSearchTool(),
        DelegateMultipleTool(valid_agents=list(enabled_agent_names)),
        SendMessageTool(),
        ReadMessagesTool(),
    ]

    # Second pass: Update agents with actual tools
    for name, agent in workers.items():
        if hasattr(agent, 'set_tools'):
            agent.set_tools(tools)
        elif hasattr(agent, '_tools'):
            agent._tools = tools

    # Create registry with available agents/tools
    registry = PromptRegistry(
        agents=workers,
        tools=tools,
    )

    return workers, tools, registry


@router.post(
    "",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Chat with Coordinator (orchestrator agent)",
    description="""
    Unified chat endpoint with agentic tool use and parallel sub-agent delegation.

    The Coordinator orchestrates complex tasks using a 4-phase workflow:
    1. Research - Parallel agents investigate different angles
    2. Synthesis - Coordinator reads findings and crafts specs
    3. Implementation - Workers execute changes
    4. Verification - Independent agents test results

    Available worker agents:
    - explore: Fast read-only codebase search
    - repo: Code-focused tasks and implementation
    - browser: Web automation and research
    - plan: Architecture and design planning
    - verify: Independent testing and verification
    """,
)
async def chat(request: ChatRequest) -> dict[str, Any]:
    """Unified chat with Coordinator orchestrator agent.

    Args:
        request: Chat request with optional repository_id.

    Returns:
        Chat response with tool_calls and sources.
    """
    logger.info(f"Chat request - repository_id: {request.repository_id or 'none'}")

    try:
        # Get the last user message
        user_message = None
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_message = msg.content
                break

        if not user_message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No user message found",
            )

        # Initialize database connections
        qdrant = QdrantManager(settings)
        await qdrant.connect()
        neo4j = Neo4jManager(settings)
        await neo4j.connect()

        # Create workers, tools, and registry (tools are created with valid agent list)
        workers, tools, registry = _create_workers_tools_and_registry(qdrant, neo4j)

        # Create Coordinator with dynamic prompt from registry
        coordinator_config = CoordinatorAgentConfig()
        coordinator_config.instructions = registry.get_coordinator_prompt()
        coordinator_config.handoffs = list(workers.keys())
        coordinator = CoordinatorAgent(
            config=coordinator_config,
            tools=tools,
            registry=registry,
        )

        # Create orchestrator
        orchestrator = CoordinatorOrchestrator(
            coordinator=coordinator,
            workers=workers,
            max_turns=20,
            max_parallel_agents=5,
        )

        # Create orchestration context
        context = OrchestrationContext(
            session_id=str(uuid.uuid4()),
            repository_id=request.repository_id,
        )

        # Initialize context (creates session state)
        await context.initialize()

        # Set repo context in state (after initialize)
        if request.repo_name:
            context.set_state("repo_name", request.repo_name)
        if request.repo_url:
            context.set_state("repo_url", request.repo_url)
        if request.repo_description:
            context.set_state("repo_description", request.repo_description)

        # Build messages for input
        messages = [
            {"role": msg.role, "content": msg.content}
            for msg in request.messages[:-1]
        ]

        # Create orchestration input
        orch_input = OrchestrationInput(
            query=user_message,
            messages=messages,
            repository_id=request.repository_id,
        )

        # Run orchestrator
        result = await orchestrator.run(orch_input, context)

        await qdrant.close()
        await neo4j.close()

        # Extract tool calls from agent outputs
        all_tool_calls = []
        for agent_output in result.agent_outputs:
            if hasattr(agent_output, 'tool_calls') and agent_output.tool_calls:
                all_tool_calls.extend(agent_output.tool_calls)

        return {
            "response": result.content,
            "tool_calls": all_tool_calls,
            "sources": [],
            "session_id": result.session_id,
            "total_turns": result.total_turns,
            "metadata": result.metadata,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Chat failed: {str(e)}",
        ) from e


@router.post(
    "/stream",
    summary="Chat with streaming tool progress",
    description="""
    Unified chat with SSE streaming for tool progress.

    Streams agent execution events and final response.

    Event types:
    - agent_start: Agent begins execution
    - agent_end: Agent completes
    - handoff: Transfer between agents
    - checkpoint: State checkpoint created
    - complete: Final response
    """,
)
async def chat_stream(request: ChatRequest):
    """Chat with streaming events.

    Yields SSE events:
    - agent_start: Agent begins execution
    - agent_end: Agent completes
    - handoff: Transfer between agents
    - checkpoint: State checkpoint created
    - complete: Final response
    """
    import json

    logger.info(f"Chat stream request - repository_id: {request.repository_id or 'none'}")

    async def event_generator():
        try:
            # Get the last user message
            user_message = None
            for msg in reversed(request.messages):
                if msg.role == "user":
                    user_message = msg.content
                    break

            if not user_message:
                yield f"data: {json.dumps({'type': 'error', 'message': 'No user message found'})}\n\n"
                return

            # Initialize database connections
            qdrant = QdrantManager(settings)
            await qdrant.connect()
            neo4j = Neo4jManager(settings)
            await neo4j.connect()

            # Create workers, tools, and registry (tools are created with valid agent list)
            workers, tools, registry = _create_workers_tools_and_registry(qdrant, neo4j)

            # Create Coordinator with dynamic prompt from registry
            coordinator_config = CoordinatorAgentConfig()
            coordinator_config.instructions = registry.get_coordinator_prompt()
            coordinator_config.handoffs = list(workers.keys())
            coordinator = CoordinatorAgent(
                config=coordinator_config,
                tools=tools,
                registry=registry,
            )

            # Create orchestrator
            orchestrator = CoordinatorOrchestrator(
                coordinator=coordinator,
                workers=workers,
                max_turns=20,
                max_parallel_agents=5,
            )

            import asyncio

            # Use a queue for true streaming - events yielded immediately as they occur
            event_queue = asyncio.Queue()

            async def event_callback(event):
                await event_queue.put(event)

            # Create orchestration context WITH event callback for streaming
            context = OrchestrationContext(
                session_id=str(uuid.uuid4()),
                repository_id=request.repository_id,
                event_callback=event_callback,
            )

            # Initialize context
            await context.initialize()

            # Set repo context in state
            if request.repo_name:
                context.set_state("repo_name", request.repo_name)
            if request.repo_url:
                context.set_state("repo_url", request.repo_url)
            if request.repo_description:
                context.set_state("repo_description", request.repo_description)

            # Build messages for input (conversation history)
            messages = [
                {"role": msg.role, "content": msg.content}
                for msg in request.messages[:-1]
            ]

            # Create orchestration input
            orch_input = OrchestrationInput(
                query=user_message,
                messages=messages,
                repository_id=request.repository_id,
            )

            # Track completion
            orchestrator_task = None
            result_holder = {}

            async def run_orchestrator():
                try:
                    result = await orchestrator.run(orch_input, context)
                    result_holder['result'] = result
                except Exception as e:
                    result_holder['error'] = e
                finally:
                    # Signal completion
                    await event_queue.put(None)

            # Start orchestrator in background
            orchestrator_task = asyncio.create_task(run_orchestrator())

            # Stream events as they occur
            while True:
                try:
                    # Wait for event with timeout to check for completion
                    event = await asyncio.wait_for(event_queue.get(), timeout=0.1)

                    if event is None:
                        # Completion signal
                        break

                    # Yield event immediately
                    event_dict = event.to_dict() if hasattr(event, 'to_dict') else event
                    yield f"data: {json.dumps(event_dict)}\n\n"

                except asyncio.TimeoutError:
                    # Check if orchestrator completed
                    if orchestrator_task.done():
                        # Process any remaining events
                        while not event_queue.empty():
                            event = event_queue.get_nowait()
                            if event is not None:
                                event_dict = event.to_dict() if hasattr(event, 'to_dict') else event
                                yield f"data: {json.dumps(event_dict)}\n\n"
                        break
                    continue

            # Wait for orchestrator to complete
            try:
                await orchestrator_task
            except Exception as e:
                logger.error(f"Orchestrator error: {e}")
                yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
                return

            # Yield final complete event
            if 'result' in result_holder:
                result = result_holder['result']
                yield f"data: {json.dumps({'type': 'complete', 'data': {'response': result.content, 'session_id': result.session_id, 'total_turns': result.total_turns, 'metadata': result.metadata}})}\n\n"
            elif 'error' in result_holder:
                raise result_holder['error']

            await qdrant.close()
            await neo4j.close()

        except Exception as e:
            logger.error(f"Streaming chat error: {e}", exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )
