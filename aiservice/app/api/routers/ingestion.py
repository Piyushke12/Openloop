"""Document ingestion endpoints.

Handles document upload, chunking, embedding, and storage.
"""

from fastapi import APIRouter, HTTPException, status, UploadFile, File, Form
from typing import Optional

from app.api.dependencies import IngestionServiceDep, QdrantDep
from app.core.logging import get_logger
from app.db.qdrant_client import QdrantManager
from app.models.requests import IngestBatchRequest, IngestDocumentRequest
from app.models.responses import IngestBatchResponse, IngestResponse
from app.models.responses import CollectionStats as CollectionStatsResponse
from app.services.ingestion_service import IngestionService
from app.services.pdf_service import PDFService

logger = get_logger(__name__)

router = APIRouter(prefix="/ingest", tags=["Ingestion"])


@router.post(
    "",
    response_model=IngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a document",
    description="""
    Ingest a single document into the vector store.

    The document will be:
    1. Chunked using the configured strategy
    2. Embedded using the configured model
    3. Stored in Qdrant with metadata

    Returns details about the created chunks.
    """,
)
async def ingest_document(
    request: IngestDocumentRequest,
    ingestion_service: IngestionServiceDep,
    qdrant: QdrantDep,
) -> IngestResponse:
    """Ingest a single document.

    Args:
        request: Document ingestion request.
        ingestion_service: Ingestion service instance.
        qdrant: Qdrant manager instance.

    Returns:
        IngestResponse with chunk details.

    Raises:
        HTTPException: If ingestion fails.
    """
    logger.info(f"Ingestion request: source={request.source}")

    try:
        # Inject Qdrant manager into service
        service = IngestionService(
            settings=ingestion_service.settings,
            qdrant=qdrant,
        )

        result = await service.ingest_document(request)

        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.message,
            )

        return result

    except ValueError as e:
        logger.error(f"Validation error during ingestion: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception as e:
        logger.error(f"Unexpected error during ingestion: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal error during document ingestion",
        ) from e


@router.post(
    "/batch",
    response_model=IngestBatchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest multiple documents",
    description="""
    Ingest multiple documents in a single batch request.

    Each document is processed independently and results
    are aggregated in the response.
    """,
)
async def ingest_batch(
    request: IngestBatchRequest,
    ingestion_service: IngestionServiceDep,
    qdrant: QdrantDep,
) -> IngestBatchResponse:
    """Ingest multiple documents in a batch.

    Args:
        request: Batch ingestion request.
        ingestion_service: Ingestion service instance.
        qdrant: Qdrant manager instance.

    Returns:
        IngestBatchResponse with aggregated results.
    """
    logger.info(f"Batch ingestion request: {len(request.documents)} documents")

    results: list[IngestResponse] = []
    errors: list[dict] = []
    successful = 0
    failed = 0

    # Inject Qdrant manager into service
    service = IngestionService(
        settings=ingestion_service.settings,
        qdrant=qdrant,
    )

    for idx, doc_request in enumerate(request.documents):
        try:
            # Apply default dataset if not specified
            if doc_request.dataset_id is None and request.dataset_id is not None:
                doc_request.dataset_id = request.dataset_id

            result = await service.ingest_document(doc_request)
            results.append(result)

            if result.success:
                successful += 1
            else:
                failed += 1
                errors.append({
                    "index": idx,
                    "document_id": result.document_id,
                    "error": result.message,
                })

        except Exception as e:
            logger.error(f"Error ingesting document {idx}: {e}")
            failed += 1
            errors.append({
                "index": idx,
                "error": str(e),
            })

    return IngestBatchResponse(
        success=failed == 0,
        total_documents=len(request.documents),
        successful=successful,
        failed=failed,
        results=results,
        errors=errors,
    )


@router.get(
    "/stats",
    response_model=CollectionStatsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get collection statistics",
    description="Returns statistics about the vector collection.",
)
async def get_collection_stats(
    qdrant: QdrantDep,
) -> CollectionStatsResponse:
    """Get collection statistics.

    Args:
        qdrant: Qdrant manager instance.

    Returns:
        CollectionStats with vector count and configuration.
    """
    return await qdrant.get_collection_stats()


@router.delete(
    "/document/{document_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a document",
    description="Delete all chunks associated with a document ID.",
)
async def delete_document(
    document_id: str,
    qdrant: QdrantDep,
) -> dict[str, str]:
    """Delete all vectors for a document.

    Args:
        document_id: The document ID to delete.
        qdrant: Qdrant manager instance.

    Returns:
        Confirmation message.
    """
    logger.info(f"Delete request for document: {document_id}")

    try:
        deleted = await qdrant.delete_by_document_id(document_id)
        return {
            "status": "success",
            "document_id": document_id,
            "vectors_deleted": str(deleted),
        }
    except Exception as e:
        logger.error(f"Error deleting document {document_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete document: {str(e)}",
        ) from e


@router.delete(
    "/dataset/{dataset_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a dataset",
    description="Delete all chunks associated with a dataset ID.",
)
async def delete_dataset(
    dataset_id: str,
    qdrant: QdrantDep,
) -> dict[str, str]:
    """Delete all vectors for a dataset.

    Args:
        dataset_id: The dataset ID to delete.
        qdrant: Qdrant manager instance.

    Returns:
        Confirmation message.
    """
    logger.info(f"Delete request for dataset: {dataset_id}")

    try:
        deleted = await qdrant.delete_by_dataset(dataset_id)
        return {
            "status": "success",
            "dataset_id": dataset_id,
            "vectors_deleted": str(deleted),
        }
    except Exception as e:
        logger.error(f"Error deleting dataset {dataset_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete dataset: {str(e)}",
        ) from e


@router.post(
    "/pdf",
    response_model=IngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a PDF document",
    description="""
    Upload and ingest a PDF file into the vector store.

    The PDF will be:
    1. Extracted to text
    2. Chunked using the configured strategy
    3. Embedded using the configured model
    4. Stored in Qdrant with metadata

    Returns details about the created chunks.
    """,
)
async def ingest_pdf(
    file: UploadFile = File(..., description="PDF file to ingest"),
    dataset_id: Optional[str] = Form(None, description="Dataset ID to associate with"),
    ingestion_service: IngestionServiceDep = None,
    qdrant: QdrantDep = None,
) -> IngestResponse:
    """Ingest a PDF document.

    Args:
        file: PDF file upload.
        dataset_id: Optional dataset ID.
        ingestion_service: Ingestion service instance.
        qdrant: Qdrant manager instance.

    Returns:
        IngestResponse with chunk details.

    Raises:
        HTTPException: If ingestion fails.
    """
    logger.info(f"PDF ingestion request: filename={file.filename}, dataset={dataset_id}")

    # Validate file type
    if not file.filename or not file.filename.lower().endswith('.pdf'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are allowed",
        )

    try:
        # Read PDF content
        pdf_content = await file.read()

        # Extract text from PDF
        pdf_service = PDFService()
        text = await pdf_service.extract_text(pdf_content)

        if not text or not text.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not extract text from PDF",
            )

        logger.info(f"PDF extracted: {len(text)} characters from {file.filename}")

        # Create ingestion request
        request = IngestDocumentRequest(
            content=text,
            source=file.filename,
            dataset_id=dataset_id,
        )

        # Inject Qdrant manager into service
        service = IngestionService(
            settings=ingestion_service.settings,
            qdrant=qdrant,
        )

        result = await service.ingest_document(request)

        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.message,
            )

        return result

    except ValueError as e:
        logger.error(f"Validation error during PDF ingestion: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception as e:
        logger.error(f"Unexpected error during PDF ingestion: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal error during PDF processing",
        ) from e
    finally:
        await file.close()
