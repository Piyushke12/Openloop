"""Hybrid retrieval service for code repositories.

Combines semantic search (Qdrant) with graph expansion (Neo4j)
for enhanced code context retrieval.
"""

from dataclasses import dataclass
from typing import Any

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger
from app.db.neo4j_client import Neo4jManager
from app.db.qdrant_client import QdrantManager
from app.services.code_embedding_service import get_code_embedding_service

logger = get_logger(__name__)


@dataclass
class RetrievedContext:
    """Result of hybrid retrieval."""
    query: str
    primary_results: list[dict[str, Any]]
    expanded_results: list[dict[str, Any]]
    combined_context: str
    total_tokens_estimate: int


class HybridRetriever(LoggerMixin):
    """Hybrid retriever combining vector search and graph traversal.

    Retrieval strategy:
    1. Embed query using code embedding model
    2. Semantic search in Qdrant for top-k matches
    3. Expand context via Neo4j graph relationships
    4. Fetch full code for expanded results
    5. Assemble combined context for LLM
    """

    def __init__(
        self,
        settings: Settings | None = None,
        qdrant_manager: QdrantManager | None = None,
        neo4j_manager: Neo4jManager | None = None,
    ) -> None:
        """Initialize hybrid retriever.

        Args:
            settings: Optional settings instance.
            qdrant_manager: Optional Qdrant manager.
            neo4j_manager: Optional Neo4j manager.
        """
        self.settings = settings or get_settings()
        self._qdrant = qdrant_manager
        self._neo4j = neo4j_manager

    @property
    def qdrant(self) -> QdrantManager:
        """Get Qdrant manager."""
        if self._qdrant is None:
            raise RuntimeError("Qdrant manager not set")
        return self._qdrant

    @property
    def neo4j(self) -> Neo4jManager:
        """Get Neo4j manager."""
        if self._neo4j is None:
            raise RuntimeError("Neo4j manager not set")
        return self._neo4j

    def set_managers(
        self,
        qdrant_manager: QdrantManager,
        neo4j_manager: Neo4jManager,
    ) -> "HybridRetriever":
        """Set the database managers.

        Args:
            qdrant_manager: Qdrant manager instance.
            neo4j_manager: Neo4j manager instance.

        Returns:
            Self for chaining.
        """
        self._qdrant = qdrant_manager
        self._neo4j = neo4j_manager
        return self

    async def retrieve(
        self,
        query: str,
        repository_id: str | None = None,
        top_k: int = 5,
        expansion_depth: int = 1,
        max_expanded: int = 10,
        score_threshold: float = 0.3,
    ) -> RetrievedContext:
        """Retrieve code context for a query.

        Args:
            query: Natural language query about code.
            repository_id: Optional repository filter.
            top_k: Number of primary results from semantic search.
            expansion_depth: Depth for graph expansion.
            max_expanded: Maximum expanded results.
            score_threshold: Minimum similarity score.

        Returns:
            RetrievedContext with primary and expanded results.
        """
        self.logger.info(f"Retrieving context for: {query[:50]}...")

        # Step 1: Embed the query
        embedding_service = get_code_embedding_service()
        query_vector = await embedding_service.encode(query)
        query_vector_list = query_vector.tolist()

        # Step 2: Semantic search in Qdrant
        primary_results = await self.qdrant.use_code_collection().search(
            query_vector=query_vector_list,
            top_k=top_k,
            score_threshold=score_threshold,
            repository_id=repository_id,
        )

        if not primary_results:
            self.logger.info("No primary results found")
            return RetrievedContext(
                query=query,
                primary_results=[],
                expanded_results=[],
                combined_context="No relevant code found.",
                total_tokens_estimate=0,
            )

        self.logger.info(f"Found {len(primary_results)} primary results")

        # Step 3: Graph expansion via Neo4j
        expanded_results = []
        primary_ids = [str(r.id) for r in primary_results]

        try:
            # Get related functions via CALLS relationships
            expanded = await self.neo4j.expand_context_by_calls(
                function_ids=primary_ids,
                depth=expansion_depth,
            )

            # Fetch full details for expanded results from Qdrant
            expanded_qdrant_ids = [
                r.get("qdrant_id") for r in expanded
                if r.get("qdrant_id")
            ][:max_expanded]

            if expanded_qdrant_ids:
                expanded_vectors = await self.qdrant.get_vectors_by_ids(
                    ids=expanded_qdrant_ids,
                )
                expanded_results = [
                    {
                        "id": v["id"],
                        "score": 0.0,  # Expanded results don't have direct scores
                        "payload": v["payload"],
                        "source": "graph_expansion",
                    }
                    for v in expanded_vectors
                ]

            self.logger.info(f"Expanded to {len(expanded_results)} additional results")

        except Exception as e:
            self.logger.warning(f"Graph expansion failed: {e}")

        # Step 4: Assemble combined context
        combined_context = self._assemble_context(
            query=query,
            primary_results=primary_results,
            expanded_results=expanded_results,
        )

        # Estimate token count (rough: ~4 chars per token)
        total_tokens = len(combined_context) // 4

        return RetrievedContext(
            query=query,
            primary_results=self._format_results(primary_results),
            expanded_results=expanded_results,
            combined_context=combined_context,
            total_tokens_estimate=total_tokens,
        )

    async def retrieve_for_chat(
        self,
        query: str,
        repository_id: str | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> str:
        """Retrieve context formatted for LLM chat.

        Args:
            query: User query.
            repository_id: Optional repository filter.
            conversation_history: Optional conversation history.

        Returns:
            Formatted context string for LLM.
        """
        context = await self.retrieve(
            query=query,
            repository_id=repository_id,
        )

        if not context.primary_results and not context.expanded_results:
            return ""

        # Build system context
        context_parts = [
            "## Relevant Code Context\n",
            "The following code snippets are relevant to the user's query:\n",
        ]

        if context.primary_results:
            context_parts.append("\n### Directly Relevant Code:\n")
            for i, result in enumerate(context.primary_results, 1):
                payload = result.get("payload", {})
                context_parts.append(f"\n**{i}. {payload.get('full_name', 'Unknown')}**\n")
                if payload.get("signature"):
                    context_parts.append(f"```{payload.get('language', '')}\n{payload.get('signature')}\n```\n")
                context_parts.append(f"```{payload.get('language', '')}\n{payload.get('text', '')}\n```\n")

        if context.expanded_results:
            context_parts.append("\n### Related Code (via call graph):\n")
            for i, result in enumerate(context.expanded_results, 1):
                payload = result.get("payload", {})
                context_parts.append(f"\n**{payload.get('full_name', 'Unknown')}**\n")
                context_parts.append(f"```{payload.get('language', '')}\n{payload.get('text', '')}\n```\n")

        return "\n".join(context_parts)

    def _format_results(self, results: list[Any]) -> list[dict[str, Any]]:
        """Format search results for output.

        Args:
            results: Raw search results.

        Returns:
            Formatted result dictionaries.
        """
        formatted = []
        for result in results:
            formatted.append({
                "id": str(result.id),
                "score": result.score,
                "payload": result.payload,
                "source": "semantic_search",
            })
        return formatted

    def _assemble_context(
        self,
        query: str,
        primary_results: list[Any],
        expanded_results: list[dict[str, Any]],
    ) -> str:
        """Assemble combined context string.

        Args:
            query: Original query.
            primary_results: Primary search results.
            expanded_results: Expanded results from graph.

        Returns:
            Combined context string.
        """
        parts = [
            f"Query: {query}\n",
            "=" * 50 + "\n",
            "PRIMARY RESULTS (semantic search):\n",
        ]

        for i, result in enumerate(primary_results, 1):
            payload = result.payload or {}
            parts.append(f"\n{i}. {payload.get('full_name', 'Unknown')}")
            parts.append(f"   Score: {result.score:.3f}")
            parts.append(f"   File: {payload.get('file_path', 'N/A')}")
            parts.append(f"   Lines: {payload.get('line_start', 0)}-{payload.get('line_end', 0)}")

            if payload.get("docstring"):
                parts.append(f"   Doc: {payload.get('docstring')[:100]}...")

            code = payload.get("text", "")
            if len(code) > 500:
                code = code[:500] + "... (truncated)"
            parts.append(f"   Code:\n   {code}")

        if expanded_results:
            parts.append("\n" + "=" * 50 + "\n")
            parts.append("EXPANDED RESULTS (via code graph):\n")

            for i, result in enumerate(expanded_results, 1):
                payload = result.get("payload", {})
                parts.append(f"\n{i}. {payload.get('full_name', 'Unknown')}")
                parts.append(f"   File: {payload.get('file_path', 'N/A')}")

                code = payload.get("text", "")
                if len(code) > 500:
                    code = code[:500] + "... (truncated)"
                parts.append(f"   Code:\n   {code}")

        return "\n".join(parts)


# Singleton accessor
_hybrid_retriever: HybridRetriever | None = None


def get_hybrid_retriever() -> HybridRetriever:
    """Get or create the hybrid retriever singleton.

    Returns:
        HybridRetriever instance.
    """
    global _hybrid_retriever
    if _hybrid_retriever is None:
        _hybrid_retriever = HybridRetriever()
    return _hybrid_retriever
