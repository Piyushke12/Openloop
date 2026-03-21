"""Graph relationship tool for finding related code entities."""

from typing import TYPE_CHECKING

from app.tools.base import BaseTool
from app.core.logging import get_logger

if TYPE_CHECKING:
    from app.db.neo4j_client import Neo4jManager

logger = get_logger(__name__)


class FindRelatedTool(BaseTool):
    """Find related entities via Neo4j code graph."""

    def __init__(self, neo4j: "Neo4jManager"):
        self.neo4j = neo4j

    @property
    def name(self) -> str:
        return "find_related"

    @property
    def description(self) -> str:
        return (
            "Find related functions or classes via the code relationship graph. "
            "Use this to discover what a function calls (dependencies), what calls it (callers), "
            "or what it contains (for classes). Helps understand code flow and relationships."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "entity_name": {
                    "type": "string",
                    "description": "Name of the function or class to find relations for",
                },
                "relation_type": {
                    "type": "string",
                    "enum": ["calls", "called_by", "contains"],
                    "description": "Type of relationship to find",
                },
            },
            "required": ["entity_name"],
        }

    async def execute(
        self,
        repository_id: str,
        entity_name: str,
        relation_type: str = "calls",
        **kwargs,
    ) -> str:
        """Find related entities via graph traversal."""
        if relation_type == "calls":
            # Find what this function calls
            query = """
            MATCH (r:Repository {id: $repo_id})-[:CONTAINS]->(:File)-[:CONTAINS]->(f:Function {name: $entity_name})
            MATCH (f)-[:CALLS]->(callee:Function)
            RETURN callee.name as name, callee.full_name as full_name, callee.file_path as file_path
            """
        elif relation_type == "called_by":
            # Find what calls this function
            query = """
            MATCH (r:Repository {id: $repo_id})-[:CONTAINS]->(:File)-[:CONTAINS]->(f:Function {name: $entity_name})
            MATCH (caller:Function)-[:CALLS]->(f)
            RETURN caller.name as name, caller.full_name as full_name, caller.file_path as file_path
            """
        elif relation_type == "contains":
            # Find methods in a class
            query = """
            MATCH (r:Repository {id: $repo_id})-[:CONTAINS]->(:File)-[:CONTAINS]->(c:Class {name: $entity_name})
            MATCH (c)-[:HAS_METHOD]->(m:Function)
            RETURN m.name as name, m.full_name as full_name, m.signature as signature
            """
        else:
            return f"Unknown relation_type: {relation_type}. Use 'calls', 'called_by', or 'contains'."

        related = await self.neo4j.execute_query(query, {
            "repo_id": repository_id,
            "entity_name": entity_name,
        })

        if not related:
            return f"No {relation_type} relationships found for: {entity_name}"

        output = [f"Entities that **{relation_type}** `{entity_name}`:"]
        for entity in related:
            output.append(f"  - `{entity.get('name')}`")
            if entity.get("full_name"):
                output.append(f"    Full name: `{entity.get('full_name')}`")
            if entity.get("file_path"):
                output.append(f"    at `{entity.get('file_path')}`")

        return "\n".join(output)
