"""Orchestrator implementations.

Orchestrators coordinate multiple agents:
- SupervisorOrchestrator: Main agent delegates to workers
- CoordinatorOrchestrator: 4-phase workflow with parallel execution
- ParallelOrchestrator: Run multiple agents simultaneously
- SequentialOrchestrator: Chain of agents
- RouterOrchestrator: Route to specialized agent
"""

from app.orchestration.orchestrators.base import BaseOrchestrator, OrchestrationInput, OrchestrationOutput
from app.orchestration.orchestrators.supervisor import SupervisorOrchestrator
from app.orchestration.orchestrators.coordinator import CoordinatorOrchestrator, ParallelResult, Subtask

__all__ = [
    "BaseOrchestrator",
    "OrchestrationInput",
    "OrchestrationOutput",
    "SupervisorOrchestrator",
    "CoordinatorOrchestrator",
    "ParallelResult",
    "Subtask",
]
