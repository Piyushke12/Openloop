"""Web search tool using DuckDuckGo via LangChain."""

from app.tools.base import BaseTool
from app.core.logging import get_logger

logger = get_logger(__name__)


class WebSearchTool(BaseTool):
    """Search the web using DuckDuckGo."""

    def __init__(self):
        # Lazy import to avoid loading langchain on module import
        self._search_tool = None

    def _get_search_tool(self):
        """Lazy load the LangChain DuckDuckGo search tool."""
        if self._search_tool is None:
            from langchain_community.tools import DuckDuckGoSearchRun
            self._search_tool = DuckDuckGoSearchRun()
        return self._search_tool

    @property
    def name(self) -> str:
        return "web_search"

    @property
    def description(self) -> str:
        return """Search the web for information using DuckDuckGo.

WHEN TO USE: When you need to look up information that's not in the repository code:
- Current events, news, or recent updates
- Library/framework documentation and versions
- Error messages and solutions
- Best practices and tutorials
- General knowledge questions

WHAT IT RETURNS: Search results with relevant snippets from web pages.

IMPORTANT:
- Use this for external information only
- For code within the repository, use search_code instead
- Results are from DuckDuckGo (no API key required)

EXAMPLES:
- "What is the latest version of FastAPI?" → search web
- "How to fix ImportError in Python?" → search web
- "Where is the auth function in this repo?" → use search_code (not web_search)
"""

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query for the web",
                },
            },
            "required": ["query"],
        }

    async def execute(
        self,
        repository_id: str,
        query: str,
        **kwargs,
    ) -> str:
        """Execute web search.

        Args:
            repository_id: Repository ID (not used for web search, kept for interface compatibility)
            query: Search query

        Returns:
            Search results as string
        """
        try:
            import asyncio

            # Run the synchronous LangChain tool in a thread pool
            search_tool = self._get_search_tool()

            # Use asyncio to run sync function in thread pool
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, search_tool.invoke, query)

            logger.info(f"Web search for '{query}' returned {len(result)} chars")
            return result

        except ImportError:
            return "Error: langchain-community not installed. Run: pip install langchain-community"
        except Exception as e:
            logger.error(f"Web search failed: {e}")
            return f"Web search failed: {str(e)}"
