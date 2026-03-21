"""Unified chat endpoint with agentic tool use."""

from typing import Any

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.qdrant_client import QdrantManager
from app.db.neo4j_client import Neo4jManager
from app.models.requests import ChatRequest
from app.services.agentic_chat_service import AgenticChatService

logger = get_logger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])
settings = get_settings()


@router.post(
    "",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Chat with optional repository context",
    description="""
    Unified chat endpoint with agentic tool use.

    Tools available:
    - search_code: Search code in repository
    - get_file_content: Get full file content
    - find_related: Find related code via graph
    - web_search: Search the web

    If repository_id is provided, repo context is added to the system prompt.
    """,
)
async def chat(request: ChatRequest) -> dict[str, Any]:
    """Unified chat with optional repository context.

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

        # Create agentic service
        chat_service = AgenticChatService(qdrant, neo4j)

        # Build history (all messages except the last one)
        history = [
            {"role": msg.role, "content": msg.content}
            for msg in request.messages[:-1]
        ]

        # Run agentic chat
        result = await chat_service.chat(
            query=user_message,
            repository_id=request.repository_id,
            repo_name=request.repo_name,
            repo_url=request.repo_url,
            repo_description=request.repo_description,
            history=history if history else None,
            temperature=request.temperature or 0.7,
        )

        await qdrant.close()
        await neo4j.close()

        return {
            "response": result["response"],
            "tool_calls": result["tool_calls"],
            "sources": result["sources"],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Chat failed: {str(e)}",
        ) from e


@router.post(
    "/stream",
    summary="Chat with streaming tool progress",
    description="""
    Unified chat with SSE streaming for tool progress.

    Streams tool execution events and final response.
    """,
)
async def chat_stream(request: ChatRequest):
    """Chat with streaming events.

    Yields SSE events:
    - tool_start: Tool execution started
    - tool_end: Tool execution completed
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

            # Create agentic service
            chat_service = AgenticChatService(qdrant, neo4j)

            # Build history
            history = [
                {"role": msg.role, "content": msg.content}
                for msg in request.messages[:-1]
            ]

            # Stream agentic chat
            async for event in chat_service.chat_stream(
                query=user_message,
                repository_id=request.repository_id,
                repo_name=request.repo_name,
                repo_url=request.repo_url,
                repo_description=request.repo_description,
                history=history if history else None,
                temperature=request.temperature or 0.7,
            ):
                yield f"data: {json.dumps(event)}\n\n"

            await qdrant.close()
            await neo4j.close()

        except Exception as e:
            logger.error(f"Streaming chat error: {e}")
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
