"""Tree-sitter based code parser service.

Provides AST parsing for multiple programming languages to extract
code structures like functions, classes, imports, and relationships.
"""

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.core.logging import LoggerMixin, get_logger

logger = get_logger(__name__)


class Language(str, Enum):
    """Supported programming languages."""
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    TSX = "tsx"
    JSX = "jsx"
    JAVA = "java"
    GO = "go"
    RUST = "rust"
    C = "c"
    CPP = "cpp"
    C_SHARP = "c_sharp"
    RUBY = "ruby"
    PHP = "php"
    SWIFT = "swift"
    KOTLIN = "kotlin"
    SCALA = "scala"
    SQL = "sql"
    JSON = "json"
    YAML = "yaml"
    MARKDOWN = "markdown"
    HTML = "html"
    CSS = "css"


@dataclass
class CodeEntity:
    """Represents a parsed code entity (function, class, etc.)."""
    id: str
    name: str
    entity_type: str  # function, class, method, interface, etc.
    full_name: str
    signature: str | None = None
    docstring: str | None = None
    line_start: int = 0
    line_end: int = 0
    code: str = ""
    file_path: str = ""
    language: str = ""
    parent_class: str | None = None
    decorators: list[str] = field(default_factory=list)
    parameters: list[dict[str, str]] = field(default_factory=list)
    return_type: str | None = None
    qdrant_id: str | None = None


@dataclass
class CodeRelationship:
    """Represents a relationship between code entities."""
    source_id: str
    target_name: str
    relationship_type: str  # calls, imports, extends, implements
    target_file: str | None = None


@dataclass
class ParsedFile:
    """Result of parsing a single file."""
    file_id: str
    file_path: str
    language: str
    entities: list[CodeEntity] = field(default_factory=list)
    relationships: list[CodeRelationship] = field(default_factory=list)
    imports: list[dict[str, str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class CodeParserService(LoggerMixin):
    """Service for parsing source code using Tree-sitter.

    Uses tree-sitter-language-pack for multi-language support.
    """

    # Map file extensions to languages
    EXTENSION_MAP: dict[str, Language] = {
        ".py": Language.PYTHON,
        ".js": Language.JAVASCRIPT,
        ".mjs": Language.JAVASCRIPT,
        ".cjs": Language.JAVASCRIPT,
        ".ts": Language.TYPESCRIPT,
        ".tsx": Language.TSX,
        ".jsx": Language.JSX,
        ".java": Language.JAVA,
        ".go": Language.GO,
        ".rs": Language.RUST,
        ".c": Language.C,
        ".cpp": Language.CPP,
        ".cc": Language.CPP,
        ".cxx": Language.CPP,
        ".cs": Language.C_SHARP,
        ".rb": Language.RUBY,
        ".php": Language.PHP,
        ".swift": Language.SWIFT,
        ".kt": Language.KOTLIN,
        ".kts": Language.KOTLIN,
        ".scala": Language.SCALA,
        ".sql": Language.SQL,
        ".json": Language.JSON,
        ".yaml": Language.YAML,
        ".yml": Language.YAML,
        ".md": Language.MARKDOWN,
        ".html": Language.HTML,
        ".htm": Language.HTML,
        ".css": Language.CSS,
        ".scss": Language.CSS,
    }

    # Node types for functions per language
    FUNCTION_NODES: dict[str, list[str]] = {
        "python": ["function_definition", "async_function_definition"],
        "javascript": ["function_declaration", "function_expression", "arrow_function", "method_definition"],
        "typescript": ["function_declaration", "function_expression", "arrow_function", "method_definition"],
        "tsx": ["function_declaration", "function_expression", "arrow_function", "method_definition"],
        "jsx": ["function_declaration", "function_expression", "arrow_function", "method_definition"],
        "java": ["method_declaration", "constructor_declaration"],
        "go": ["function_declaration", "method_declaration"],
        "rust": ["function_item"],
        "c": ["function_definition"],
        "cpp": ["function_definition"],
        "c_sharp": ["method_declaration", "constructor_declaration"],
        "ruby": ["method", "singleton_method"],
        "php": ["function_definition", "method_declaration"],
        "swift": ["function_declaration"],
        "kotlin": ["function_declaration"],
        "scala": ["function_definition", "method_definition"],
    }

    # Node types for classes per language
    CLASS_NODES: dict[str, list[str]] = {
        "python": ["class_definition"],
        "javascript": ["class_declaration"],
        "typescript": ["class_declaration", "interface_declaration"],
        "tsx": ["class_declaration", "interface_declaration"],
        "jsx": ["class_declaration"],
        "java": ["class_declaration", "interface_declaration", "enum_declaration"],
        "go": ["type_declaration"],
        "rust": ["struct_item", "enum_item", "trait_item"],
        "c": [],  # No native class support
        "cpp": ["class_specifier", "struct_specifier"],
        "c_sharp": ["class_declaration", "interface_declaration", "struct_declaration", "enum_declaration"],
        "ruby": ["class", "module"],
        "php": ["class_declaration", "interface_declaration", "trait_declaration"],
        "swift": ["class_declaration", "struct_declaration", "protocol_declaration", "enum_declaration"],
        "kotlin": ["class_declaration", "interface_declaration", "object_declaration"],
        "scala": ["class_definition", "trait_definition", "object_definition"],
    }

    def __init__(self) -> None:
        """Initialize the code parser service."""
        self._parsers: dict[str, Any] = {}
        self._languages: dict[str, Any] = {}

    def _get_language(self, lang_name: str) -> Any:
        """Get or load a tree-sitter language.

        Args:
            lang_name: Language name (e.g., 'python', 'javascript').

        Returns:
            Tree-sitter Language object.
        """
        if lang_name in self._languages:
            return self._languages[lang_name]

        try:
            from tree_sitter_language_pack import get_language
            self._languages[lang_name] = get_language(lang_name)
            return self._languages[lang_name]
        except Exception as e:
            self.logger.error(f"Failed to load language {lang_name}: {e}")
            raise

    def _get_parser(self, lang_name: str) -> Any:
        """Get or create a parser for a language.

        Args:
            lang_name: Language name.

        Returns:
            Tree-sitter Parser object.
        """
        if lang_name in self._parsers:
            return self._parsers[lang_name]

        try:
            from tree_sitter_language_pack import get_parser
            self._parsers[lang_name] = get_parser(lang_name)
            return self._parsers[lang_name]
        except Exception as e:
            self.logger.error(f"Failed to load parser for {lang_name}: {e}")
            raise

    def detect_language(self, file_path: str, content: str | None = None) -> Language | None:
        """Detect the programming language from file path.

        Args:
            file_path: Path to the file.
            content: Optional file content for heuristics.

        Returns:
            Detected Language or None.
        """
        # Get file extension
        ext = "." + file_path.rsplit(".", 1)[-1] if "." in file_path else ""

        # Check extension map
        if ext.lower() in self.EXTENSION_MAP:
            return self.EXTENSION_MAP[ext.lower()]

        # Check for common patterns in content
        if content:
            if "def " in content and "import " in content:
                return Language.PYTHON
            if "function " in content and ("const " in content or "let " in content):
                return Language.JAVASCRIPT
            if "interface " in content and ": " in content:
                return Language.TYPESCRIPT

        return None

    def parse_file(
        self,
        file_path: str,
        content: str,
        repo_id: str,
    ) -> ParsedFile:
        """Parse a source file and extract code entities.

        Args:
            file_path: Path to the file within repository.
            content: File content.
            repo_id: Repository ID for generating unique IDs.

        Returns:
            ParsedFile with entities and relationships.
        """
        file_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{repo_id}:{file_path}"))

        # Detect language
        language = self.detect_language(file_path, content)
        if not language:
            self.logger.debug(f"Could not detect language for {file_path}")
            return ParsedFile(
                file_id=file_id,
                file_path=file_path,
                language="unknown",
                errors=["Could not detect language"],
            )

        self.logger.debug(f"Detected language {language.value} for {file_path}")

        lang_name = language.value

        try:
            parser = self._get_parser(lang_name)
        except Exception as e:
            self.logger.error(f"Failed to get parser for {lang_name}: {e}")
            return ParsedFile(
                file_id=file_id,
                file_path=file_path,
                language=lang_name,
                errors=[f"Parser not available for {lang_name}: {e}"],
            )

        try:
            # Parse the content
            tree = parser.parse(bytes(content, "utf-8"))
            root = tree.root_node

            # Debug: log root node info
            self.logger.info(f"[Parser] {file_path}: root type={root.type}, children={len(root.children)}")
            if len(root.children) > 0:
                child_types = [child.type for child in root.children[:5]]
                self.logger.info(f"[Parser] {file_path}: first 5 child types: {child_types}")

            entities: list[CodeEntity] = []
            relationships: list[CodeRelationship] = []
            imports: list[dict[str, str]] = []

            # Extract imports
            imports = self._extract_imports(root, content, lang_name)

            # Extract functions
            func_nodes = self.FUNCTION_NODES.get(lang_name, [])
            self.logger.info(f"[Parser] Looking for function nodes {func_nodes} in {file_path}")
            for node_type in func_nodes:
                nodes = self._find_nodes_by_type(root, node_type)
                self.logger.info(f"[Parser] Found {len(nodes)} nodes of type {node_type}")
                for node in nodes:
                    entity = self._extract_function(node, content, file_path, lang_name, file_id)
                    if entity:
                        entities.append(entity)

            # Extract classes
            class_nodes = self.CLASS_NODES.get(lang_name, [])
            self.logger.info(f"[Parser] Looking for class nodes {class_nodes} in {file_path}")
            for node_type in class_nodes:
                nodes = self._find_nodes_by_type(root, node_type)
                self.logger.info(f"[Parser] Found {len(nodes)} nodes of type {node_type}")
                for node in nodes:
                    entity, methods = self._extract_class(node, content, file_path, lang_name, file_id)
                    if entity:
                        entities.append(entity)
                        entities.extend(methods)

            # Extract relationships (function calls, etc.)
            for entity in entities:
                if entity.entity_type in ("function", "method"):
                    calls = self._extract_function_calls(
                        root,
                        content,
                        entity,
                        lang_name,
                    )
                    relationships.extend(calls)

            return ParsedFile(
                file_id=file_id,
                file_path=file_path,
                language=lang_name,
                entities=entities,
                relationships=relationships,
                imports=imports,
            )

        except Exception as e:
            self.logger.error(f"Failed to parse {file_path}: {e}")
            return ParsedFile(
                file_id=file_id,
                file_path=file_path,
                language=lang_name,
                errors=[str(e)],
            )

    def _find_nodes_by_type(self, node: Any, node_type: str) -> list[Any]:
        """Find all nodes of a given type in the tree.

        Args:
            node: Current node.
            node_type: Type to search for.

        Returns:
            List of matching nodes.
        """
        results = []

        if node.type == node_type:
            results.append(node)

        for child in node.children:
            results.extend(self._find_nodes_by_type(child, node_type))

        return results

    def _get_node_text(self, node: Any, content: str) -> str:
        """Get the text content of a node.

        Args:
            node: Tree node.
            content: Full file content.

        Returns:
            Text at the node's position.
        """
        return content[node.start_byte:node.end_byte]

    def _extract_imports(
        self,
        root: Any,
        content: str,
        lang_name: str,
    ) -> list[dict[str, str]]:
        """Extract import statements from the file.

        Args:
            root: Root AST node.
            content: File content.
            lang_name: Language name.

        Returns:
            List of import info dicts.
        """
        imports = []

        if lang_name == "python":
            import_nodes = self._find_nodes_by_type(root, "import_statement")
            import_nodes.extend(self._find_nodes_by_type(root, "import_from_statement"))

            for node in import_nodes:
                text = self._get_node_text(node, content)
                imports.append({
                    "statement": text,
                    "module": text.replace("import ", "").replace("from ", "").split(" import ")[0].strip(),
                })

        elif lang_name in ("javascript", "typescript", "tsx", "jsx"):
            import_nodes = self._find_nodes_by_type(root, "import_statement")
            import_nodes.extend(self._find_nodes_by_type(root, "export_statement"))

            for node in import_nodes:
                text = self._get_node_text(node, content)
                # Extract module name from import
                if "from" in text:
                    module = text.split("from")[1].split(";")[0].strip().strip("'\"")
                    imports.append({
                        "statement": text,
                        "module": module,
                    })

        return imports

    def _extract_function(
        self,
        node: Any,
        content: str,
        file_path: str,
        lang_name: str,
        file_id: str,
    ) -> CodeEntity | None:
        """Extract function details from a node.

        Args:
            node: Function AST node.
            content: File content.
            file_path: File path.
            lang_name: Language name.
            file_id: File ID.

        Returns:
            CodeEntity or None.
        """
        try:
            # Find function name
            name_node = None
            for child in node.children:
                if child.type == "identifier" or child.type == "property_identifier":
                    name_node = child
                    break
                if child.type == "name":
                    name_node = child
                    break

            if not name_node:
                return None

            name = self._get_node_text(name_node, content)

            # Get signature (first line typically)
            code = self._get_node_text(node, content)
            first_line = code.split("\n")[0]
            signature = first_line.strip()

            # Get docstring if available
            docstring = self._extract_docstring(node, content, lang_name)

            # Generate ID
            entity_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{file_id}:{name}"))

            return CodeEntity(
                id=entity_id,
                name=name,
                entity_type="function",
                full_name=f"{file_path}::{name}",
                signature=signature,
                docstring=docstring,
                line_start=node.start_point[0] + 1,
                line_end=node.end_point[0] + 1,
                code=code,
                file_path=file_path,
                language=lang_name,
            )

        except Exception as e:
            self.logger.debug(f"Failed to extract function: {e}")
            return None

    def _extract_class(
        self,
        node: Any,
        content: str,
        file_path: str,
        lang_name: str,
        file_id: str,
    ) -> tuple[CodeEntity | None, list[CodeEntity]]:
        """Extract class details from a node.

        Args:
            node: Class AST node.
            content: File content.
            file_path: File path.
            lang_name: Language name.
            file_id: File ID.

        Returns:
            Tuple of (Class entity, list of method entities).
        """
        methods = []

        try:
            # Find class name
            name_node = None
            for child in node.children:
                if child.type == "identifier" or child.type == "type_identifier":
                    name_node = child
                    break
                if child.type == "name":
                    name_node = child
                    break

            if not name_node:
                return None, methods

            name = self._get_node_text(name_node, content)

            # Get class code
            code = self._get_node_text(node, content)

            # Get docstring
            docstring = self._extract_docstring(node, content, lang_name)

            # Generate ID
            class_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{file_id}:{name}"))

            # Extract methods
            method_nodes = self.FUNCTION_NODES.get(lang_name, [])
            for method_type in method_nodes:
                for method_node in self._find_nodes_by_type(node, method_type):
                    method = self._extract_function(
                        method_node,
                        content,
                        file_path,
                        lang_name,
                        file_id,
                    )
                    if method:
                        method.parent_class = name
                        method.entity_type = "method"
                        method.full_name = f"{file_path}::{name}::{method.name}"
                        method.id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{file_id}:{name}:{method.name}"))
                        methods.append(method)

            return CodeEntity(
                id=class_id,
                name=name,
                entity_type="class",
                full_name=f"{file_path}::{name}",
                signature=f"class {name}",
                docstring=docstring,
                line_start=node.start_point[0] + 1,
                line_end=node.end_point[1] + 1,
                code=code,
                file_path=file_path,
                language=lang_name,
            ), methods

        except Exception as e:
            self.logger.debug(f"Failed to extract class: {e}")
            return None, methods

    def _extract_docstring(
        self,
        node: Any,
        content: str,
        lang_name: str,
    ) -> str | None:
        """Extract docstring from a function or class.

        Args:
            node: AST node.
            content: File content.
            lang_name: Language name.

        Returns:
            Docstring text or None.
        """
        if lang_name == "python":
            # Look for string node as first child of body
            body = None
            for child in node.children:
                if child.type == "block" or child.type == "function_body":
                    body = child
                    break

            if body:
                for child in body.children:
                    if child.type == "string" or child.type == "expression_statement":
                        text = self._get_node_text(child, content)
                        if text.startswith(('"""', "'''", '"', "'")):
                            # Clean up the docstring
                            return text.strip('"""\' \n')

        elif lang_name in ("javascript", "typescript", "tsx", "jsx"):
            # Look for JSDoc comment
            for child in node.children:
                if child.type == "comment":
                    text = self._get_node_text(child, content)
                    if text.startswith("/**"):
                        return text.strip("/* *\n")

        return None

    def _extract_function_calls(
        self,
        root: Any,
        content: str,
        entity: CodeEntity,
        lang_name: str,
    ) -> list[CodeRelationship]:
        """Extract function calls from an entity's code.

        Args:
            root: Root AST node.
            content: File content.
            entity: The function entity.
            lang_name: Language name.

        Returns:
            List of relationships.
        """
        relationships = []

        # Find call nodes in the entity's code range
        call_nodes = self._find_nodes_by_type(root, "call_expression")
        call_nodes.extend(self._find_nodes_by_type(root, "call"))

        for node in call_nodes:
            # Check if call is within the entity's line range
            if entity.line_start <= (node.start_point[0] + 1) <= entity.line_end:
                # Get the function being called
                func_node = node.child_by_field_name("function")
                if func_node:
                    called_name = self._get_node_text(func_node, content)
                    # Simplify - just get the last part if it's a method call
                    if "." in called_name:
                        called_name = called_name.split(".")[-1]

                    relationships.append(CodeRelationship(
                        source_id=entity.id,
                        target_name=called_name,
                        relationship_type="calls",
                    ))

        return relationships


# Singleton accessor
_code_parser_service: CodeParserService | None = None


def get_code_parser_service() -> CodeParserService:
    """Get or create the code parser service singleton.

    Returns:
        CodeParserService instance.
    """
    global _code_parser_service
    if _code_parser_service is None:
        _code_parser_service = CodeParserService()
    return _code_parser_service
