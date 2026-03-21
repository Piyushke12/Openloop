"""RAG (Retrieval-Augmented Generation) service.

Provides semantic search capabilities using vector similarity.
"""

import time
from typing import TYPE_CHECKING

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger
from app.db.qdrant_client import QdrantManager
from app.models.requests import SearchRequest
from app.models.responses import SearchResponse, SearchResult
from app.services.embedding_service import get_embedding_service

if TYPE_CHECKING:
    from app.services.embedding_service import EmbeddingService

logger = get_logger(__name__)


class RAGService(LoggerMixin):
    """Service for retrieval-augmented generation operations.

    Handles semantic search, result ranking, and context assembly
    for RAG applications.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        qdrant: QdrantManager | None = None,
    ) -> None:
        """Initialize RAG service.

        Args:
            settings: Optional settings instance.
            qdrant: Optional Qdrant manager (creates new if None).
        """
        self.settings = settings or get_settings()
        self.qdrant = qdrant
        self._embedding_service: "EmbeddingService | None" = None

    @property
    def embedding_service(self) -> "EmbeddingService":
        """Lazy-load embedding service."""
        if self._embedding_service is None:
            self._embedding_service = get_embedding_service()
        return self._embedding_service

    async def search(
        self,
        request: SearchRequest,
    ) -> SearchResponse:
        """Perform semantic search.

        Args:
            request: Search request with query and filters.

        Returns:
            SearchResponse with ranked results.
        """
        start_time = time.perf_counter()

        self.logger.info(
            f"Search query: '{request.query[:50]}...' "
            f"top_k={request.top_k}, filter={request.filter}"
        )

        try:
            # Step 1: Generate query embedding
            self.logger.debug("Generating query embedding...")
            query_embedding = await self.embedding_service.encode(request.query)
            query_vector = query_embedding.tolist()
            self.logger.debug(f"Generated embedding with {len(query_vector)} dimensions")
        except Exception as e:
            self.logger.error(f"Failed to generate embedding: {type(e).__name__}: {e}")
            raise

        # Step 2: Extract filters
        dataset_id: str | None = None
        source: str | None = None
        tags: list[str] | None = None
        metadata_filter: dict | None = None

        if request.filter:
            dataset_id = request.filter.dataset_id
            source = request.filter.source
            tags = request.filter.tags
            metadata_filter = request.filter.metadata_filter

        # Step 3: Search Qdrant
        self.logger.debug(f"Searching Qdrant with dataset_id={dataset_id}, source={source}")
        try:
            if self.qdrant is None:
                self.logger.debug("Creating new QdrantManager for search")
                async with QdrantManager(self.settings) as qdrant:
                    scored_points = await qdrant.search(
                        query_vector=query_vector,
                        top_k=request.top_k,
                        score_threshold=request.score_threshold
                        or self.settings.search_score_threshold,
                        dataset_id=dataset_id,
                        source=source,
                        tags=tags,
                        metadata_filter=metadata_filter,
                    )
            else:
                self.logger.debug("Using existing Qdrant connection")
                scored_points = await self.qdrant.search(
                    query_vector=query_vector,
                    top_k=request.top_k,
                    score_threshold=request.score_threshold
                    or self.settings.search_score_threshold,
                    dataset_id=dataset_id,
                    source=source,
                    tags=tags,
                    metadata_filter=metadata_filter,
                )
            self.logger.debug(f"Qdrant search returned {len(scored_points)} results")
        except Exception as e:
            self.logger.error(f"Qdrant search failed: {type(e).__name__}: {e}")
            raise

        # Step 4: Convert to response format
        results = []
        for point in scored_points:
            payload = point.payload or {}
            result = SearchResult(
                id=str(point.id),
                text=payload.get("text", ""),
                score=point.score,
                metadata={
                    "document_id": payload.get("document_id"),
                    "dataset_id": payload.get("dataset_id"),
                    "source": payload.get("source"),
                    "chunk_index": payload.get("chunk_index"),
                    "total_chunks": payload.get("total_chunks"),
                    "tags": payload.get("tags", []),
                    **(payload.get("metadata", {})),
                },
            )
            results.append(result)

        # Calculate search time
        search_time_ms = (time.perf_counter() - start_time) * 1000

        self.logger.info(
            f"Search completed in {search_time_ms:.2f}ms, "
            f"returned {len(results)} results"
        )

        return SearchResponse(
            query=request.query,
            results=results,
            total_results=len(results),
            search_time_ms=round(search_time_ms, 2),
        )

    async def search_with_context(
        self,
        request: SearchRequest,
        context_window: int = 1,
    ) -> SearchResponse:
        """Search with surrounding context chunks.

        Retrieves adjacent chunks for each match to provide
        broader context for generation tasks.

        Args:
            request: Search request.
            context_window: Number of chunks to include before and after.

        Returns:
            SearchResponse with expanded context.
        """
        # First get base results
        response = await self.search(request)

        if not response.results or context_window <= 0:
            return response

        # TODO: Implement context expansion
        # This would fetch adjacent chunks from the same document
        # based on chunk_index and total_chunks metadata

        self.logger.debug(
            f"Context expansion not yet implemented, "
            f"returning {len(response.results)} results"
        )

        return response

    async def get_relevant_context(
        self,
        query: str,
        top_k: int = 5,
        max_tokens: int | None = None,
    ) -> str:
        """Get concatenated text context for a query.

        Convenience method for RAG pipelines that need raw text
        rather than structured results.

        Args:
            query: Search query.
            top_k: Number of chunks to retrieve.
            max_tokens: Maximum tokens to include (approximate).

        Returns:
            Concatenated text from relevant chunks.
        """
        request = SearchRequest(
            query=query,
            top_k=top_k,
        )

        response = await self.search(request)

        # Concatenate results
        contexts = []
        total_chars = 0

        for result in response.results:
            text = result.text

            if max_tokens:
                # Approximate tokens as 4 chars (rough heuristic)
                approx_chars = max_tokens * 4
                if total_chars + len(text) > approx_chars:
                    remaining = approx_chars - total_chars
                    if remaining > 0:
                        contexts.append(text[:remaining])
                    break

            contexts.append(text)
            total_chars += len(text)

        return "\n\n".join(contexts)


# Singleton instance
_rag_service: RAGService | None = None


def get_rag_service(
    settings: Settings | None = None,
    qdrant: QdrantManager | None = None,
) -> RAGService:
    """Get or create the RAG service singleton.

    Args:
        settings: Optional settings instance.
        qdrant: Optional Qdrant manager.

    Returns:
        RAGService instance.
    """
    global _rag_service
    if _rag_service is None:
        _rag_service = RAGService(settings, qdrant)
    return _rag_service
