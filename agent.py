"""IKONYA runtime composition root.

Gemini supplies semantic plans, but capability execution is mediated by the
registry, policy, confirmation, recovery, audit, and memory subsystems below.
"""

from __future__ import annotations

import threading

from core.capabilities import build_default_registry
from core.context import build_system_context
from core.conversation import ConversationManager
from core.execution import PlanExecutor
from core.execution_memory import ExecutionMemory
from core.memory import get_memory
from core.planning import SemanticPlanner
from core.policy import ActionPolicy
from core.recovery import RecoveryManager
from core.telemetry import TelemetryService
from services.ai_client import GeminiClient, get_ai_client


class IkonyaRuntime:
    """Composes independently testable systems into one operational assistant."""

    def __init__(self, client: GeminiClient | None = None) -> None:
        registry = build_default_registry()
        telemetry = TelemetryService()
        self.conversation = ConversationManager(
            planner=SemanticPlanner(client or get_ai_client(), registry),
            policy=ActionPolicy(registry),
            executor=PlanExecutor(registry, telemetry, RecoveryManager(), ExecutionMemory()),
            memory=get_memory(),
            context_builder=build_system_context,
        )

    def process(self, user_input: str) -> str:
        """Run one complete, safe agent turn and return user-facing text."""
        return self.conversation.process(user_input).text


_runtime: IkonyaRuntime | None = None
_runtime_lock = threading.Lock()


def get_runtime() -> IkonyaRuntime:
    """Create the process runtime once so confirmations persist across turns."""
    global _runtime
    if _runtime is None:
        with _runtime_lock:
            if _runtime is None:
                _runtime = IkonyaRuntime()
    return _runtime


def run_agent(user_input: str) -> str:
    """Backward-compatible public entry point for text and voice interfaces."""
    return get_runtime().process(user_input)
