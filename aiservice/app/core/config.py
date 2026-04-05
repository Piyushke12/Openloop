"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Service Configuration
    app_name: str = Field(default="ai-service", description="Service name")
    app_version: str = Field(default="1.0.0", description="Service version")
    debug: bool = Field(default=False, description="Debug mode")
    host: str = Field(default="0.0.0.0", description="Server host")
    port: int = Field(default=6895, description="Server port")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO", description="Logging level"
    )

    # Qdrant Configuration
    qdrant_url: str = Field(
        default="http://localhost:6333",
        description="Qdrant server URL",
        alias="QDRANT_URL",
    )
    qdrant_api_key: str | None = Field(
        default=None,
        description="Qdrant API key (optional)",
        alias="QDRANT_API_KEY",
    )
    collection_name: str = Field(
        default="documents",
        description="Qdrant collection name",
        alias="COLLECTION_NAME",
    )
    vector_size: int = Field(
        default=384,
        description="Embedding vector dimension",
        alias="VECTOR_SIZE",
    )
    distance_metric: Literal["COSINE", "EUCLID", "DOT"] = Field(
        default="COSINE",
        description="Vector distance metric",
        alias="DISTANCE_METRIC",
    )

    # Embedding Configuration
    embedding_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        description="Sentence transformers model name",
        alias="EMBEDDING_MODEL",
    )
    embedding_device: Literal["cpu", "cuda", "mps"] = Field(
        default="cpu",
        description="Device for embeddings (cpu/cuda/mps)",
        alias="EMBEDDING_DEVICE",
    )
    embedding_batch_size: int = Field(
        default=32,
        description="Batch size for embedding generation",
        alias="EMBEDDING_BATCH_SIZE",
    )

    # Chunking Configuration
    chunk_size: int = Field(
        default=512,
        description="Default chunk size in characters",
        alias="CHUNK_SIZE",
    )
    chunk_overlap: int = Field(
        default=50,
        description="Overlap between chunks in characters",
        alias="CHUNK_OVERLAP",
    )
    chunk_strategy: Literal["fixed", "semantic", "recursive"] = Field(
        default="recursive",
        description="Chunking strategy",
        alias="CHUNK_STRATEGY",
    )

    # Search Configuration
    default_top_k: int = Field(
        default=5,
        description="Default number of search results",
        alias="DEFAULT_TOP_K",
    )
    max_top_k: int = Field(
        default=100,
        description="Maximum allowed search results",
        alias="MAX_TOP_K",
    )
    search_score_threshold: float = Field(
        default=0.0,
        description="Minimum similarity score for results",
        alias="SEARCH_SCORE_THRESHOLD",
    )

    # Neo4j Configuration
    neo4j_uri: str = Field(
        default="bolt://localhost:7687",
        description="Neo4j connection URI",
        alias="NEO4J_URI",
    )
    neo4j_user: str = Field(
        default="neo4j",
        description="Neo4j username",
        alias="NEO4J_USER",
    )
    neo4j_password: str = Field(
        default="password",
        description="Neo4j password",
        alias="NEO4J_PASSWORD",
    )
    neo4j_database: str = Field(
        default="neo4j",
        description="Neo4j database name",
        alias="NEO4J_DATABASE",
    )

    # Code Embedding Configuration
    code_embedding_model: str = Field(
        default="microsoft/unixcoder-base",
        description="Code embedding model name",
        alias="CODE_EMBEDDING_MODEL",
    )
    code_vector_size: int = Field(
        default=1024,
        description="Code embedding vector dimension",
        alias="CODE_VECTOR_SIZE",
    )
    code_collection_name: str = Field(
        default="code_repos",
        description="Qdrant collection for code embeddings",
        alias="CODE_COLLECTION_NAME",
    )

    # LLM Configuration
    llm_provider: str = Field(
        default="chat-completions",
        description="LLM provider type (chat-completions, ollama)",
        alias="LLM_PROVIDER",
    )
    llm_model: str = Field(
        default="glm-latest",
        description="LLM model name",
        alias="LLM_MODEL",
    )
    llm_api_url: str = Field(
        default="https://grid.ai.juspay.net/v1",
        description="LLM API base URL",
        alias="LLM_API_URL",
    )
    llm_api_key: str | None = Field(
        default=None,
        description="LLM API key (optional for local models)",
        alias="LLM_API_KEY",
    )
    llm_temperature: float = Field(
        default=0.7,
        description="Default LLM temperature",
        alias="LLM_TEMPERATURE",
    )
    llm_max_tokens: int = Field(
        default=2000,
        description="Default max tokens for LLM responses",
        alias="LLM_MAX_TOKENS",
    )
    llm_timeout: float = Field(
        default=120.0,
        description="LLM request timeout in seconds",
        alias="LLM_TIMEOUT",
    )

    # User Configuration
    user_name: str = Field(
        default="User",
        description="Name of the user for personalization",
        alias="USER_NAME",
    )

    # Redis Configuration (for session persistence)
    redis_url: str = Field(
        default="redis://localhost:6379",
        description="Redis URL for session persistence",
        alias="REDIS_URL",
    )
    redis_session_db: int = Field(
        default=1,
        description="Redis database number for session state",
        alias="REDIS_SESSION_DB",
    )

    # Persistence Configuration
    persistence_enabled: bool = Field(
        default=True,
        description="Enable session persistence",
        alias="PERSISTENCE_ENABLED",
    )
    checkpoint_interval_seconds: int = Field(
        default=30,
        description="Auto-checkpoint interval in seconds",
        alias="CHECKPOINT_INTERVAL_SECONDS",
    )
    sync_interval_seconds: int = Field(
        default=30,
        description="Redis to PostgreSQL sync interval in seconds",
        alias="SYNC_INTERVAL_SECONDS",
    )


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance.

    Returns:
        Settings: Application settings singleton.
    """
    return Settings()
