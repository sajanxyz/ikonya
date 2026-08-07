"""Dependency-aware execution and bounded recovery for approved task plans."""

from __future__ import annotations

from core.contracts import TaskPlan, ToolResult
from core.execution_memory import ExecutionMemory
from core.logging import logger
from core.recovery import RecoveryAction, RecoveryManager
from core.telemetry import TelemetryService
from core.tooling import ToolInvocationError, ToolRegistry


class PlanExecutor:
    """Executes semantic steps in order and retries only safe idempotent work."""

    def __init__(
        self,
        registry: ToolRegistry,
        telemetry: TelemetryService,
        recovery: RecoveryManager,
        execution_memory: ExecutionMemory,
    ) -> None:
        self._registry = registry
        self._telemetry = telemetry
        self._recovery = recovery
        self._execution_memory = execution_memory

    def execute(self, plan: TaskPlan) -> tuple[ToolResult, ...]:
        results: list[ToolResult] = []
        completed: dict[str, bool] = {}
        for step in plan.steps:
            if any(not completed.get(dependency, False) for dependency in step.requires_success_of):
                result = ToolResult("plan", False, f"Skipped '{step.objective}' because a required step failed.")
                results.append(result)
                completed[step.id] = False
                continue
            if not step.tool_call:
                completed[step.id] = True
                continue
            try:
                spec = self._registry.get(step.tool_call.tool_name)
                attempts = spec.max_attempts if spec.idempotent else 1
                result = ToolResult(spec.name, False, "Tool was not invoked.")
                for attempt in range(1, max(1, attempts) + 1):
                    result = self._registry.invoke(spec.name, step.tool_call.arguments)
                    recovery = self._recovery.decide(spec, result, attempt)
                    self._telemetry.record_recovery(plan.id, step.id, spec.name, recovery.action.value, recovery.message)
                    if result.ok or recovery.action is not RecoveryAction.RETRY:
                        break
                self._telemetry.record(plan.id, step.id, result, step.tool_call.arguments)
            except ToolInvocationError as error:
                logger.warning("Plan %s proposed invalid tool invocation: %s", plan.id, error)
                result = ToolResult(step.tool_call.tool_name, False, str(error))
            results.append(result)
            completed[step.id] = result.ok
        complete_results = tuple(results)
        self._execution_memory.record(plan, complete_results)
        return complete_results
