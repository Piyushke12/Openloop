"""Semantic code search tool."""

from typing import TYPE_CHECKING

from app.tools.base import BaseTool
from app.services.hybrid_retriever_service import get_hybrid_retriever
from app.core.logging import get_logger

if TYPE_CHECKING:
    from app.db.qdrant_client import QdrantManager
    from app.db.neo4j_client import Neo4jManager

logger = get_logger(__name__)


class SearchCodeTool(BaseTool):
    """Search code repository using semantic search."""

    def __init__(self, qdrant: "QdrantManager", neo4j: "Neo4jManager"):
        self.qdrant = qdrant
        self.neo4j = neo4j

    @property
    def name(self) -> str:
        return "search_code"

    @property
    def description(self) -> str:
        return """Search for code in this repository using semantic similarity.

WHEN TO USE: When you need to find functions, classes, or code patterns related to a concept.

WHAT IT RETURNS: Up to 5 code snippets with file paths, function names, and source code.

IMPORTANT:
- Start with broad queries like "main entry point" or "configuration"
- Use 2-3 searches maximum before answering with available information
- If no results, try different keywords before giving up

EXAMPLES:
- "How does authentication work?" → search for "authentication login user"
- "What is this project?" → search for "main entry point setup"
"""

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Natural language search query describing the code to find",
                },
                "top_k": {
                    "type": "integer",
                    "description": "Number of results to return (default: 5)",
                    "default": 5,
                },
            },
            "required": ["query"],
        }

    async def execute(
        self,
        repository_id: str,
        query: str,
        top_k: int = 5,
        **kwargs,
    ) -> str:
        """Execute semantic code search."""
        retriever = get_hybrid_retriever()
        retriever.set_managers(self.qdrant, self.neo4j)

        result = await retriever.retrieve(
            query=query,
            repository_id=repository_id,
            top_k=top_k,
            score_threshold=0.3,
        )

        if not result.primary_results:
            return "No code found matching the query. Try different keywords (e.g., 'main', 'config', 'setup')."

        output = []
        for i, r in enumerate(result.primary_results, 1):
            payload = r.get("payload", {})
            code = payload.get("text", "")[:500]  # Truncate for token efficiency
            output.append(
                f"[{i}] {payload.get('full_name', 'unknown')}\n"
                f"File: {payload.get('file_path', 'N/A')}:{payload.get('line_start', 0)}\n"
                f"Score: {r.get('score', 0):.2f}\n"
                f"```{payload.get('language', '')}\n{code}\n```"
            )

        return "\n\n".join(output)
