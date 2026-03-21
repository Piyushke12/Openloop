"""Neo4j graph database client.

Provides a high-level interface for interacting with Neo4j,
including connection management, constraint setup, and graph operations.
"""

from typing import Any, AsyncIterator

from neo4j import AsyncGraphDatabase, AsyncDriver, AsyncSession

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger

logger = get_logger(__name__)


class Neo4jManager(LoggerMixin):
    """Manager for Neo4j graph database operations.

    Handles connection management, constraint setup, and all
    graph operations (create, query, delete).
    """

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize Neo4j manager.

        Args:
            settings: Optional settings instance. Uses global if not provided.
        """
        self.settings = settings or get_settings()
        self._driver: AsyncDriver | None = None

    @property
    def driver(self) -> AsyncDriver:
        """Get the Neo4j driver instance.

        Returns:
            AsyncDriver: The async Neo4j driver.

        Raises:
            RuntimeError: If driver not initialized.
        """
        if self._driver is None:
            raise RuntimeError("Neo4j driver not initialized. Use async context manager.")
        return self._driver

    async def __aenter__(self) -> "Neo4jManager":
        """Async context manager entry."""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit."""
        await self.close()

    async def connect(self) -> None:
        """Initialize connection to Neo4j server."""
        if self._driver is not None:
            return

        self.logger.info(
            f"Connecting to Neo4j at {self.settings.neo4j_uri} "
            f"(database: {self.settings.neo4j_database})"
        )

        try:
            self._driver = AsyncGraphDatabase.driver(
                self.settings.neo4j_uri,
                auth=(self.settings.neo4j_user, self.settings.neo4j_password),
            )

            # Verify connection
            await self._driver.verify_connectivity()
            self.logger.info("Successfully connected to Neo4j")

            # Ensure constraints exist
            await self._ensure_constraints()

        except Exception as e:
            self.logger.error(f"Failed to connect to Neo4j: {e}")
            raise

    async def close(self) -> None:
        """Close connection to Neo4j server."""
        if self._driver is not None:
            self.logger.info("Closing Neo4j connection")
            await self._driver.close()
            self._driver = None

    def _get_session(self) -> AsyncSession:
        """Get a new database session.

        Returns:
            AsyncSession: A new async session.
        """
        return self._driver.session(database=self.settings.neo4j_database)  # type: ignore

    async def _ensure_constraints(self) -> None:
        """Ensure required constraints and indexes exist.

        Creates uniqueness constraints and indexes for efficient lookups.
        """
        constraints = [
            "CREATE CONSTRAINT repo_id IF NOT EXISTS FOR (r:Repository) REQUIRE r.id IS UNIQUE",
            "CREATE CONSTRAINT file_id IF NOT EXISTS FOR (f:File) REQUIRE f.id IS UNIQUE",
            "CREATE CONSTRAINT func_id IF NOT EXISTS FOR (f:Function) REQUIRE f.id IS UNIQUE",
            "CREATE CONSTRAINT class_id IF NOT EXISTS FOR (c:Class) REQUIRE c.id IS UNIQUE",
            "CREATE CONSTRAINT module_id IF NOT EXISTS FOR (m:Module) REQUIRE m.id IS UNIQUE",
        ]

        indexes = [
            "CREATE INDEX func_name IF NOT EXISTS FOR (f:Function) ON (f.name)",
            "CREATE INDEX func_fullname IF NOT EXISTS FOR (f:Function) ON (f.full_name)",
            "CREATE INDEX class_name IF NOT EXISTS FOR (c:Class) ON (c.name)",
            "CREATE INDEX file_path IF NOT EXISTS FOR (f:File) ON (f.path)",
            "CREATE INDEX repo_name IF NOT EXISTS FOR (r:Repository) ON (r.name)",
        ]

        async with self._get_session() as session:
            for constraint in constraints:
                try:
                    await session.run(constraint)
                except Exception as e:
                    # Constraint might already exist, which is fine
                    self.logger.debug(f"Constraint creation note: {e}")

            for index in indexes:
                try:
                    await session.run(index)
                except Exception as e:
                    self.logger.debug(f"Index creation note: {e}")

        self.logger.info("Neo4j constraints and indexes verified")

    async def execute_query(
        self,
        query: str,
        parameters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Execute a Cypher query and return results.

        Args:
            query: Cypher query string.
            parameters: Query parameters.

        Returns:
            List of result records as dictionaries.
        """
        async with self._get_session() as session:
            result = await session.run(query, parameters or {})
            records = await result.data()
            return records

    async def execute_write(
        self,
        query: str,
        parameters: dict[str, Any] | None = None,
    ) -> None:
        """Execute a write query (CREATE, MERGE, DELETE, etc.).

        Args:
            query: Cypher query string.
            parameters: Query parameters.
        """
        async with self._get_session() as session:
            await session.run(query, parameters or {})

    # Repository operations
    async def create_repository(
        self,
        repo_id: str,
        name: str,
        url: str,
        description: str | None = None,
        languages: list[str] | None = None,
    ) -> None:
        """Create a Repository node.

        Args:
            repo_id: Unique repository identifier.
            name: Repository name (e.g., "facebook/react").
            url: Repository URL.
            description: Optional description.
            languages: List of programming languages used.
        """
        query = """
        MERGE (r:Repository {id: $repo_id})
        SET r.name = $name,
            r.url = $url,
            r.description = $description,
            r.languages = $languages,
            r.created_at = datetime()
        """
        await self.execute_write(query, {
            "repo_id": repo_id,
            "name": name,
            "url": url,
            "description": description,
            "languages": languages or [],
        })

    async def delete_repository(self, repo_id: str) -> None:
        """Delete a repository and all its related nodes.

        Args:
            repo_id: Repository ID to delete.
        """
        query = """
        MATCH (r:Repository {id: $repo_id})
        OPTIONAL MATCH (r)-[:CONTAINS]->(f:File)
        OPTIONAL MATCH (f)-[:CONTAINS]->(func:Function)
        OPTIONAL MATCH (f)-[:CONTAINS]->(c:Class)
        OPTIONAL MATCH (f)-[:IMPORTS]->(m:Module)
        DETACH DELETE func, c, m, f, r
        """
        await self.execute_write(query, {"repo_id": repo_id})

    # File operations
    async def create_file(
        self,
        file_id: str,
        repo_id: str,
        path: str,
        language: str,
    ) -> None:
        """Create a File node and link to repository.

        Args:
            file_id: Unique file identifier.
            repo_id: Parent repository ID.
            path: File path within repository.
            language: Programming language.
        """
        query = """
        MATCH (r:Repository {id: $repo_id})
        MERGE (f:File {id: $file_id})
        SET f.path = $path, f.language = $language
        MERGE (r)-[:CONTAINS]->(f)
        """
        await self.execute_write(query, {
            "file_id": file_id,
            "repo_id": repo_id,
            "path": path,
            "language": language,
        })

    # Function operations
    async def create_function(
        self,
        func_id: str,
        file_id: str,
        name: str,
        full_name: str,
        signature: str | None = None,
        line_start: int | None = None,
        line_end: int | None = None,
        docstring: str | None = None,
        qdrant_id: str | None = None,
    ) -> None:
        """Create a Function node and link to file.

        Args:
            func_id: Unique function identifier.
            file_id: Parent file ID.
            name: Function name.
            full_name: Fully qualified name (module.class.function).
            signature: Function signature.
            line_start: Starting line number.
            line_end: Ending line number.
            docstring: Function docstring.
            qdrant_id: ID of the vector in Qdrant for semantic search.
        """
        query = """
        MATCH (f:File {id: $file_id})
        MERGE (func:Function {id: $func_id})
        SET func.name = $name,
            func.full_name = $full_name,
            func.signature = $signature,
            func.line_start = $line_start,
            func.line_end = $line_end,
            func.docstring = $docstring,
            func.qdrant_id = $qdrant_id
        MERGE (f)-[:CONTAINS]->(func)
        """
        await self.execute_write(query, {
            "func_id": func_id,
            "file_id": file_id,
            "name": name,
            "full_name": full_name,
            "signature": signature,
            "line_start": line_start,
            "line_end": line_end,
            "docstring": docstring,
            "qdrant_id": qdrant_id,
        })

    # Class operations
    async def create_class(
        self,
        class_id: str,
        file_id: str,
        name: str,
        full_name: str,
        is_abstract: bool = False,
        line_start: int | None = None,
        line_end: int | None = None,
        docstring: str | None = None,
        qdrant_id: str | None = None,
    ) -> None:
        """Create a Class node and link to file.

        Args:
            class_id: Unique class identifier.
            file_id: Parent file ID.
            name: Class name.
            full_name: Fully qualified name.
            is_abstract: Whether the class is abstract.
            line_start: Starting line number.
            line_end: Ending line number.
            docstring: Class docstring.
            qdrant_id: ID of the vector in Qdrant.
        """
        query = """
        MATCH (f:File {id: $file_id})
        MERGE (c:Class {id: $class_id})
        SET c.name = $name,
            c.full_name = $full_name,
            c.is_abstract = $is_abstract,
            c.line_start = $line_start,
            c.line_end = $line_end,
            c.docstring = $docstring,
            c.qdrant_id = $qdrant_id
        MERGE (f)-[:CONTAINS]->(c)
        """
        await self.execute_write(query, {
            "class_id": class_id,
            "file_id": file_id,
            "name": name,
            "full_name": full_name,
            "is_abstract": is_abstract,
            "line_start": line_start,
            "line_end": line_end,
            "docstring": docstring,
            "qdrant_id": qdrant_id,
        })

    # Relationship operations
    async def create_calls_relationship(
        self,
        caller_id: str,
        callee_name: str,
        callee_file_path: str | None = None,
    ) -> None:
        """Create a CALLS relationship between functions.

        Args:
            caller_id: ID of the calling function.
            callee_name: Name of the called function.
            callee_file_path: Optional file path to disambiguate.
        """
        if callee_file_path:
            query = """
            MATCH (caller:Function {id: $caller_id})
            MATCH (f:File {path: $callee_file_path})-[:CONTAINS]->(callee:Function {name: $callee_name})
            MERGE (caller)-[:CALLS]->(callee)
            """
            params = {
                "caller_id": caller_id,
                "callee_name": callee_name,
                "callee_file_path": callee_file_path,
            }
        else:
            query = """
            MATCH (caller:Function {id: $caller_id})
            MATCH (callee:Function {name: $callee_name})
            MERGE (caller)-[:CALLS]->(callee)
            """
            params = {
                "caller_id": caller_id,
                "callee_name": callee_name,
            }
        await self.execute_write(query, params)

    async def create_extends_relationship(
        self,
        child_id: str,
        parent_name: str,
    ) -> None:
        """Create an EXTENDS relationship between classes.

        Args:
            child_id: ID of the child class.
            parent_name: Name of the parent class.
        """
        query = """
        MATCH (child:Class {id: $child_id})
        MATCH (parent:Class {name: $parent_name})
        MERGE (child)-[:EXTENDS]->(parent)
        """
        await self.execute_write(query, {
            "child_id": child_id,
            "parent_name": parent_name,
        })

    async def create_imports_relationship(
        self,
        file_id: str,
        module_name: str,
        alias: str | None = None,
    ) -> None:
        """Create an IMPORTS relationship from file to module.

        Args:
            file_id: ID of the importing file.
            module_name: Name of the imported module.
            alias: Optional import alias.
        """
        if alias:
            query = """
            MATCH (f:File {id: $file_id})
            MERGE (m:Module {name: $module_name})
            MERGE (f)-[:IMPORTS {alias: $alias}]->(m)
            """
            params = {
                "file_id": file_id,
                "module_name": module_name,
                "alias": alias,
            }
        else:
            query = """
            MATCH (f:File {id: $file_id})
            MERGE (m:Module {name: $module_name})
            MERGE (f)-[:IMPORTS]->(m)
            """
            params = {
                "file_id": file_id,
                "module_name": module_name,
            }
        await self.execute_write(query, params)

    async def create_has_method_relationship(
        self,
        class_id: str,
        method_id: str,
    ) -> None:
        """Create a HAS_METHOD relationship between class and function.

        Args:
            class_id: ID of the class.
            method_id: ID of the method.
        """
        query = """
        MATCH (c:Class {id: $class_id})
        MATCH (m:Function {id: $method_id})
        MERGE (c)-[:HAS_METHOD]->(m)
        """
        await self.execute_write(query, {
            "class_id": class_id,
            "method_id": method_id,
        })

    # Query operations for retrieval
    async def get_function_with_context(
        self,
        func_id: str,
        call_depth: int = 1,
    ) -> list[dict[str, Any]]:
        """Get a function with its call graph context.

        Args:
            func_id: Function ID to start from.
            call_depth: How many levels of calls to expand.

        Returns:
            List of related functions with their details.
        """
        query = f"""
        MATCH path = (f:Function {{id: $func_id}})-[:CALLS*1..{call_depth}]-(related)
        RETURN DISTINCT related.id as id,
               related.name as name,
               related.full_name as full_name,
               related.signature as signature,
               related.qdrant_id as qdrant_id,
               related.docstring as docstring
        """
        return await self.execute_query(query, {"func_id": func_id})

    async def get_functions_by_names(
        self,
        names: list[str],
        repo_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get functions by their names.

        Args:
            names: List of function names to find.
            repo_id: Optional repository ID to filter by.

        Returns:
            List of matching functions.
        """
        if repo_id:
            query = """
            MATCH (r:Repository {id: $repo_id})-[:CONTAINS]->(:File)-[:CONTAINS]->(f:Function)
            WHERE f.name IN $names
            RETURN f.id as id,
                   f.name as name,
                   f.full_name as full_name,
                   f.signature as signature,
                   f.qdrant_id as qdrant_id,
                   f.docstring as docstring
            """
            params = {"names": names, "repo_id": repo_id}
        else:
            query = """
            MATCH (f:Function)
            WHERE f.name IN $names
            RETURN f.id as id,
                   f.name as name,
                   f.full_name as full_name,
                   f.signature as signature,
                   f.qdrant_id as qdrant_id,
                   f.docstring as docstring
            """
            params = {"names": names}

        return await self.execute_query(query, params)

    async def expand_context_by_calls(
        self,
        function_ids: list[str],
        depth: int = 1,
    ) -> list[dict[str, Any]]:
        """Expand context by following CALLS relationships.

        Args:
            function_ids: Starting function IDs.
            depth: Maximum depth to traverse.

        Returns:
            List of related functions with details.
        """
        query = f"""
        MATCH (f:Function)
        WHERE f.id IN $function_ids
        CALL {{
            WITH f
            MATCH path = (f)-[:CALLS*1..{depth}]-(related:Function)
            RETURN DISTINCT related
        }}
        RETURN DISTINCT related.id as id,
               related.name as name,
               related.full_name as full_name,
               related.qdrant_id as qdrant_id
        """
        return await self.execute_query(query, {"function_ids": function_ids})

    async def health_check(self) -> bool:
        """Check if Neo4j is accessible.

        Returns:
            True if Neo4j is healthy, False otherwise.
        """
        try:
            await self.driver.verify_connectivity()
            return True
        except Exception as e:
            self.logger.error(f"Neo4j health check failed: {e}")
            return False


# Singleton instance
_neo4j_manager: Neo4jManager | None = None


async def get_neo4j_manager() -> AsyncIterator[Neo4jManager]:
    """Get Neo4j manager as an async context manager.

    Usage:
        async with get_neo4j_manager() as neo4j:
            await neo4j.execute_query(...)
    """
    manager = Neo4jManager()
    await manager.connect()
    try:
        yield manager
    finally:
        await manager.close()


def get_neo4j_manager_sync() -> Neo4jManager:
    """Get Neo4j manager singleton (for sync contexts).

    Note: Must call connect() before use.
    """
    global _neo4j_manager
    if _neo4j_manager is None:
        _neo4j_manager = Neo4jManager()
    return _neo4j_manager
