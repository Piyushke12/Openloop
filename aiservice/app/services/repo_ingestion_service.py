"""Repository ingestion service.

Coordinates the full ingestion pipeline for code repositories:
1. Fetch repository contents
2. Parse code with Tree-sitter
3. Generate embeddings with UnixCoder
4. Store vectors in Qdrant
5. Build code graph in Neo4j
"""

import asyncio
import hashlib
import os
import tempfile
import uuid
from typing import Any, AsyncIterator

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import LoggerMixin, get_logger
from app.db.neo4j_client import Neo4jManager, get_neo4j_manager
from app.db.qdrant_client import QdrantManager
from app.services.code_embedding_service import get_code_embedding_service
from app.services.code_parser_service import (
    CodeEntity,
    CodeParserService,
    get_code_parser_service,
    ParsedFile,
)

logger = get_logger(__name__)


# File patterns to skip during ingestion
SKIP_PATTERNS = {
    # Directories
    "node_modules",
    "__pycache__",
    ".git",
    ".svn",
    ".hg",
    "venv",
    ".venv",
    "env",
    ".env",
    "dist",
    "build",
    "target",
    "out",
    ".idea",
    ".vscode",
    ".tox",
    ".pytest_cache",
    ".mypy_cache",
    "coverage",
    ".nyc_output",
    # Files
    ".DS_Store",
    ".env",
    ".env.local",
    ".gitignore",
    ".dockerignore",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "Cargo.lock",
    "poetry.lock",
    "Pipfile.lock",
    "go.sum",
}

# File extensions to include
INCLUDE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rs",
    ".c", ".cpp", ".cc", ".cxx", ".h", ".hpp",
    ".cs", ".rb", ".php", ".swift", ".kt", ".kts", ".scala",
    ".sql", ".html", ".css", ".scss", ".less",
    ".json", ".yaml", ".yml", ".xml", ".toml",
    ".md", ".rst", ".txt",
}


class RepoIngestionService(LoggerMixin):
    """Service for ingesting code repositories.

    Handles the complete pipeline from fetching code to
    indexing in vector store and building code graph.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize the repository ingestion service.

        Args:
            settings: Optional settings instance.
        """
        self.settings = settings or get_settings()
        self._parser = get_code_parser_service()
        self._http_client: httpx.AsyncClient | None = None

    async def _get_http_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(timeout=60.0)
        return self._http_client

    async def close(self) -> None:
        """Close HTTP client."""
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None

    def _should_include_file(self, path: str) -> bool:
        """Check if a file should be included in ingestion.

        Args:
            path: File path.

        Returns:
            True if file should be included.
        """
        # Check for skip patterns in path
        parts = path.split("/")
        for part in parts:
            if part in SKIP_PATTERNS:
                return False

        # Check extension
        ext = os.path.splitext(path)[1].lower()
        return ext in INCLUDE_EXTENSIONS

    async def fetch_local_repo_contents(
        self,
        local_path: str,
    ) -> AsyncIterator[tuple[str, str]]:
        """Fetch repository contents from a local directory.

        Args:
            local_path: Path to local repository directory.

        Yields:
            Tuples of (file_path, file_content).
        """
        import os

        if not os.path.exists(local_path):
            raise ValueError(f"Local path does not exist: {local_path}")

        self.logger.info(f"Scanning local directory: {local_path}")

        file_count = 0
        for root, dirs, files in os.walk(local_path):
            # Skip hidden and excluded directories
            dirs[:] = [d for d in dirs if d not in SKIP_PATTERNS and not d.startswith(".")]

            for filename in files:
                file_path = os.path.join(root, filename)
                relative_path = os.path.relpath(file_path, local_path)

                # Check if file should be included
                if not self._should_include_file(relative_path):
                    continue

                try:
                    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                    file_count += 1
                    yield (relative_path, content)
                except Exception as e:
                    self.logger.warning(f"Failed to read {relative_path}: {e}")

        self.logger.info(f"Found {file_count} files in local directory")

    async def fetch_github_repo_contents(
        self,
        repo_url: str,
        branch: str = "main",
    ) -> AsyncIterator[tuple[str, str]]:
        """Fetch repository contents from GitHub.

        Args:
            repo_url: GitHub repository URL.
            branch: Branch name.

        Yields:
            Tuples of (file_path, file_content).
        """
        # Parse repo URL to get owner/repo
        # Handle various GitHub URL formats
        if "github.com" in repo_url:
            parts = repo_url.rstrip("/").split("/")
            if len(parts) >= 5:
                owner = parts[3]
                repo = parts[4].replace(".git", "")
            else:
                raise ValueError(f"Invalid GitHub URL: {repo_url}")
        else:
            # Assume it's in owner/repo format
            owner, repo = repo_url.rstrip("/").split("/")[-2:]

        api_url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}?recursive=1"

        client = await self._get_http_client()
        headers = {"Accept": "application/vnd.github.v3+json"}

        # Add GitHub token if available
        github_token = os.getenv("GITHUB_TOKEN")
        if github_token:
            headers["Authorization"] = f"token {github_token}"

        # Get file tree
        response = await client.get(api_url, headers=headers)
        if response.status_code == 404:
            # Try 'master' branch if 'main' not found
            if branch == "main":
                async for item in self.fetch_github_repo_contents(repo_url, "master"):
                    yield item
                return
            raise ValueError(f"Repository or branch not found: {repo_url}")

        response.raise_for_status()
        tree_data = response.json()

        # Filter files to include
        files_to_fetch = []
        for item in tree_data.get("tree", []):
            if item["type"] == "blob":
                path = item["path"]
                if self._should_include_file(path):
                    files_to_fetch.append((path, item["url"]))

        self.logger.info(f"Found {len(files_to_fetch)} files to fetch")

        # Fetch file contents (limit concurrent requests)
        semaphore = asyncio.Semaphore(10)

        async def fetch_file(path: str, url: str) -> tuple[str, str] | None:
            async with semaphore:
                try:
                    resp = await client.get(url, headers=headers)
                    if resp.status_code == 200:
                        # GitHub Git Blob API returns JSON with base64-encoded content
                        data = resp.json()
                        if data.get("encoding") == "base64":
                            import base64
                            content = base64.b64decode(data["content"]).decode("utf-8")
                        else:
                            content = data.get("content", resp.text)
                        return (path, content)
                except Exception as e:
                    self.logger.warning(f"Failed to fetch {path}: {e}")
                return None

        # Fetch in batches
        batch_size = 50
        for i in range(0, len(files_to_fetch), batch_size):
            batch = files_to_fetch[i:i + batch_size]
            tasks = [fetch_file(path, url) for path, url in batch]
            results = await asyncio.gather(*tasks)

            for result in results:
                if result:
                    yield result

    async def ingest_repository(
        self,
        repo_id: str,
        repo_name: str,
        repo_url: str,
        qdrant_manager: QdrantManager,
        neo4j_manager: Neo4jManager,
        branch: str = "main",
    ) -> dict[str, Any]:
        """Ingest a repository into the vector store and graph database.

        Args:
            repo_id: Unique repository ID.
            repo_name: Repository name.
            repo_url: Repository URL.
            qdrant_manager: Qdrant manager instance.
            neo4j_manager: Neo4j manager instance.
            branch: Branch to ingest.

        Returns:
            Statistics about the ingestion.
        """
        stats = {
            "files_processed": 0,
            "files_skipped": 0,
            "entities_created": 0,
            "relationships_created": 0,
            "vectors_stored": 0,
            "errors": [],
        }

        try:
            # Create repository node in Neo4j
            await neo4j_manager.create_repository(
                repo_id=repo_id,
                name=repo_name,
                url=repo_url,
            )

            # Get code embedding service
            embedding_service = get_code_embedding_service()

            # Process files
            all_entities: list[CodeEntity] = []
            all_relationships = []

            async for file_path, content in self.fetch_github_repo_contents(repo_url, branch):
                stats["files_processed"] += 1

                # Parse file
                parsed = self._parser.parse_file(file_path, content, repo_id)

                if parsed.errors:
                    stats["errors"].extend([f"{file_path}: {e}" for e in parsed.errors])
                    continue

                if not parsed.entities:
                    self.logger.debug(f"No entities found in {file_path} ({parsed.language})")
                    continue

                self.logger.info(f"Parsed {len(parsed.entities)} entities from {file_path}")

                # Create file node in Neo4j
                await neo4j_manager.create_file(
                    file_id=parsed.file_id,
                    repo_id=repo_id,
                    path=file_path,
                    language=parsed.language,
                )

                # Create import relationships
                for imp in parsed.imports:
                    await neo4j_manager.create_imports_relationship(
                        file_id=parsed.file_id,
                        module_name=imp.get("module", ""),
                    )

                # Collect entities for batch embedding
                all_entities.extend(parsed.entities)
                all_relationships.extend(parsed.relationships)

            # Batch embed entities
            if all_entities:
                self.logger.info(f"Embedding {len(all_entities)} code entities...")

                # Prepare code snippets for embedding
                code_snippets = []
                for entity in all_entities:
                    # Create a rich text representation for embedding
                    text = self._create_embedding_text(entity)
                    code_snippets.append(text)

                # Generate embeddings
                embeddings = await embedding_service.encode_batch(code_snippets)

                # Store in Qdrant
                vectors = []
                payloads = []
                ids = []

                for entity, embedding in zip(all_entities, embeddings):
                    entity.qdrant_id = str(uuid.uuid4())

                    vectors.append(embedding)
                    payloads.append({
                        "text": entity.code,
                        "name": entity.name,
                        "entity_type": entity.entity_type,
                        "full_name": entity.full_name,
                        "signature": entity.signature,
                        "docstring": entity.docstring,
                        "file_path": entity.file_path,
                        "language": entity.language,
                        "line_start": entity.line_start,
                        "line_end": entity.line_end,
                        "repository_id": repo_id,
                        "parent_class": entity.parent_class,
                    })
                    ids.append(entity.qdrant_id)

                # Use code collection
                await qdrant_manager.use_code_collection().upsert_vectors(
                    vectors=vectors,
                    payloads=payloads,
                    ids=ids,
                )
                stats["vectors_stored"] = len(vectors)

                # Create nodes in Neo4j
                for entity in all_entities:
                    if entity.entity_type in ("function", "method"):
                        await neo4j_manager.create_function(
                            func_id=entity.id,
                            file_id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{repo_id}:{entity.file_path}")),
                            name=entity.name,
                            full_name=entity.full_name,
                            signature=entity.signature,
                            line_start=entity.line_start,
                            line_end=entity.line_end,
                            docstring=entity.docstring,
                            qdrant_id=entity.qdrant_id,
                        )
                    elif entity.entity_type == "class":
                        await neo4j_manager.create_class(
                            class_id=entity.id,
                            file_id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{repo_id}:{entity.file_path}")),
                            name=entity.name,
                            full_name=entity.full_name,
                            line_start=entity.line_start,
                            line_end=entity.line_end,
                            docstring=entity.docstring,
                            qdrant_id=entity.qdrant_id,
                        )

                    stats["entities_created"] += 1

                # Create relationships in Neo4j
                for rel in all_relationships:
                    try:
                        if rel.relationship_type == "calls":
                            await neo4j_manager.create_calls_relationship(
                                caller_id=rel.source_id,
                                callee_name=rel.target_name,
                            )
                            stats["relationships_created"] += 1
                    except Exception as e:
                        self.logger.debug(f"Could not create relationship: {e}")

            # Log any errors that occurred
            if stats["errors"]:
                self.logger.warning(f"Encountered {len(stats['errors'])} errors during ingestion:")
                for error in stats["errors"][:10]:  # Show first 10 errors
                    self.logger.warning(f"  - {error}")
                if len(stats["errors"]) > 10:
                    self.logger.warning(f"  ... and {len(stats['errors']) - 10} more errors")

            self.logger.info(
                f"Ingestion complete: {stats['files_processed']} files, "
                f"{stats['entities_created']} entities, "
                f"{stats['vectors_stored']} vectors"
            )

            return stats

        except Exception as e:
            self.logger.error(f"Repository ingestion failed: {e}")
            stats["errors"].append(str(e))
            raise

    def _create_embedding_text(self, entity: CodeEntity) -> str:
        """Create text representation for embedding.

        Combines name, signature, docstring, and code for better semantic matching.

        Args:
            entity: Code entity.

        Returns:
            Text for embedding.
        """
        parts = []

        # Add full name with context
        parts.append(f"Name: {entity.full_name}")

        # Add entity type
        parts.append(f"Type: {entity.entity_type}")

        # Add signature if available
        if entity.signature:
            parts.append(f"Signature: {entity.signature}")

        # Add docstring if available
        if entity.docstring:
            parts.append(f"Documentation: {entity.docstring}")

        # Add code (truncated if too long)
        code = entity.code
        if len(code) > 2000:
            code = code[:2000] + "... (truncated)"
        parts.append(f"Code:\n{code}")

        return "\n".join(parts)

    async def delete_repository(
        self,
        repo_id: str,
        qdrant_manager: QdrantManager,
        neo4j_manager: Neo4jManager,
    ) -> None:
        """Delete a repository and all its indexed data.

        Args:
            repo_id: Repository ID to delete.
            qdrant_manager: Qdrant manager instance.
            neo4j_manager: Neo4j manager instance.
        """
        # Delete from Qdrant
        await qdrant_manager.delete_by_repository(repo_id)

        # Delete from Neo4j
        await neo4j_manager.delete_repository(repo_id)

        self.logger.info(f"Deleted repository {repo_id}")


# Singleton accessor
_repo_ingestion_service: RepoIngestionService | None = None


def get_repo_ingestion_service() -> RepoIngestionService:
    """Get or create the repository ingestion service singleton.

    Returns:
        RepoIngestionService instance.
    """
    global _repo_ingestion_service
    if _repo_ingestion_service is None:
        _repo_ingestion_service = RepoIngestionService()
    return _repo_ingestion_service
