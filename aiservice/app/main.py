"""FastAPI application entry point.

Initializes the AI service with all routers and middleware.
"""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers import chat, health, ingestion, rag, repository
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.db.qdrant_client import QdrantManager
from app.db.neo4j_client import Neo4jManager
from app.services.embedding_service import get_embedding_service

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Application lifespan manager.

    Handles startup and shutdown events:
    - Startup: Load embedding model, verify connections
    - Shutdown: Cleanup resources
    """
    # Startup
    setup_logging()
    settings = get_settings()

    # Pre-load embedding model to avoid cold start on first request
    logger.info("Loading embedding model...")
    embedding_service = get_embedding_service()
    _ = embedding_service.model  # Force model loading

    # Connect to Qdrant and verify connection
    logger.info("Connecting to Qdrant...")
    qdrant_manager = QdrantManager(settings)
    try:
        await qdrant_manager.connect()
        logger.info("Qdrant connection verified")
    except Exception as e:
        logger.error(f"Failed to connect to Qdrant: {e}")
        raise

    # Connect to Neo4j and verify connection
    logger.info("Connecting to Neo4j...")
    neo4j_manager = Neo4jManager(settings)
    try:
        await neo4j_manager.connect()
        logger.info("Neo4j connection verified")
    except Exception as e:
        logger.warning(f"Neo4j connection failed (optional for document RAG): {e}")

    yield

    # Shutdown
    logger.info("Shutting down AI service...")
    await qdrant_manager.close()
    await neo4j_manager.close()


def create_application() -> FastAPI:
    """Create and configure the FastAPI application.

    Returns:
        Configured FastAPI app with all routers and middleware.
    """
    settings = get_settings()

    app = FastAPI(
        title="AI Service",
        description="""
        Modular AI Platform - AI Service API

        Provides RAG (Retrieval-Augmented Generation) capabilities:
        - Document ingestion with chunking and embedding
        - Semantic search over ingested documents
        - LLM-powered chat completion
        - Health monitoring

        ## Features

        ### Ingestion
        - Text document ingestion
        - Configurable chunking strategies
        - Batch ingestion support
        - Metadata preservation

        ### Search
        - Semantic vector search
        - Metadata filtering
        - Score thresholds
        - Context retrieval

        ### Chat
        - LLM-powered chat completion
        - Configurable temperature and max tokens
        """,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Configure for production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include routers
    app.include_router(health.router)
    app.include_router(ingestion.router)
    app.include_router(rag.router)
    app.include_router(chat.router)
    app.include_router(repository.router)

    return app


# Application instance
app = create_application()


@app.get("/")
async def root() -> dict[str, str]:
    """Root endpoint.

    Returns:
        Service information.
    """
    settings = get_settings()
    return {
        "service": "ai-service",
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health",
    }
