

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
from services.model_router import ModelRouter, get_model_router


class IkonyaRuntime:
    

    def __init__(self, client: ModelRouter | None = None) -> None:
        registry = build_default_registry()
        telemetry = TelemetryService()
        self.conversation = ConversationManager(
            planner=SemanticPlanner(client or get_model_router(), registry),
            policy=ActionPolicy(registry),
            executor=PlanExecutor(registry, telemetry, RecoveryManager(), ExecutionMemory()),
            memory=get_memory(),
            context_builder=build_system_context,
        )

    def process(self, user_input: str) -> str:
        
        return self.conversation.process(user_input).text


_runtime: IkonyaRuntime | None = None
_runtime_lock = threading.Lock()


def get_runtime() -> IkonyaRuntime:
    
    global _runtime
    if _runtime is None:
        with _runtime_lock:
            if _runtime is None:
                _runtime = IkonyaRuntime()
    return _runtime


def run_agent(user_input: str) -> str:
    
    return get_runtime().process(user_input)
