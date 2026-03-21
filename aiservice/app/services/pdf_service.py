"""PDF text extraction service."""

import io
from pypdf import PdfReader

from app.core.logging import get_logger

logger = get_logger(__name__)


class PDFService:
    """Service for extracting text from PDF files."""

    async def extract_text(self, pdf_content: bytes) -> str:
        """Extract text from PDF bytes.

        Args:
            pdf_content: Raw PDF file bytes.

        Returns:
            Extracted text content.

        Raises:
            ValueError: If PDF cannot be read.
        """
        try:
            pdf_file = io.BytesIO(pdf_content)
            reader = PdfReader(pdf_file)

            text_parts = []
            total_pages = len(reader.pages)

            logger.info(f"Processing PDF with {total_pages} pages")

            for page_num, page in enumerate(reader.pages, 1):
                try:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)
                    logger.debug(f"Extracted page {page_num}/{total_pages}")
                except Exception as e:
                    logger.warning(f"Failed to extract page {page_num}: {e}")
                    continue

            full_text = "\n\n".join(text_parts)
            logger.info(f"PDF extraction complete: {len(full_text)} characters")

            return full_text

        except Exception as e:
            logger.error(f"Failed to extract text from PDF: {e}")
            raise ValueError(f"Could not read PDF file: {str(e)}") from e
