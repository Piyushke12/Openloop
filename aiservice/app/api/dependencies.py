"""FastAPI dependencies for dependency injection.

Provides reusable dependencies for routes including
service instances and common parameters.
"""

from typing import Annotated, AsyncIterator

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.db.qdrant_client import QdrantManager
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.ingestion_service import IngestionService, get_ingestion_service
from app.services.rag_service import RAGService, get_rag_service


async def get_qdrant() -> AsyncIterator[QdrantManager]:
    """Dependency for Qdrant manager with lifecycle management.

    Yields:
        QdrantManager: Connected Qdrant manager.
    """
    manager = QdrantManager()
    await manager.connect()
    try:
        yield manager
    finally:
        await manager.close()


def get_embedding_service_dep() -> EmbeddingService:
    """Dependency for embedding service singleton.

    Returns:
        EmbeddingService: The singleton embedding service.
    """
    return get_embedding_service()


def get_ingestion_service_dep(
    settings: Annotated[Settings, Depends(get_settings)],
) -> IngestionService:
    """Dependency for ingestion service.

    Args:
        settings: Application settings.

    Returns:
        IngestionService: Configured ingestion service.
    """
    return get_ingestion_service(settings)


def get_rag_service_dep(
    settings: Annotated[Settings, Depends(get_settings)],
) -> RAGService:
    """Dependency for RAG service.

    Args:
        settings: Application settings.

    Returns:
        RAGService: Configured RAG service.
    """
    return get_rag_service(settings)


# Type aliases for cleaner route signatures
QdrantDep = Annotated[QdrantManager, Depends(get_qdrant)]
EmbeddingServiceDep = Annotated[EmbeddingService, Depends(get_embedding_service_dep)]
IngestionServiceDep = Annotated[IngestionService, Depends(get_ingestion_service_dep)]
RAGServiceDep = Annotated[RAGService, Depends(get_rag_service_dep)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
