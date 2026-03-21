"""Qdrant vector database client.

Provides a high-level interface for interacting with Qdrant,
including collection management, vector insertion, and search.
"""

from contextlib import asynccontextmanager
from typing import Any, AsyncIterator
from uuid import UUID

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    CollectionDescription,
    CollectionInfo,
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
    PointIdsList,
    PointStruct,
    Range,
    ScoredPoint,
    VectorParams,
)

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger
from app.models.responses import CollectionStats

logger = get_logger(__name__)


class QdrantManager(LoggerMixin):
    """Manager for Qdrant vector database operations.

    Handles connection management, collection setup, and all
    vector operations (insert, search, delete).

    Supports multiple collections:
    - documents: For document/PDF embeddings (all-MiniLM-L6-v2, 384 dim)
    - code_repos: For code embeddings (UnixCoder, 1024 dim)
    """

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize Qdrant manager.

        Args:
            settings: Optional settings instance. Uses global if not provided.
        """
        self.settings = settings or get_settings()
        self._client: AsyncQdrantClient | None = None
        self._distance_map = {
            "COSINE": Distance.COSINE,
            "EUCLID": Distance.EUCLID,
            "DOT": Distance.DOT,
        }
        # Track current collection for operations
        self._current_collection: str = self.settings.collection_name

    @property
    def client(self) -> AsyncQdrantClient:
        """Get the Qdrant client instance.

        Returns:
            AsyncQdrantClient: The async client.

        Raises:
            RuntimeError: If client not initialized.
        """
        if self._client is None:
            raise RuntimeError("Qdrant client not initialized. Use async context manager.")
        return self._client

    async def __aenter__(self) -> "QdrantManager":
        """Async context manager entry."""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit."""
        await self.close()

    async def connect(self) -> None:
        """Initialize connection to Qdrant server."""
        if self._client is not None:
            return

        self.logger.info(
            f"Connecting to Qdrant at {self.settings.qdrant_url} "
            f"(collection: {self.settings.collection_name})"
        )

        try:
            self._client = AsyncQdrantClient(
                url=self.settings.qdrant_url,
                api_key=self.settings.qdrant_api_key,
            )

            # Verify connection
            await self._client.get_collections()
            self.logger.info("Successfully connected to Qdrant")

            # Ensure collection exists
            await self._ensure_collection()

        except Exception as e:
            self.logger.error(f"Failed to connect to Qdrant: {e}")
            raise

    async def close(self) -> None:
        """Close connection to Qdrant server."""
        if self._client is not None:
            self.logger.info("Closing Qdrant connection")
            await self._client.close()
            self._client = None

    async def _ensure_collection(self) -> None:
        """Ensure all required collections exist.

        Creates both documents and code_repos collections if they don't exist.
        """
        # Ensure documents collection (default)
        await self._create_collection_if_not_exists(
            collection_name=self.settings.collection_name,
            vector_size=self.settings.vector_size,
        )

        # Ensure code_repos collection for code embeddings
        await self._create_collection_if_not_exists(
            collection_name=self.settings.code_collection_name,
            vector_size=self.settings.code_vector_size,
        )

    async def _create_collection_if_not_exists(
        self,
        collection_name: str,
        vector_size: int,
    ) -> None:
        """Create a collection if it doesn't exist.

        Args:
            collection_name: Name of the collection.
            vector_size: Vector dimension size.
        """
        distance = self._distance_map.get(
            self.settings.distance_metric, Distance.COSINE
        )

        # Check if collection exists
        collections = await self._client.get_collections()
        collection_names = [c.name for c in collections.collections]

        if collection_name not in collection_names:
            self.logger.info(
                f"Creating collection '{collection_name}' with "
                f"vector_size={vector_size}, distance={distance}"
            )

            await self._client.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(
                    size=vector_size,
                    distance=distance,
                ),
            )

            # Create payload indexes for efficient filtering
            await self._create_payload_indexes(collection_name)

            self.logger.info(f"Collection '{collection_name}' created successfully")
        else:
            self.logger.debug(f"Collection '{collection_name}' already exists")

    async def _create_payload_indexes(self, collection_name: str) -> None:
        """Create payload indexes for a collection.

        Args:
            collection_name: Name of the collection.
        """
        indexes = ["dataset_id", "source", "tags", "document_id", "repository_id"]
        for field_name in indexes:
            try:
                await self._client.create_payload_index(
                    collection_name=collection_name,
                    field_name=field_name,
                    field_schema="keyword",
                )
            except Exception:
                # Index might already exist
                pass

    def use_collection(self, collection_name: str) -> "QdrantManager":
        """Switch to a different collection for subsequent operations.

        Args:
            collection_name: Name of the collection to use.

        Returns:
            Self for method chaining.
        """
        self._current_collection = collection_name
        return self

    def use_documents_collection(self) -> "QdrantManager":
        """Switch to the documents collection.

        Returns:
            Self for method chaining.
        """
        return self.use_collection(self.settings.collection_name)

    def use_code_collection(self) -> "QdrantManager":
        """Switch to the code_repos collection.

        Returns:
            Self for method chaining.
        """
        return self.use_collection(self.settings.code_collection_name)

    async def upsert_vectors(
        self,
        vectors: list[list[float]],
        payloads: list[dict[str, Any]],
        ids: list[str | UUID] | None = None,
        collection_name: str | None = None,
    ) -> int:
        """Insert or update vectors in the collection.

        Args:
            vectors: List of embedding vectors.
            payloads: List of payload dictionaries (metadata).
            ids: Optional list of IDs. Auto-generated if not provided.
            collection_name: Optional collection name. Uses current if not provided.

        Returns:
            Number of vectors upserted.
        """
        if len(vectors) != len(payloads):
            raise ValueError("vectors and payloads must have same length")

        if not vectors:
            return 0

        # Generate IDs if not provided
        if ids is None:
            ids = [str(UUID(int=i)) for i in range(len(vectors))]

        points = [
            PointStruct(
                id=str(id_val),
                vector=vector,
                payload=payload,
            )
            for id_val, vector, payload in zip(ids, vectors, payloads)
        ]

        target_collection = collection_name or self._current_collection
        await self.client.upsert(
            collection_name=target_collection,
            points=points,
        )

        self.logger.debug(f"Upserted {len(points)} vectors to {target_collection}")
        return len(points)

    async def search(
        self,
        query_vector: list[float],
        top_k: int = 5,
        score_threshold: float | None = None,
        dataset_id: str | None = None,
        source: str | None = None,
        tags: list[str] | None = None,
        metadata_filter: dict[str, Any] | None = None,
        collection_name: str | None = None,
        repository_id: str | None = None,
    ) -> list[ScoredPoint]:
        """Search for similar vectors.

        Args:
            query_vector: The query embedding vector.
            top_k: Maximum number of results.
            score_threshold: Minimum similarity score threshold.
            dataset_id: Filter by dataset ID.
            source: Filter by source pattern.
            tags: Filter by tags (all must match).
            metadata_filter: Additional metadata filters.
            collection_name: Optional collection name. Uses current if not provided.
            repository_id: Filter by repository ID (for code collections).

        Returns:
            List of scored points matching the query.
        """
        # Build filter
        filter_conditions: list[Any] = []

        if dataset_id is not None:
            filter_conditions.append(
                FieldCondition(key="dataset_id", match=MatchValue(value=dataset_id))
            )

        if source is not None:
            filter_conditions.append(
                FieldCondition(key="source", match=MatchValue(value=source))
            )

        if tags:
            filter_conditions.append(
                FieldCondition(key="tags", match=MatchAny(any=tags))
            )

        if repository_id is not None:
            filter_conditions.append(
                FieldCondition(key="repository_id", match=MatchValue(value=repository_id))
            )

        if metadata_filter:
            for key, value in metadata_filter.items():
                filter_conditions.append(
                    FieldCondition(key=f"metadata.{key}", match=MatchValue(value=value))
                )

        search_filter = Filter(must=filter_conditions) if filter_conditions else None
        target_collection = collection_name or self._current_collection

        results = await self.client.query_points(
            collection_name=target_collection,
            query=query_vector,
            limit=top_k,
            score_threshold=score_threshold,
            query_filter=search_filter,
            with_payload=True,
        )

        self.logger.debug(f"Search returned {len(results.points)} results from {target_collection}")
        return results.points

    async def delete_by_document_id(self, document_id: str) -> int:
        """Delete all vectors for a document.

        Args:
            document_id: The document ID to delete.

        Returns:
            Number of vectors deleted.
        """
        filter_condition = Filter(
            must=[FieldCondition(key="document_id", match=MatchValue(value=document_id))]
        )

        result = await self.client.delete(
            collection_name=self.settings.collection_name,
            points_selector=Filter(must=[filter_condition]),
        )

        self.logger.info(f"Deleted vectors for document {document_id}")
        return result.operation_id or 0

    async def delete_by_dataset(self, dataset_id: str) -> int:
        """Delete all vectors in a dataset.

        Args:
            dataset_id: The dataset ID to delete.

        Returns:
            Number of vectors deleted.
        """
        filter_condition = Filter(
            must=[FieldCondition(key="dataset_id", match=MatchValue(value=dataset_id))]
        )

        result = await self.client.delete(
            collection_name=self.settings.collection_name,
            points_selector=Filter(must=[filter_condition]),
        )

        self.logger.info(f"Deleted all vectors for dataset {dataset_id}")
        return result.operation_id or 0

    async def delete_by_repository(
        self,
        repository_id: str,
        collection_name: str | None = None,
    ) -> int:
        """Delete all vectors for a repository (code collection).

        Args:
            repository_id: The repository ID to delete.
            collection_name: Optional collection name. Uses code_repos by default.

        Returns:
            Operation ID.
        """
        target_collection = collection_name or self.settings.code_collection_name
        filter_condition = Filter(
            must=[FieldCondition(key="repository_id", match=MatchValue(value=repository_id))]
        )

        result = await self.client.delete(
            collection_name=target_collection,
            points_selector=filter_condition,
        )

        self.logger.info(f"Deleted all vectors for repository {repository_id}")
        return result.operation_id or 0

    async def get_vectors_by_ids(
        self,
        ids: list[str],
        collection_name: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get vectors by their IDs.

        Args:
            ids: List of vector IDs.
            collection_name: Optional collection name. Uses current if not provided.

        Returns:
            List of points with vectors and payloads.
        """
        target_collection = collection_name or self._current_collection
        results = await self.client.retrieve(
            collection_name=target_collection,
            ids=ids,
            with_vectors=True,
            with_payload=True,
        )
        return [
            {
                "id": str(point.id),
                "vector": point.vector,
                "payload": point.payload,
            }
            for point in results
        ]

    async def get_collection_stats(self, collection_name: str | None = None) -> CollectionStats:
        """Get statistics about a collection.

        Args:
            collection_name: Optional collection name. Uses current if not provided.

        Returns:
            CollectionStats with vector count and configuration.
        """
        target_collection = collection_name or self._current_collection
        try:
            info: CollectionInfo = await self.client.get_collection(
                collection_name=target_collection
            )

            return CollectionStats(
                collection_name=target_collection,
                vector_count=info.points_count or 0,
                vector_size=info.config.params.vectors.size,  # type: ignore
                distance_metric=self.settings.distance_metric,
                exists=True,
            )
        except Exception as e:
            self.logger.error(f"Failed to get collection stats: {e}")
            return CollectionStats(
                collection_name=target_collection,
                vector_count=0,
                vector_size=self.settings.vector_size,
                distance_metric=self.settings.distance_metric,
                exists=False,
            )

    async def health_check(self) -> bool:
        """Check if Qdrant is accessible.

        Returns:
            True if Qdrant is healthy, False otherwise.
        """
        try:
            await self.client.get_collections()
            return True
        except Exception as e:
            self.logger.error(f"Qdrant health check failed: {e}")
            return False


# Singleton instance
_qdrant_manager: QdrantManager | None = None


async def get_qdrant_manager() -> AsyncIterator[QdrantManager]:
    """Get Qdrant manager as an async context manager.

    Usage:
        async with get_qdrant_manager() as qdrant:
            await qdrant.search(...)
    """
    manager = QdrantManager()
    await manager.connect()
    try:
        yield manager
    finally:
        await manager.close()


def get_qdrant_manager_sync() -> QdrantManager:
    """Get Qdrant manager singleton (for sync contexts).

    Note: Must call connect() before use.
    """
    global _qdrant_manager
    if _qdrant_manager is None:
        _qdrant_manager = QdrantManager()
    return _qdrant_manager
