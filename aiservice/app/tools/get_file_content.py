"""File content retrieval tool."""

from typing import TYPE_CHECKING

from app.tools.base import BaseTool
from app.core.logging import get_logger

if TYPE_CHECKING:
    from app.db.qdrant_client import QdrantManager

logger = get_logger(__name__)


class GetFileContentTool(BaseTool):
    """Retrieve full file contents from repository."""

    def __init__(self, qdrant: "QdrantManager"):
        self.qdrant = qdrant

    @property
    def name(self) -> str:
        return "get_file_content"

    @property
    def description(self) -> str:
        return """Retrieve the content of a specific file from the repository.

WHEN TO USE: When you need to see the complete implementation of a file found via search_code.

WHAT IT RETURNS: File content (truncated to 2000 chars for large files).

IMPORTANT:
- Use search_code first to find relevant files
- Provide the exact file path from search results
- Only retrieve files when you need more context than search provides

EXAMPLE:
- Found "auth.py" in search → use get_file_content with file_path="src/auth.py"
"""

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Path to the file (e.g., 'src/services/auth.py')",
                },
            },
            "required": ["file_path"],
        }

    async def execute(
        self,
        repository_id: str,
        file_path: str,
        **kwargs,
    ) -> str:
        """Retrieve file content from Qdrant."""
        from qdrant_client.models import Filter, FieldCondition, MatchValue

        # Search for all chunks belonging to this file
        filter_condition = Filter(
            must=[
                FieldCondition(key="repository_id", match=MatchValue(value=repository_id)),
                FieldCondition(key="file_path", match=MatchValue(value=file_path)),
            ]
        )

        results = await self.qdrant.client.scroll(
            collection_name=self.qdrant.settings.code_collection_name,
            scroll_filter=filter_condition,
            limit=100,
            with_payload=True,
        )

        if not results[0]:
            return f"File not found in index: {file_path}. Use search_code to find available files."

        # Combine chunks by line order
        chunks = sorted(results[0], key=lambda x: x.payload.get("line_start", 0))
        content = "\n".join(chunk.payload.get("text", "") for chunk in chunks)

        # Truncate large files for token efficiency
        if len(content) > 2000:
            content = content[:2000] + "\n... (truncated, file is larger)"

        return f"File: `{file_path}`\n```\n{content}\n```"
