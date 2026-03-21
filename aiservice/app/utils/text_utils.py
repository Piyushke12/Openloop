"""Text processing utilities."""

import re
from typing import Iterator


def split_paragraphs(text: str) -> list[str]:
    """Split text into paragraphs.

    Args:
        text: Input text.

    Returns:
        List of paragraph strings.
    """
    # Normalize line endings and split on double newlines
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    return paragraphs


def split_sentences(text: str) -> list[str]:
    """Split text into sentences.

    Basic implementation that handles common sentence endings.

    Args:
        text: Input text.

    Returns:
        List of sentence strings.
    """
    # Simple regex for sentence splitting
    sentence_pattern = r'(?<=[.!?])\s+(?=[A-Z])'
    sentences = re.split(sentence_pattern, text.strip())
    return [s.strip() for s in sentences if s.strip()]


def estimate_tokens(text: str, chars_per_token: int = 4) -> int:
    """Estimate token count for text.

    Uses a simple heuristic (4 chars per token) which works
    reasonably well for English text.

    Args:
        text: Input text.
        chars_per_token: Characters per token ratio.

    Returns:
        Estimated token count.
    """
    return len(text) // chars_per_token


def truncate_text(text: str, max_chars: int, suffix: str = "...") -> str:
    """Truncate text to maximum length.

    Args:
        text: Input text.
        max_chars: Maximum characters to keep.
        suffix: Suffix to add if truncated.

    Returns:
        Truncated text.
    """
    if len(text) <= max_chars:
        return text
    return text[: max_chars - len(suffix)] + suffix


def clean_text(text: str) -> str:
    """Clean and normalize text.

    Removes excessive whitespace and normalizes line endings.

    Args:
        text: Input text.

    Returns:
        Cleaned text.
    """
    # Normalize line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Replace multiple spaces with single space
    text = re.sub(r" +", " ", text)
    # Replace multiple newlines with double newline
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
