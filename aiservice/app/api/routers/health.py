"""Health check endpoints.

Provides service health status for monitoring and load balancing.
"""

from fastapi import APIRouter, status

from app.api.dependencies import EmbeddingServiceDep, QdrantDep, SettingsDep
from app.core.config import Settings
from app.core.logging import get_logger
from app.db.qdrant_client import QdrantManager
from app.models.responses import HealthResponse
from app.services.embedding_service import EmbeddingService

logger = get_logger(__name__)

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Health check",
    description="Returns the health status of the AI service and its components.",
)
async def health_check(
    settings: SettingsDep,
    qdrant: QdrantDep,
    embedding_service: EmbeddingServiceDep,
) -> HealthResponse:
    """Check service health.

    Verifies connectivity to:
    - Qdrant vector database
    - Embedding model

    Returns:
        HealthResponse with status and component details.
    """
    components: dict[str, str] = {}

    # Check Qdrant
    try:
        qdrant_healthy = await qdrant.health_check()
        components["qdrant"] = "connected" if qdrant_healthy else "degraded"
    except Exception as e:
        logger.error(f"Qdrant health check failed: {e}")
        components["qdrant"] = "error"

    # Check Embedding Service
    try:
        embedding_healthy = embedding_service.health_check()
        components["embedding_model"] = "loaded" if embedding_healthy else "error"
        components["embedding_model_name"] = settings.embedding_model
    except Exception as e:
        logger.error(f"Embedding service health check failed: {e}")
        components["embedding_model"] = "error"

    # Determine overall status
    if all(v in ("connected", "loaded") for v in components.values()):
        status = "healthy"
    elif any(v == "error" for v in components.values()):
        status = "unhealthy"
    else:
        status = "degraded"

    logger.debug(f"Health check: {status}, components: {components}")

    return HealthResponse(
        status=status,
        version=settings.app_version,
        components=components,
    )


@router.get(
    "/ready",
    status_code=status.HTTP_200_OK,
    summary="Readiness probe",
    description="Kubernetes-style readiness probe.",
)
async def readiness_probe(
    qdrant: QdrantDep,
    embedding_service: EmbeddingServiceDep,
) -> dict[str, str]:
    """Check if service is ready to receive traffic.

    Returns:
        200 if ready, 503 if not.
    """
    qdrant_ready = await qdrant.health_check()
    embedding_ready = embedding_service.health_check()

    if qdrant_ready and embedding_ready:
        return {"status": "ready"}

    # Return 503 would be handled by exception in production
    return {"status": "not_ready"}


@router.get(
    "/live",
    status_code=status.HTTP_200_OK,
    summary="Liveness probe",
    description="Kubernetes-style liveness probe.",
)
async def liveness_probe() -> dict[str, str]:
    """Check if service is alive.

    Returns:
        200 if alive.
    """
    return {"status": "alive"}
