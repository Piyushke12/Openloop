"""Browser automation agent using BrowserUse.

This agent wraps BrowserUse library for AI-powered web automation.
It extends BaseAgent to integrate with the orchestration system.
"""

import asyncio
from typing import Any

from app.core.logging import get_logger
from app.orchestration.agent import AgentInput, AgentOutput, BaseAgent
from app.orchestration.context import OrchestrationContext
from app.orchestration.events import ToolExecutionEvent
from app.services.llm.browser_use_adapter import get_browser_use_llm
from .browser_config import BrowserAgentConfig

logger = get_logger(__name__)


class BrowserUseCallback:
    """Callback handler for BrowserUse to emit live progress events."""

    def __init__(self, context: OrchestrationContext | None = None):
        self.context = context
        self.step_count = 0

    async def on_step(self, step_info: dict) -> None:
        """Called on each browser step."""
        if not self.context:
            return

        self.step_count += 1
        action = step_info.get('action', 'unknown')
        url = step_info.get('url', 'unknown')

        # Emit tool execution event for live progress
        await self.context.emit_event(ToolExecutionEvent(
            tool='browser_step',
            tool_call_id=f'browser_step_{self.step_count}',
            agent_name='browser',
            input={'action': action, 'url': url, 'step': self.step_count},
            result=f"Step {self.step_count}: {action} on {url}",
            status='running',
        ))

    async def on_done(self, result: str) -> None:
        """Called when browser task completes."""
        if not self.context:
            return

        await self.context.emit_event(ToolExecutionEvent(
            tool='browser_task',
            tool_call_id='browser_complete',
            agent_name='browser',
            input={'task': 'browser automation'},
            result=result[:500],
            status='completed',
        ))


class BrowserAgent(BaseAgent):
    """Agent specialized in browser automation tasks.

    Wraps BrowserUse library for AI-powered web automation.
    Handles web research, social media management, form filling, etc.
    """

    def __init__(
        self,
        config: BrowserAgentConfig | None = None,
    ):
        """Initialize the browser agent.

        Args:
            config: Agent configuration (uses defaults if not provided)
        """
        self._config = config or BrowserAgentConfig()
        self._llm = get_browser_use_llm()

    @property
    def config(self) -> BrowserAgentConfig:
        """Return agent config."""
        return self._config

    @property
    def name(self) -> str:
        return self._config.name

    @property
    def description(self) -> str:
        return self._config.description

    @property
    def instructions(self) -> str:
        return self._config.instructions

    @property
    def handoffs(self) -> list[str] | None:
        return self._config.handoffs

    async def execute(
        self,
        input: AgentInput,
        context: OrchestrationContext,
    ) -> AgentOutput:
        """Execute a browser automation task.

        Args:
            input: Agent input with messages and optional task
            context: Orchestration context for state management

        Returns:
            AgentOutput with results
        """
        # Extract task from input
        task = input.task or self._extract_task_from_messages(input.messages)

        if not task:
            return AgentOutput(
                content="No task provided. Please specify what you'd like me to do in the browser.",
                agent_name=self.name,
            )

        logger.info(f"BrowserAgent received task: {task[:100]}...")

        # Store task in context
        context.set_state("browser_task", task)

        # Emit initial browser action event
        await context.emit_event(ToolExecutionEvent(
            tool='browser_navigate',
            tool_call_id='browser_start',
            agent_name='browser',
            input={'task': task[:200]},
            result='Starting browser automation...',
            status='running',
        ))

        browser = None
        try:
            # Import browser-use here to check if it's installed
            from browser_use import Agent as BrowserUseAgent, Browser
            from browser_use.browser.profile import BrowserProfile

            # Create browser profile
            profile = BrowserProfile(
                headless=self._config.headless,
            )

            # Create browser instance
            browser = Browser(browser_profile=profile)
            self._resources.append(browser)

            # Create BrowserUse agent with our LLM adapter
            bu_agent = BrowserUseAgent(
                task=task,
                llm=self._llm,
                browser=browser,
                max_actions_per_step=5,
            )

            # Execute and get result
            # run() returns AgentHistoryList in browser-use 0.12+
            logger.info(f"Starting BrowserUse agent with max_steps={self._config.max_steps}")
            run_result = await bu_agent.run(max_steps=self._config.max_steps)

            # Debug logging
            logger.info(f"BrowserUse run() returned type: {type(run_result)}")

            # Extract result from AgentHistoryList
            result = self._extract_browser_result(run_result)

            logger.info(f"BrowserAgent completed task")

            # Emit completion event
            await context.emit_event(ToolExecutionEvent(
                tool='browser_navigate',
                tool_call_id='browser_complete',
                agent_name='browser',
                input={'task': task[:200]},
                result=result[:500],
                status='completed',
            ))

            return AgentOutput(
                content=result,
                agent_name=self.name,
                metadata={"task": task[:200]},
            )

        except ImportError as e:
            logger.warning(f"BrowserUse not installed: {e}")
            return AgentOutput(
                content=f"""I received your browser task: '{task[:100]}...'

However, browser automation requires additional setup. To enable it:

```bash
pip install browser-use playwright
playwright install chromium
```

Once installed, I'll be able to:
- Open websites and navigate
- Fill forms and click buttons
- Extract data from pages
- Handle logins (with your credentials)

For now, I can help with other tasks like web search, code questions, or general Q&A.""",
                agent_name=self.name,
                metadata={"setup_required": True},
            )
        except Exception as e:
            logger.error(f"BrowserAgent error: {e}", exc_info=True)
            return AgentOutput(
                content=f"Browser automation failed: {str(e)}",
                agent_name=self.name,
                metadata={"error": str(e)},
            )
        finally:
            # ALWAYS cleanup browser - this ensures no zombie processes
            if browser:
                await self._safe_close_browser(browser)
            # Clear resources list
            self._resources.clear()

    async def _safe_close_browser(self, browser) -> None:
        """Safely close browser with timeout protection.

        Args:
            browser: Browser instance to close
        """
        try:
            # Add timeout to prevent hanging
            await asyncio.wait_for(browser.close(), timeout=10.0)
            logger.debug("Browser closed successfully")
        except asyncio.TimeoutError:
            logger.warning("Browser close timed out, forcing cleanup")
        except Exception as e:
            # Log but don't raise - cleanup should be best-effort
            logger.debug(f"Browser close error (non-critical): {e}")

    async def cleanup(self) -> None:
        """Cleanup all browser resources.

        Ensures no zombie browser processes remain.
        """
        logger.debug(f"Cleaning up BrowserAgent resources: {len(self._resources)} resources")

        # Close all tracked browser instances
        for resource in self._resources:
            if hasattr(resource, 'close'):
                await self._safe_close_browser(resource)

        self._resources.clear()

        # Cancel any running tasks
        for task in self._tasks:
            if not task.done():
                task.cancel()
                try:
                    await asyncio.wait_for(task, timeout=1.0)
                except (asyncio.CancelledError, asyncio.TimeoutError):
                    pass

        self._tasks.clear()
        logger.debug("BrowserAgent cleanup complete")

    def _extract_task_from_messages(self, messages: list[dict]) -> str | None:
        """Extract the most recent user task from messages.

        Args:
            messages: List of message dicts

        Returns:
            Task string or None
        """
        if not messages:
            return None

        for msg in reversed(messages):
            if isinstance(msg, dict) and msg.get("role") == "user":
                content = msg.get("content", "")
                if content:
                    return content

        return None

    def _extract_browser_result(self, run_result: Any) -> str:
        """Extract human-readable result from BrowserUse run result.

        BrowserUse returns an AgentHistoryList with:
        - all_results: List of ActionResult objects
        - all_model_outputs: List of model outputs

        Args:
            run_result: The result from bu_agent.run()

        Returns:
            Human-readable summary string
        """
        if run_result is None:
            return "Browser task completed."

        # Handle AgentHistoryList
        if hasattr(run_result, 'all_results'):
            results = []
            has_error = False

            for action_result in run_result.all_results:
                # Check for extracted content
                if hasattr(action_result, 'extracted_content') and action_result.extracted_content:
                    results.append(action_result.extracted_content)

                # Check for long_term_memory (action description)
                if hasattr(action_result, 'long_term_memory') and action_result.long_term_memory:
                    results.append(action_result.long_term_memory)

                # Track errors
                if hasattr(action_result, 'error') and action_result.error:
                    has_error = True
                    results.append(f"Error: {action_result.error}")

                # Check if done
                if hasattr(action_result, 'is_done') and action_result.is_done:
                    if hasattr(action_result, 'success') and action_result.success is not None:
                        results.append(f"Task completed: {action_result.success}")

            # Deduplicate and clean
            seen = set()
            clean_results = []
            for r in results:
                if r and r not in seen and not r.startswith("Error:"):
                    seen.add(r)
                    clean_results.append(r)

            if clean_results:
                summary = "\n".join(clean_results[-5:])  # Last 5 unique results
                if has_error:
                    summary = f"Task encountered issues:\n{summary}"
                return summary

        # Handle string result
        if isinstance(run_result, str):
            return run_result

        # Handle dict result
        if isinstance(run_result, dict):
            return str(run_result)

        # Fallback
        return "Browser task completed."

    def __repr__(self) -> str:
        return f"BrowserAgent(name={self.name!r})"
