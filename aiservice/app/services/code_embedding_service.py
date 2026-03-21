"""Code embedding service using UnixCoder.

Provides specialized embeddings for source code with support
for multiple programming languages.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import numpy as np

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger

if TYPE_CHECKING:
    from transformers import AutoModel, AutoTokenizer

logger = get_logger(__name__)


class CodeEmbeddingService(LoggerMixin):
    """Service for generating code embeddings using UnixCoder.

    Uses microsoft/unixcoder-base model which is specifically
    trained for code understanding across multiple languages.
    """

    _instance: "CodeEmbeddingService | None" = None
    _lock = asyncio.Lock()

    def __new__(cls, *args, **kwargs) -> "CodeEmbeddingService":
        """Singleton pattern to ensure model is loaded once."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize code embedding service.

        Args:
            settings: Optional settings instance. Uses global if not provided.
        """
        if self._initialized:
            return

        self.settings = settings or get_settings()
        self._model: "AutoModel | None" = None
        self._tokenizer: "AutoTokenizer | None" = None
        self._executor = ThreadPoolExecutor(max_workers=2)
        self._initialized = True

    @property
    def model(self) -> "AutoModel":
        """Get or load the code embedding model.

        Returns:
            AutoModel: The loaded model.

        Raises:
            RuntimeError: If model fails to load.
        """
        if self._model is None:
            self._load_model()
        return self._model  # type: ignore

    @property
    def tokenizer(self) -> "AutoTokenizer":
        """Get or load the tokenizer.

        Returns:
            AutoTokenizer: The loaded tokenizer.
        """
        if self._tokenizer is None:
            self._load_model()
        return self._tokenizer  # type: ignore

    def _load_model(self) -> None:
        """Load the UnixCoder model and tokenizer."""
        try:
            from transformers import AutoModel, AutoTokenizer
            import torch

            model_name = self.settings.code_embedding_model

            self.logger.info(
                f"Loading code embedding model: {model_name} "
                f"on {self.settings.embedding_device}"
            )

            # Load tokenizer and model
            self._tokenizer = AutoTokenizer.from_pretrained(model_name)
            self._model = AutoModel.from_pretrained(model_name)

            # Move to appropriate device
            device = self.settings.embedding_device
            if device == "cuda" and torch.cuda.is_available():
                self._model = self._model.to("cuda")
            elif device == "mps" and torch.backends.mps.is_available():
                self._model = self._model.to("mps")
            else:
                self._model = self._model.to("cpu")

            # Set to eval mode for inference
            self._model.eval()

            # Log model info
            self.logger.info(
                f"Code embedding model loaded successfully. "
                f"Vector dimension: {self.settings.code_vector_size}"
            )

        except Exception as e:
            self.logger.error(f"Failed to load code embedding model: {e}")
            raise RuntimeError(f"Failed to load code embedding model: {e}") from e

    def encode_sync(
        self,
        code_snippets: str | list[str],
        batch_size: int = 8,
        max_length: int = 512,
    ) -> np.ndarray:
        """Synchronous encoding of code snippets to embeddings.

        Args:
            code_snippets: Single code snippet or list of snippets.
            batch_size: Batch size for encoding.
            max_length: Maximum token length.

        Returns:
            Numpy array of embeddings.
        """
        import torch

        if isinstance(code_snippets, str):
            code_snippets = [code_snippets]
            single_input = True
        else:
            single_input = False

        if not code_snippets:
            return np.array([])

        embeddings_list = []

        # Process in batches
        for i in range(0, len(code_snippets), batch_size):
            batch = code_snippets[i:i + batch_size]

            # Tokenize
            inputs = self.tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=max_length,
                return_tensors="pt",
            )

            # Move to same device as model
            device = next(self.model.parameters()).device
            inputs = {k: v.to(device) for k, v in inputs.items()}

            # Get embeddings
            with torch.no_grad():
                outputs = self.model(**inputs)
                # Use mean pooling over last hidden state
                attention_mask = inputs["attention_mask"]
                hidden_states = outputs.last_hidden_state

                # Mean pooling
                mask_expanded = attention_mask.unsqueeze(-1).expand(hidden_states.size()).float()
                sum_embeddings = torch.sum(hidden_states * mask_expanded, dim=1)
                sum_mask = torch.clamp(mask_expanded.sum(dim=1), min=1e-9)
                embeddings = sum_embeddings / sum_mask

            embeddings_list.append(embeddings.cpu().numpy())

        # Concatenate all batches
        all_embeddings = np.concatenate(embeddings_list, axis=0)

        # L2 normalize
        norms = np.linalg.norm(all_embeddings, axis=1, keepdims=True)
        all_embeddings = all_embeddings / np.maximum(norms, 1e-9)

        if single_input:
            return all_embeddings[0]
        return all_embeddings

    async def encode(
        self,
        code_snippets: str | list[str],
        batch_size: int = 8,
        max_length: int = 512,
    ) -> np.ndarray:
        """Async encoding of code snippets to embeddings.

        Runs encoding in a thread pool to avoid blocking the event loop.

        Args:
            code_snippets: Single code snippet or list of snippets.
            batch_size: Batch size for encoding.
            max_length: Maximum token length.

        Returns:
            Numpy array of embeddings.
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            self.encode_sync,
            code_snippets,
            batch_size,
            max_length,
        )

    async def encode_batch(
        self,
        code_snippets: list[str],
        batch_size: int = 8,
        max_length: int = 512,
    ) -> list[list[float]]:
        """Encode a batch of code snippets to list of vectors.

        Args:
            code_snippets: List of code snippets to encode.
            batch_size: Batch size for encoding.
            max_length: Maximum token length.

        Returns:
            List of embedding vectors as lists.
        """
        embeddings = await self.encode(code_snippets, batch_size, max_length)
        return embeddings.tolist()

    def get_vector_dimension(self) -> int:
        """Get the dimension of the code embedding vectors.

        Returns:
            Vector dimension size.
        """
        return self.settings.code_vector_size

    def health_check(self) -> bool:
        """Check if the code embedding service is healthy.

        Returns:
            True if model is loaded and functional.
        """
        try:
            if self._model is None:
                return False
            # Try a simple encoding to verify
            test_embedding = self.encode_sync("def hello(): pass")
            return len(test_embedding) > 0
        except Exception as e:
            self.logger.error(f"Code embedding health check failed: {e}")
            return False

    def __del__(self) -> None:
        """Cleanup executor on deletion."""
        if hasattr(self, "_executor"):
            self._executor.shutdown(wait=False)


# Singleton accessor
_code_embedding_service: CodeEmbeddingService | None = None


def get_code_embedding_service() -> CodeEmbeddingService:
    """Get or create the code embedding service singleton.

    Returns:
        CodeEmbeddingService instance with loaded model.
    """
    global _code_embedding_service
    if _code_embedding_service is None:
        _code_embedding_service = CodeEmbeddingService()
    return _code_embedding_service
