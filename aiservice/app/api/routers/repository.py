"""Repository management endpoints.

Provides endpoints for adding, managing, and querying code repositories.
"""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, status

from app.api.dependencies import QdrantDep, SettingsDep
from app.core.logging import get_logger
from app.db.neo4j_client import Neo4jManager
from app.models.requests import (
    AddRepositoryRequest,
    CodeSearchRequest,
    IngestRepositoryRequest,
)
from app.services.repo_ingestion_service import get_repo_ingestion_service
from app.services.hybrid_retriever_service import get_hybrid_retriever

logger = get_logger(__name__)

router = APIRouter(prefix="/repositories", tags=["Repositories"])


async def get_neo4j(settings: SettingsDep) -> Neo4jManager:
    """Get Neo4j manager.

    Args:
        settings: Application settings.

    Returns:
        Neo4jManager instance.
    """
    manager = Neo4jManager(settings)
    await manager.connect()
    return manager


@router.post(
    "",
    response_model=dict[str, Any],
    status_code=status.HTTP_201_CREATED,
    summary="Add repository",
    description="""
    Add a code repository for indexing.

    The repository will be cloned, parsed, and indexed for
    semantic search and code graph queries.
    """,
)
async def add_repository(
    request: AddRepositoryRequest,
    qdrant: QdrantDep,
    settings: SettingsDep,
) -> dict[str, Any]:
    """Add a repository for indexing.

    Args:
        request: Repository details.
        qdrant: Qdrant manager.
        settings: Application settings.

    Returns:
        Repository info with ID and initial status.
    """
    logger.info(f"Adding repository: {request.url}")

    # Generate repository ID
    repo_id = str(uuid.uuid4())

    # Extract name from URL if not provided
    name = request.name
    if not name:
        parts = request.url.rstrip("/").split("/")
        name = "/".join(parts[-2:]) if len(parts) >= 2 else parts[-1]

    try:
        # Connect to Neo4j
        neo4j = await get_neo4j(settings)

        # Start ingestion
        ingestion_service = get_repo_ingestion_service()
        stats = await ingestion_service.ingest_repository(
            repo_id=repo_id,
            repo_name=name,
            repo_url=request.url,
            qdrant_manager=qdrant,
            neo4j_manager=neo4j,
            branch=request.branch,
        )

        await neo4j.close()

        return {
            "id": repo_id,
            "name": name,
            "url": request.url,
            "branch": request.branch,
            "status": "ready",
            "stats": stats,
        }

    except Exception as e:
        logger.error(f"Failed to add repository: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to index repository: {str(e)}",
        ) from e


@router.post(
    "/ingest",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Ingest repository (worker endpoint)",
    description="""
    Ingest a repository for indexing. Called by background worker.

    This endpoint performs the actual ingestion: fetches files from GitHub,
    parses with Tree-sitter, generates embeddings, and stores in Qdrant/Neo4j.
    """,
)
async def ingest_repository(
    request: IngestRepositoryRequest,
    qdrant: QdrantDep,
    settings: SettingsDep,
) -> dict[str, Any]:
    """Ingest a repository (called by worker).

    Args:
        request: Ingestion request with repo details.
        qdrant: Qdrant manager.
        settings: Application settings.

    Returns:
        Repository info with stats.
    """
    logger.info(f"Ingesting repository: {request.repo_name} ({request.repo_id})")

    try:
        # Connect to Neo4j
        neo4j = await get_neo4j(settings)

        # Start ingestion
        ingestion_service = get_repo_ingestion_service()
        stats = await ingestion_service.ingest_repository(
            repo_id=request.repo_id,
            repo_name=request.repo_name,
            repo_url=request.repo_url,
            qdrant_manager=qdrant,
            neo4j_manager=neo4j,
            branch=request.branch,
        )

        await neo4j.close()

        return {
            "id": request.repo_id,
            "name": request.repo_name,
            "url": request.repo_url,
            "branch": request.branch,
            "status": "ready",
            "stats": stats,
        }

    except Exception as e:
        logger.error(f"Failed to ingest repository: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to ingest repository: {str(e)}",
        ) from e


@router.delete(
    "/{repo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete repository",
    description="Delete a repository and all its indexed data.",
)
async def delete_repository(
    repo_id: str,
    qdrant: QdrantDep,
    settings: SettingsDep,
) -> None:
    """Delete a repository.

    Args:
        repo_id: Repository ID.
        qdrant: Qdrant manager.
        settings: Application settings.
    """
    logger.info(f"Deleting repository: {repo_id}")

    try:
        neo4j = await get_neo4j(settings)
        ingestion_service = get_repo_ingestion_service()

        await ingestion_service.delete_repository(
            repo_id=repo_id,
            qdrant_manager=qdrant,
            neo4j_manager=neo4j,
        )

        await neo4j.close()

    except Exception as e:
        logger.error(f"Failed to delete repository: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete repository: {str(e)}",
        ) from e


@router.post(
    "/search",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Search code",
    description="""
    Perform semantic search over indexed code repositories.

    Uses hybrid retrieval combining vector search and graph expansion
    for enhanced context.
    """,
)
async def search_code(
    request: CodeSearchRequest,
    qdrant: QdrantDep,
    settings: SettingsDep,
) -> dict[str, Any]:
    """Search code in repositories.

    Args:
        request: Search request.
        qdrant: Qdrant manager.
        settings: Application settings.

    Returns:
        Search results with expanded context.
    """
    logger.info(f"Code search: {request.query[:50]}...")

    try:
        neo4j = await get_neo4j(settings)

        retriever = get_hybrid_retriever()
        retriever.set_managers(qdrant, neo4j)

        result = await retriever.retrieve(
            query=request.query,
            repository_id=request.repository_id,
            top_k=request.top_k,
            expansion_depth=request.expansion_depth,
            score_threshold=request.score_threshold if request.score_threshold is not None else 0.3,
        )

        await neo4j.close()

        return {
            "query": result.query,
            "primary_results": result.primary_results,
            "expanded_results": result.expanded_results,
            "combined_context": result.combined_context,
            "total_tokens_estimate": result.total_tokens_estimate,
        }

    except Exception as e:
        logger.error(f"Code search failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Search failed: {str(e)}",
        ) from e


@router.get(
    "/stats",
    response_model=dict[str, Any],
    summary="Get indexing statistics",
    description="Get statistics about indexed repositories.",
)
async def get_stats(
    qdrant: QdrantDep,
) -> dict[str, Any]:
    """Get indexing statistics.

    Args:
        qdrant: Qdrant manager.

    Returns:
        Statistics about indexed code.
    """
    try:
        stats = await qdrant.use_code_collection().get_collection_stats()
        return {
            "collection": stats.collection_name,
            "vector_count": stats.vector_count,
            "vector_size": stats.vector_size,
            "exists": stats.exists,
        }
    except Exception as e:
        logger.error(f"Failed to get stats: {e}")
        return {
            "collection": "code_repos",
            "vector_count": 0,
            "error": str(e),
        }
