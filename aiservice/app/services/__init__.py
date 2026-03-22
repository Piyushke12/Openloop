"""Services module for business logic."""

from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.ingestion_service import IngestionService, get_ingestion_service
from app.services.rag_service import RAGService, get_rag_service
from app.services.code_embedding_service import CodeEmbeddingService, get_code_embedding_service
from app.services.code_parser_service import CodeParserService, get_code_parser_service
from app.services.repo_ingestion_service import RepoIngestionService, get_repo_ingestion_service
from app.services.hybrid_retriever_service import HybridRetriever, get_hybrid_retriever
from app.services.llm_service import LLMService, get_llm_service, reset_llm_service
from app.services.llm import (
    BaseLLMProvider,
    LLMConfig,
    LLMResponse,
    ToolDefinition,
    ChatCompletionsProvider,
    OllamaProvider,
    get_provider,
    list_providers,
)

__all__ = [
    "EmbeddingService",
    "get_embedding_service",
    "IngestionService",
    "get_ingestion_service",
    "RAGService",
    "get_rag_service",
    "CodeEmbeddingService",
    "get_code_embedding_service",
    "CodeParserService",
    "get_code_parser_service",
    "RepoIngestionService",
    "get_repo_ingestion_service",
    "HybridRetriever",
    "get_hybrid_retriever",
    # LLM
    "LLMService",
    "get_llm_service",
    "reset_llm_service",
    "BaseLLMProvider",
    "LLMConfig",
    "LLMResponse",
    "ToolDefinition",
    "ChatCompletionsProvider",
    "OllamaProvider",
    "get_provider",
    "list_providers",
]
