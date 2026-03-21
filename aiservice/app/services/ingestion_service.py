"""Ingestion service for document processing.

Orchestrates the document ingestion pipeline:
chunking → embedding → vector storage.
"""

from typing import TYPE_CHECKING
from uuid import uuid4

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger
from app.db.qdrant_client import QdrantManager
from app.models.chunk import Chunk
from app.models.requests import IngestDocumentRequest
from app.models.responses import ChunkInfo, IngestResponse
from app.rag.chunking import get_chunking_service
from app.services.embedding_service import get_embedding_service

if TYPE_CHECKING:
    from app.services.embedding_service import EmbeddingService

logger = get_logger(__name__)


class IngestionService(LoggerMixin):
    """Service for document ingestion pipeline.

    Handles the complete flow from raw document text to
    stored vectors in Qdrant, including chunking and embedding.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        qdrant: QdrantManager | None = None,
    ) -> None:
        """Initialize ingestion service.

        Args:
            settings: Optional settings instance.
            qdrant: Optional Qdrant manager (creates new if None).
        """
        self.settings = settings or get_settings()
        self.qdrant = qdrant
        self._embedding_service: "EmbeddingService | None" = None
        self._chunking_service = get_chunking_service()

    @property
    def embedding_service(self) -> "EmbeddingService":
        """Lazy-load embedding service."""
        if self._embedding_service is None:
            self._embedding_service = get_embedding_service()
        return self._embedding_service

    async def ingest_document(
        self,
        request: IngestDocumentRequest,
    ) -> IngestResponse:
        """Ingest a single document.

        Args:
            request: Ingestion request with content and metadata.

        Returns:
            IngestResponse with chunk details.
        """
        self.logger.info(
            f"Ingesting document: source={request.source}, "
            f"dataset={request.dataset_id}, content_length={len(request.content)}"
        )

        # Generate document ID if not provided
        document_id = request.document_id or str(uuid4())

        # Step 1: Chunk the document
        chunks = self._chunking_service.chunk(
            text=request.content,
            document_id=document_id,
            dataset_id=request.dataset_id,
            source=request.source,
            tags=request.tags,
            custom_metadata=request.metadata,
            chunk_size=request.chunk_size,
            chunk_overlap=request.chunk_overlap,
        )

        if not chunks:
            return IngestResponse(
                success=False,
                document_id=document_id,
                chunks_created=0,
                chunks=[],
                message="No chunks created from document",
            )

        # Step 2: Generate embeddings
        texts = [chunk.text for chunk in chunks]
        embeddings = await self.embedding_service.encode_batch(texts)

        # Step 3: Store in Qdrant
        payloads = self._chunks_to_payloads(chunks)
        chunk_ids = [str(chunk.id) for chunk in chunks]

        if self.qdrant is None:
            # Use context manager for connection
            async with QdrantManager(self.settings) as qdrant:
                await qdrant.upsert_vectors(
                    vectors=embeddings,
                    payloads=payloads,
                    ids=chunk_ids,
                )
        else:
            await self.qdrant.upsert_vectors(
                vectors=embeddings,
                payloads=payloads,
                ids=chunk_ids,
            )

        # Build response
        chunk_infos = [
            ChunkInfo(
                chunk_id=str(chunk.id),
                chunk_index=chunk.metadata.chunk_index,
                char_count=len(chunk.text),
            )
            for chunk in chunks
        ]

        self.logger.info(
            f"Successfully ingested document {document_id} with {len(chunks)} chunks"
        )

        return IngestResponse(
            success=True,
            document_id=document_id,
            chunks_created=len(chunks),
            chunks=chunk_infos,
            message=f"Document ingested successfully with {len(chunks)} chunks",
        )

    def _chunks_to_payloads(self, chunks: list[Chunk]) -> list[dict]:
        """Convert Chunk objects to Qdrant payloads.

        Args:
            chunks: List of Chunk objects.

        Returns:
            List of payload dictionaries.
        """
        payloads = []
        for chunk in chunks:
            payload = {
                "text": chunk.text,
                "document_id": chunk.metadata.document_id,
                "dataset_id": chunk.metadata.dataset_id,
                "source": chunk.metadata.source,
                "chunk_index": chunk.metadata.chunk_index,
                "total_chunks": chunk.metadata.total_chunks,
                "tags": chunk.metadata.tags,
                "metadata": chunk.metadata.custom_metadata,
            }
            payloads.append(payload)
        return payloads


# Singleton instance
_ingestion_service: IngestionService | None = None


def get_ingestion_service(
    settings: Settings | None = None,
    qdrant: QdrantManager | None = None,
) -> IngestionService:
    """Get or create the ingestion service singleton.

    Args:
        settings: Optional settings instance.
        qdrant: Optional Qdrant manager.

    Returns:
        IngestionService instance.
    """
    global _ingestion_service
    if _ingestion_service is None:
        _ingestion_service = IngestionService(settings, qdrant)
    return _ingestion_service
