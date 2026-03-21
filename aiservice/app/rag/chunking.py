"""Document chunking strategies.

Implements multiple chunking approaches for splitting documents
into manageable pieces while preserving context.
"""

import re
from abc import ABC, abstractmethod
from typing import Iterator

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger
from app.models.chunk import Chunk, ChunkMetadata

logger = get_logger(__name__)


class ChunkingStrategy(ABC):
    """Abstract base class for chunking strategies.

    All chunking implementations must inherit from this class
    and implement the `chunk` method.
    """

    def __init__(self, chunk_size: int, chunk_overlap: int) -> None:
        """Initialize chunking strategy.

        Args:
            chunk_size: Target size of each chunk in characters.
            chunk_overlap: Number of characters to overlap between chunks.
        """
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be less than chunk_size")

        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    @abstractmethod
    def chunk(
        self,
        text: str,
        document_id: str | None = None,
        dataset_id: str | None = None,
        source: str | None = None,
        tags: list[str] | None = None,
        custom_metadata: dict | None = None,
    ) -> list[Chunk]:
        """Split text into chunks.

        Args:
            text: The text to chunk.
            document_id: Optional document identifier.
            dataset_id: Optional dataset identifier.
            source: Optional source identifier.
            tags: Optional list of tags.
            custom_metadata: Optional custom metadata dict.

        Returns:
            List of Chunk objects with populated metadata.
        """
        ...


class RecursiveChunkingStrategy(ChunkingStrategy):
    """Recursive text chunking with separator hierarchy.

    Attempts to split on natural boundaries first (paragraphs, sentences),
    then falls back to word boundaries, and finally character boundaries
    if necessary. Produces semantically coherent chunks.
    """

    # Separator hierarchy from most to least preferred
    SEPARATORS = [
        "\n\n\n",  # Triple newline (sections)
        "\n\n",    # Double newline (paragraphs)
        "\n",      # Single newline (lines)
        ". ",      # Sentence boundary
        "! ",      # Exclamation
        "? ",      # Question mark
        " ",       # Word boundary
        "",         # Character (fallback)
    ]

    def chunk(
        self,
        text: str,
        document_id: str | None = None,
        dataset_id: str | None = None,
        source: str | None = None,
        tags: list[str] | None = None,
        custom_metadata: dict | None = None,
    ) -> list[Chunk]:
        """Recursively split text into chunks."""
        if not text or not text.strip():
            return []

        chunks: list[Chunk] = []
        chunk_index = 0

        # First pass: split on section boundaries
        sections = self._split_on_separator(text.strip(), self.SEPARATORS[0])

        for section in sections:
            section_chunks = self._chunk_text_recursive(
                text=section,
                separators=self.SEPARATORS[1:],
                document_id=document_id,
                dataset_id=dataset_id,
                source=source,
                tags=tags or [],
                custom_metadata=custom_metadata or {},
                chunk_index_offset=chunk_index,
            )
            chunks.extend(section_chunks)
            chunk_index += len(section_chunks)

        # Update total_chunks for each chunk
        for i, chunk in enumerate(chunks):
            chunk.metadata.total_chunks = len(chunks)
            chunk.metadata.chunk_index = i

        return chunks

    def _chunk_text_recursive(
        self,
        text: str,
        separators: list[str],
        document_id: str | None,
        dataset_id: str | None,
        source: str | None,
        tags: list[str],
        custom_metadata: dict,
        chunk_index_offset: int,
    ) -> list[Chunk]:
        """Recursively chunk text using separator hierarchy."""
        chunks: list[Chunk] = []

        if len(text) <= self.chunk_size:
            # Text fits in a single chunk
            if text.strip():
                chunk = Chunk(
                    text=text.strip(),
                    metadata=ChunkMetadata(
                        dataset_id=dataset_id,
                        source=source,
                        document_id=document_id,
                        chunk_index=chunk_index_offset,
                        total_chunks=1,  # Will be updated later
                        tags=tags,
                        custom_metadata=custom_metadata,
                    ),
                )
                chunks.append(chunk)
            return chunks

        if not separators:
            # No more separators, force split at chunk_size
            return self._force_split(
                text=text,
                document_id=document_id,
                dataset_id=dataset_id,
                source=source,
                tags=tags,
                custom_metadata=custom_metadata,
                chunk_index_offset=chunk_index_offset,
            )

        # Try splitting on current separator
        separator = separators[0]
        parts = self._split_on_separator(text, separator)

        current_chunk_parts: list[str] = []
        current_length = 0

        for part in parts:
            part_len = len(part)

            if current_length + part_len + len(separator) <= self.chunk_size:
                # Part fits in current chunk
                current_chunk_parts.append(part)
                current_length += part_len + len(separator)
            else:
                # Current chunk is full, process it
                if current_chunk_parts:
                    current_text = separator.join(current_chunk_parts)
                    # Recursively process if still too large
                    if len(current_text) > self.chunk_size:
                        sub_chunks = self._chunk_text_recursive(
                            current_text,
                            separators[1:],
                            document_id,
                            dataset_id,
                            source,
                            tags,
                            custom_metadata,
                            chunk_index_offset + len(chunks),
                        )
                        chunks.extend(sub_chunks)
                    else:
                        chunk = Chunk(
                            text=current_text.strip(),
                            metadata=ChunkMetadata(
                                dataset_id=dataset_id,
                                source=source,
                                document_id=document_id,
                                chunk_index=chunk_index_offset + len(chunks),
                                total_chunks=1,
                                tags=tags,
                                custom_metadata=custom_metadata,
                            ),
                        )
                        chunks.append(chunk)

                # Start new chunk with overlap
                overlap_text = separator.join(current_chunk_parts)[-self.chunk_overlap:] if current_chunk_parts else ""
                current_chunk_parts = [overlap_text + part] if overlap_text else [part]
                current_length = len(current_chunk_parts[0])

        # Process remaining parts
        if current_chunk_parts:
            remaining_text = separator.join(current_chunk_parts)
            if len(remaining_text) > self.chunk_size:
                sub_chunks = self._chunk_text_recursive(
                    remaining_text,
                    separators[1:],
                    document_id,
                    dataset_id,
                    source,
                    tags,
                    custom_metadata,
                    chunk_index_offset + len(chunks),
                )
                chunks.extend(sub_chunks)
            else:
                chunk = Chunk(
                    text=remaining_text.strip(),
                    metadata=ChunkMetadata(
                        dataset_id=dataset_id,
                        source=source,
                        document_id=document_id,
                        chunk_index=chunk_index_offset + len(chunks),
                        total_chunks=1,
                        tags=tags,
                        custom_metadata=custom_metadata,
                    ),
                )
                chunks.append(chunk)

        return chunks

    def _force_split(
        self,
        text: str,
        document_id: str | None,
        dataset_id: str | None,
        source: str | None,
        tags: list[str],
        custom_metadata: dict,
        chunk_index_offset: int,
    ) -> list[Chunk]:
        """Force split text at exact chunk_size boundaries."""
        chunks: list[Chunk] = []
        start = 0

        while start < len(text):
            end = start + self.chunk_size
            chunk_text = text[start:end]

            # Include overlap from previous chunk
            if start > 0 and self.chunk_overlap > 0:
                overlap_start = max(0, start - self.chunk_overlap)
                chunk_text = text[overlap_start:end]

            if chunk_text.strip():
                chunk = Chunk(
                    text=chunk_text.strip(),
                    metadata=ChunkMetadata(
                        dataset_id=dataset_id,
                        source=source,
                        document_id=document_id,
                        chunk_index=chunk_index_offset + len(chunks),
                        total_chunks=1,
                        tags=tags,
                        custom_metadata=custom_metadata,
                    ),
                )
                chunks.append(chunk)

            start = end

        return chunks

    def _split_on_separator(self, text: str, separator: str) -> list[str]:
        """Split text on separator, handling empty separator case."""
        if not separator:
            return list(text)
        return [s for s in text.split(separator) if s]


class FixedSizeChunkingStrategy(ChunkingStrategy):
    """Simple fixed-size chunking with overlap.

    Splits text into chunks of exactly chunk_size characters
    with specified overlap. Fast but may break in middle of words.
    """

    def chunk(
        self,
        text: str,
        document_id: str | None = None,
        dataset_id: str | None = None,
        source: str | None = None,
        tags: list[str] | None = None,
        custom_metadata: dict | None = None,
    ) -> list[Chunk]:
        """Split text into fixed-size chunks."""
        if not text or not text.strip():
            return []

        text = text.strip()
        chunks: list[Chunk] = []
        step = self.chunk_size - self.chunk_overlap

        for i, start in enumerate(range(0, len(text), step)):
            end = start + self.chunk_size
            chunk_text = text[start:end].strip()

            if chunk_text:
                chunk = Chunk(
                    text=chunk_text,
                    metadata=ChunkMetadata(
                        dataset_id=dataset_id,
                        source=source,
                        document_id=document_id,
                        chunk_index=i,
                        total_chunks=1,  # Will be updated
                        tags=tags or [],
                        custom_metadata=custom_metadata or {},
                    ),
                )
                chunks.append(chunk)

        # Update total chunks
        for chunk in chunks:
            chunk.metadata.total_chunks = len(chunks)

        return chunks


class ChunkingService(LoggerMixin):
    """Service for document chunking.

    Provides a unified interface for chunking documents using
    different strategies. Strategy can be configured per-request
    or use defaults from settings.
    """

    _strategies: dict[str, type[ChunkingStrategy]] = {
        "recursive": RecursiveChunkingStrategy,
        "fixed": FixedSizeChunkingStrategy,
    }

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize chunking service.

        Args:
            settings: Optional settings instance. Uses global if not provided.
        """
        self.settings = settings or get_settings()

    def get_strategy(
        self,
        strategy_name: str | None = None,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ) -> ChunkingStrategy:
        """Get a chunking strategy instance.

        Args:
            strategy_name: Name of the strategy (recursive, fixed).
            chunk_size: Override default chunk size.
            chunk_overlap: Override default chunk overlap.

        Returns:
            Configured ChunkingStrategy instance.

        Raises:
            ValueError: If strategy name is invalid.
        """
        name = strategy_name or self.settings.chunk_strategy
        size = chunk_size or self.settings.chunk_size
        overlap = chunk_overlap or self.settings.chunk_overlap

        if name not in self._strategies:
            raise ValueError(
                f"Unknown chunking strategy: {name}. "
                f"Available: {list(self._strategies.keys())}"
            )

        strategy_class = self._strategies[name]
        return strategy_class(size, overlap)

    def chunk(
        self,
        text: str,
        document_id: str | None = None,
        dataset_id: str | None = None,
        source: str | None = None,
        tags: list[str] | None = None,
        custom_metadata: dict | None = None,
        strategy: str | None = None,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ) -> list[Chunk]:
        """Chunk a document using the specified or default strategy.

        Args:
            text: Document text content.
            document_id: Optional document identifier.
            dataset_id: Optional dataset identifier.
            source: Optional source identifier.
            tags: Optional list of tags.
            custom_metadata: Optional custom metadata.
            strategy: Chunking strategy name.
            chunk_size: Override default chunk size.
            chunk_overlap: Override default chunk overlap.

        Returns:
            List of Chunk objects.
        """
        chunking_strategy = self.get_strategy(strategy, chunk_size, chunk_overlap)

        self.logger.debug(
            f"Chunking document with strategy={strategy or self.settings.chunk_strategy}, "
            f"size={chunk_size or self.settings.chunk_size}, "
            f"overlap={chunk_overlap or self.settings.chunk_overlap}"
        )

        chunks = chunking_strategy.chunk(
            text=text,
            document_id=document_id,
            dataset_id=dataset_id,
            source=source,
            tags=tags,
            custom_metadata=custom_metadata,
        )

        self.logger.info(f"Created {len(chunks)} chunks from document")
        return chunks

    def register_strategy(
        self,
        name: str,
        strategy_class: type[ChunkingStrategy],
    ) -> None:
        """Register a custom chunking strategy.

        Args:
            name: Unique name for the strategy.
            strategy_class: ChunkingStrategy subclass.
        """
        self._strategies[name] = strategy_class
        self.logger.info(f"Registered custom chunking strategy: {name}")


# Singleton instance
_chunking_service: ChunkingService | None = None


def get_chunking_service() -> ChunkingService:
    """Get or create the chunking service singleton."""
    global _chunking_service
    if _chunking_service is None:
        _chunking_service = ChunkingService()
    return _chunking_service
