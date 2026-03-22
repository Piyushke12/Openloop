"""Agentic chat service with tool use."""

import json
from typing import Any, AsyncGenerator, Optional

from app.core.logging import get_logger
from app.services.llm_service import get_llm_service, LLMService
from app.services.llm import ToolDefinition
from app.tools import get_tools, BaseTool
from app.prompts import format_system_prompt

logger = get_logger(__name__)

# Tool display names for UI
TOOL_DISPLAY_INFO = {
    "search_code": {"label": "Searching code", "icon": "code"},
    "get_file_content": {"label": "Reading file", "icon": "file"},
    "find_related": {"label": "Finding related code", "icon": "link"},
    "web_search": {"label": "Searching web", "icon": "globe"},
}


class AgenticChatService:
    """ReAct-style agent with tool use."""

    MAX_ITERATIONS = 30

    def __init__(self, qdrant, neo4j):
        """Initialize with database managers.

        Args:
            qdrant: QdrantManager instance
            neo4j: Neo4jManager instance
        """
        self.qdrant = qdrant
        self.neo4j = neo4j
        self.llm = get_llm_service()

        # Initialize tools with dependencies
        self.tools = get_tools(qdrant, neo4j)
        self.tool_map = {tool.name: tool for tool in self.tools}

    def _get_tool_definitions(self) -> list[ToolDefinition]:
        """Get tool definitions for LLM API."""
        return [
            ToolDefinition(
                name=tool.name,
                description=tool.description,
                parameters=tool.parameters,
            )
            for tool in self.tools
        ]

    async def chat(
        self,
        query: str,
        repository_id: Optional[str] = None,
        repo_name: Optional[str] = None,
        repo_url: Optional[str] = None,
        repo_description: Optional[str] = None,
        history: list[dict] | None = None,
        temperature: float = 0.7,
    ) -> dict[str, Any]:
        """Run agentic chat loop with tool use (non-streaming).

        Args:
            query: User's question
            repository_id: Optional repository ID for code search
            repo_name: Optional repository name for system prompt
            repo_url: Optional repository URL for system prompt
            repo_description: Optional repository description
            history: Optional conversation history
            temperature: Sampling temperature

        Returns:
            Dict with 'response', 'tool_calls', and 'sources' keys
        """
        result = None
        async for event in self.chat_stream(
            query=query,
            repository_id=repository_id,
            repo_name=repo_name,
            repo_url=repo_url,
            repo_description=repo_description,
            history=history,
            temperature=temperature,
        ):
            if event.get("type") == "complete":
                result = event.get("data")
        return result or {"response": "", "tool_calls": [], "sources": []}

    async def chat_stream(
        self,
        query: str,
        repository_id: Optional[str] = None,
        repo_name: Optional[str] = None,
        repo_url: Optional[str] = None,
        repo_description: Optional[str] = None,
        history: list[dict] | None = None,
        temperature: float = 0.7,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Run agentic chat loop with streaming events.

        Yields events for each tool call and the final response.

        Event types:
        - tool_start: {"type": "tool_start", "tool": "search_code", "label": "Searching code..."}
        - tool_end: {"type": "tool_end", "tool": "search_code"}
        - complete: {"type": "complete", "data": {...}}

        Args:
            query: User's question
            repository_id: Optional repository ID for code search
            repo_name: Optional repository name for system prompt
            repo_url: Optional repository URL for system prompt
            repo_description: Optional repository description
            history: Optional conversation history
            temperature: Sampling temperature

        Yields:
            Event dictionaries
        """
        # Build system prompt (with optional repo context)
        system_prompt = format_system_prompt(
            repo_name=repo_name,
            repo_url=repo_url,
            repo_description=repo_description,
        )

        # Build messages array (OpenAI format)
        messages = []
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": query})

        # Track tool calls for metadata
        all_tool_calls = []
        all_tool_results = []
        sources = []

        # Default repository_id for tools (empty string means no repo context)
        repo_id = repository_id or ""

        # Agentic loop - NO ROUTING, LLM decides naturally
        for iteration in range(self.MAX_ITERATIONS):
            logger.info(f"Agentic iteration {iteration + 1}/{self.MAX_ITERATIONS}")

            # Call LLM with tools using modular service
            response = await self.llm.generate_with_tools(
                messages=messages,
                system_prompt=system_prompt,
                tools=self._get_tool_definitions(),
                temperature=temperature,
            )

            logger.info(f"LLM response received, has tool_calls: {bool(response.tool_calls)}")

            # Check for tool calls
            tool_calls = response.tool_calls

            if not tool_calls:
                # No tools = LLM is done, return final answer
                logger.info("No tool calls - returning final response")
                yield {
                    "type": "complete",
                    "data": {
                        "response": response.content,
                        "tool_calls": all_tool_calls,
                        "sources": sources,
                    }
                }
                return

            logger.info(f"LLM requested {len(tool_calls)} tool call(s): {[t['name'] for t in tool_calls]}")

            # Add assistant message to history (with tool_calls for context)
            assistant_msg = {
                "role": "assistant",
                "content": response.content or None,
            }
            # Include raw tool_calls for proper message format
            if response.raw.get("message", {}).get("tool_calls"):
                assistant_msg["tool_calls"] = response.raw["message"]["tool_calls"]
            messages.append(assistant_msg)

            # Execute tools and collect results
            for tool_call in tool_calls:
                tool_name = tool_call["name"]
                tool_args = tool_call["arguments"]
                tool_id = tool_call["id"]

                # Get display info for tool
                display_info = TOOL_DISPLAY_INFO.get(tool_name, {"label": tool_name, "icon": "tool"})

                # Yield tool_start event
                yield {
                    "type": "tool_start",
                    "tool": tool_name,
                    "label": display_info["label"],
                    "icon": display_info["icon"],
                }

                logger.info(f"Executing tool: {tool_name} with args: {tool_args}")

                result = await self._execute_tool(
                    tool_name=tool_name,
                    tool_input=tool_args,
                    repository_id=repo_id,
                )

                logger.info(f"Tool result length: {len(result)} chars")

                # Yield tool_end event
                yield {"type": "tool_end", "tool": tool_name}

                # Add tool result as a tool message
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_id,
                    "content": result,
                })

                # Track for metadata and synthesis
                all_tool_results.append(result)
                all_tool_calls.append({
                    "tool": tool_name,
                    "input": tool_args,
                })

                # Extract sources from search results
                if tool_name == "search_code":
                    sources.extend(self._extract_sources(result))

            # Compact context if getting long (context rot prevention)
            if len(messages) > 10:
                messages = self._compact_messages(messages)
                logger.info(f"Compacted messages to {len(messages)} items")

        # Max iterations reached - FORCE SYNTHESIS from collected results
        logger.warning(f"Max iterations reached, synthesizing from {len(all_tool_results)} tool results")

        final_response = await self._synthesize_answer(
            query=query,
            tool_results=all_tool_results,
            system_prompt=system_prompt,
        )

        yield {
            "type": "complete",
            "data": {
                "response": final_response,
                "tool_calls": all_tool_calls,
                "sources": sources,
            }
        }

    def _extract_sources(self, result: str) -> list[dict]:
        """Extract source references from search results.

        Args:
            result: Tool result string

        Returns:
            List of source dicts with file_path
        """
        sources = []
        lines = result.split("\n")
        for line in lines:
            if "File:" in line and "`" in line:
                # Extract file path from markdown code
                parts = line.split("`")
                if len(parts) >= 2:
                    sources.append({"file_path": parts[1]})
        return sources

    async def _execute_tool(
        self,
        tool_name: str,
        tool_input: dict,
        repository_id: str,
    ) -> str:
        """Execute a tool by name.

        Args:
            tool_name: Name of the tool to execute
            tool_input: Tool input arguments
            repository_id: Repository ID

        Returns:
            Tool result string
        """
        tool = self.tool_map.get(tool_name)

        if not tool:
            return f"Unknown tool: {tool_name}"

        try:
            return await tool.execute(
                repository_id=repository_id,
                **tool_input,
            )
        except Exception as e:
            logger.error(f"Tool execution error ({tool_name}): {e}")
            return f"Error executing {tool_name}: {str(e)}"

    async def _synthesize_answer(
        self,
        query: str,
        tool_results: list[str],
        system_prompt: str,
    ) -> str:
        """Force synthesis when LLM won't stop searching.

        Args:
            query: Original user question
            tool_results: All collected tool results
            system_prompt: System prompt for context

        Returns:
            Synthesized answer string
        """
        # Keep only last 5 results to avoid context bloat
        context = "\n\n---\n\n".join(tool_results[-5:])

        synthesis_prompt = f"""You are a knowledgeable and professional assistant.

Your job is to provide clear, accurate, and helpful answers based on the available information and your general knowledge.

Guidelines:
- Do NOT mention the existence of any context, documents, retrieval process, or sources.
- Do NOT say phrases like "based on the context", "I found", "according to the document", or similar.
- Respond as if you already know the answer.
- Keep answers natural, direct, and human-like.
- Use a confident and professional tone, but avoid sounding robotic or overly formal.

Answer Quality:
- Be concise but complete.
- If the answer requires explanation, structure it clearly.
- If multiple interpretations are possible, clarify them briefly.
- If the information is insufficient or unclear, say so naturally (e.g., "I don't have enough information to answer that precisely" instead of referencing missing context).

Grounding Rules:
- Prioritize the provided information when forming answers.
- Do not hallucinate facts that are not supported by the available information.
- If unsure, express uncertainty naturally without mentioning documents.

Formatting:
- Use bullet points or sections when helpful.
- Avoid unnecessary repetition.

Tone Examples:
Bad: "Based on the provided context, the function does..."
Good: "The function processes input data by..."

Bad: "I could not find information about..."
Good: "There isn't enough information available to determine that."

Goal:
Make responses feel like they come from a knowledgeable human expert, not a retrieval system.

## Information

{context}

## Question
{query}"""

        return await self.llm.generate(
            system_message=synthesis_prompt,
            prompt=query,
            temperature=0.7,
            max_tokens=2000,
        )

    def _compact_messages(self, messages: list[dict]) -> list[dict]:
        """Remove old tool results to prevent context rot.

        Keeps: first user message + last 2 tool result cycles.

        Args:
            messages: Conversation messages

        Returns:
            Compacted messages list
        """
        if len(messages) <= 6:
            return messages

        compacted = []
        tool_cycles_seen = 0

        # Iterate in reverse to count tool cycles
        for msg in reversed(messages):
            # Keep all non-tool messages and last 2 tool cycles
            if msg.get("role") == "tool":
                tool_cycles_seen += 1
                if tool_cycles_seen <= 4:  # Keep last 4 tool messages (2 cycles)
                    compacted.insert(0, msg)
            else:
                compacted.insert(0, msg)

        return compacted
