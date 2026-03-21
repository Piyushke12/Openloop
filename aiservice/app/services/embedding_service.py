"""Embedding service for text vectorization.

Provides efficient text-to-vector conversion using sentence-transformers
with batching, caching, and async support.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import numpy as np

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = get_logger(__name__)


class EmbeddingService(LoggerMixin):
    """Service for generating text embeddings.

    Loads the embedding model once and provides efficient
    batch encoding with async support.
    """

    _instance: "EmbeddingService | None" = None
    _lock = asyncio.Lock()

    def __new__(cls, *args, **kwargs) -> "EmbeddingService":
        """Singleton pattern to ensure model is loaded once."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize embedding service.

        Args:
            settings: Optional settings instance. Uses global if not provided.
        """
        if self._initialized:
            return

        self.settings = settings or get_settings()
        self._model: "SentenceTransformer | None" = None
        self._executor = ThreadPoolExecutor(max_workers=2)
        self._initialized = True

    @property
    def model(self) -> "SentenceTransformer":
        """Get or load the embedding model.

        Returns:
            SentenceTransformer: The loaded model.

        Raises:
            RuntimeError: If model fails to load.
        """
        if self._model is None:
            self._load_model()
        return self._model  # type: ignore

    def _load_model(self) -> None:
        """Load the sentence transformer model."""
        try:
            from sentence_transformers import SentenceTransformer

            self.logger.info(
                f"Loading embedding model: {self.settings.embedding_model} "
                f"on {self.settings.embedding_device}"
            )

            self._model = SentenceTransformer(
                self.settings.embedding_model,
                device=self.settings.embedding_device,
            )

            # Log model info
            vector_dim = self._model.get_sentence_embedding_dimension()
            self.logger.info(
                f"Model loaded successfully. Vector dimension: {vector_dim}"
            )

            # Validate vector dimension matches config
            if vector_dim != self.settings.vector_size:
                self.logger.warning(
                    f"Model output dimension ({vector_dim}) doesn't match "
                    f"configured vector_size ({self.settings.vector_size}). "
                    f"Consider updating VECTOR_SIZE environment variable."
                )

        except Exception as e:
            self.logger.error(f"Failed to load embedding model: {e}")
            raise RuntimeError(f"Failed to load embedding model: {e}") from e

    def encode_sync(
        self,
        texts: str | list[str],
        batch_size: int | None = None,
        normalize: bool = True,
    ) -> np.ndarray:
        """Synchronous encoding of texts to embeddings.

        Args:
            texts: Single text or list of texts to encode.
            batch_size: Batch size for encoding. Uses default if None.
            normalize: Whether to L2-normalize embeddings.

        Returns:
            Numpy array of embeddings (2D if list input, 1D if single text).
        """
        if isinstance(texts, str):
            texts = [texts]
            single_input = True
        else:
            single_input = False

        if not texts:
            return np.array([])

        batch_size = batch_size or self.settings.embedding_batch_size

        # Encode with model
        embeddings = self.model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=normalize,
        )

        if single_input:
            return embeddings[0]
        return embeddings

    async def encode(
        self,
        texts: str | list[str],
        batch_size: int | None = None,
        normalize: bool = True,
    ) -> np.ndarray:
        """Async encoding of texts to embeddings.

        Runs encoding in a thread pool to avoid blocking the event loop.

        Args:
            texts: Single text or list of texts to encode.
            batch_size: Batch size for encoding. Uses default if None.
            normalize: Whether to L2-normalize embeddings.

        Returns:
            Numpy array of embeddings.
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            self.encode_sync,
            texts,
            batch_size,
            normalize,
        )

    async def encode_batch(
        self,
        texts: list[str],
        batch_size: int | None = None,
        normalize: bool = True,
    ) -> list[list[float]]:
        """Encode a batch of texts to list of vectors.

        Args:
            texts: List of texts to encode.
            batch_size: Batch size for encoding.
            normalize: Whether to L2-normalize embeddings.

        Returns:
            List of embedding vectors as lists.
        """
        embeddings = await self.encode(texts, batch_size, normalize)
        return embeddings.tolist()

    def get_vector_dimension(self) -> int:
        """Get the dimension of the embedding vectors.

        Returns:
            Vector dimension size.
        """
        return self.model.get_sentence_embedding_dimension()

    def health_check(self) -> bool:
        """Check if the embedding service is healthy.

        Returns:
            True if model is loaded and functional.
        """
        try:
            if self._model is None:
                return False
            # Try a simple encoding to verify
            test_embedding = self.encode_sync("test", normalize=True)
            return len(test_embedding) > 0
        except Exception as e:
            self.logger.error(f"Embedding health check failed: {e}")
            return False

    def __del__(self) -> None:
        """Cleanup executor on deletion."""
        if hasattr(self, "_executor"):
            self._executor.shutdown(wait=False)


# Singleton accessor
_embedding_service: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    """Get or create the embedding service singleton.

    Returns:
        EmbeddingService instance with loaded model.
    """
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    return _embedding_service
