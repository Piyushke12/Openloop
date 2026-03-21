"""RAG (Retrieval-Augmented Generation) endpoints.

Provides semantic search and retrieval capabilities.
"""

from fastapi import APIRouter, HTTPException, Query, status

from app.api.dependencies import RAGServiceDep
from app.core.logging import get_logger
from app.models.requests import SearchFilter, SearchRequest
from app.models.responses import SearchResponse
from app.services.rag_service import RAGService
from app.services.llm_service import get_llm_service

logger = get_logger(__name__)

router = APIRouter(prefix="/search", tags=["Search"])


@router.post(
    "",
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Semantic search",
    description="""
    Perform semantic search over ingested documents.

    The query text is converted to an embedding vector and
    matched against stored document chunks using vector similarity.

    Supports filtering by dataset, source, tags, and metadata.
    """,
)
async def search(
    request: SearchRequest,
    rag_service: RAGServiceDep,
) -> SearchResponse:
    """Perform semantic search.

    Args:
        request: Search request with query and filters.
        rag_service: RAG service instance.

    Returns:
        SearchResponse with ranked results.

    Raises:
        HTTPException: If search fails.
    """
    logger.info(f"Search request: query='{request.query[:50]}...', top_k={request.top_k}")

    try:
        result = await rag_service.search(request)
        return result

    except ValueError as e:
        logger.error(f"Validation error during search: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception as e:
        logger.exception(f"Unexpected error during search: {type(e).__name__}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error during search: {type(e).__name__}: {str(e)}",
        ) from e


@router.get(
    "",
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Semantic search (GET)",
    description="""
    Perform semantic search using query parameters.

    This is a convenience endpoint for simple queries.
    Use POST for complex filters.
    """,
)
async def search_get(
    query: str = Query(..., description="Search query text", min_length=1),
    top_k: int = Query(5, description="Number of results", ge=1, le=100),
    dataset_id: str | None = Query(None, description="Filter by dataset ID"),
    rag_service: RAGServiceDep = None,  # type: ignore
) -> SearchResponse:
    """Perform semantic search via GET.

    Args:
        query: Search query text.
        top_k: Number of results to return.
        dataset_id: Optional dataset filter.
        rag_service: Injected RAG service.

    Returns:
        SearchResponse with ranked results.
    """
    request = SearchRequest(
        query=query,
        top_k=top_k,
        filter=SearchFilter(dataset_id=dataset_id) if dataset_id else None,
    )

    return await search(request, rag_service)


@router.post(
    "/context",
    response_model=str,
    status_code=status.HTTP_200_OK,
    summary="Get search context",
    description="""
    Get concatenated text context for a query.

    This is a convenience endpoint for RAG pipelines that
    need raw text rather than structured results.
    """,
)
async def get_context(
    query: str,
    top_k: int = 5,
    max_tokens: int | None = None,
    rag_service: RAGServiceDep = None,  # type: ignore
) -> str:
    """Get relevant context text for a query.

    Args:
        query: Search query.
        top_k: Number of chunks to retrieve.
        max_tokens: Maximum tokens to include.
        rag_service: RAG service instance.

    Returns:
        Concatenated text from relevant chunks.
    """
    try:
        context = await rag_service.get_relevant_context(
            query=query,
            top_k=top_k,
            max_tokens=max_tokens,
        )
        return context

    except Exception as e:
        logger.error(f"Error getting context: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error retrieving context",
        ) from e
