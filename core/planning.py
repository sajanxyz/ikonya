"""Natural-language task planning with strict, model-independent validation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping, Protocol
from uuid import uuid4

from core.contracts import PlanStep, TaskPlan, ToolCall
from core.logging import logger
from core.tooling import ToolInvocationError, ToolRegistry


class PlanningError(RuntimeError):
    """Raised when the planning model cannot produce a valid task plan."""


class PlanningBackend(Protocol):
    """Boundary that allows Gemini or a deterministic test backend to plan work."""

    def generate_json(self, system_instruction: str, user_request: str) -> Mapping[str, Any]: ...


_PLANNER_INSTRUCTION = """You are the IKONYA planning engine. Infer intent from natural language, then produce a
small safe execution plan. You are not allowed to invent tools, filesystem
paths, recipients, message content, or successful outcomes. If a requested
detail is missing, respond with a concise question and no steps. A tool is only
an optional capability; use no steps for ordinary conversation.

Return only a JSON object matching exactly this shape:
{
  "intent": "short_semantic_intent",
  "reply": "concise user-facing reply or pre-action acknowledgement",
  "confidence": 0.0,
  "steps": [
    {
      "id": "step_1",
      "objective": "human-readable semantic action",
      "tool": "registered_tool_name",
      "arguments": {"declared_argument": "value"},
      "depends_on": [],
      "rationale": "short operational rationale"
    }
  ]
}

Do not include hidden reasoning. Use at most six steps. The following are the
only registered tool definitions:
"""


@dataclass(slots=True)
class SemanticPlanner:
    """Converts validated structured model output into immutable domain plans."""

    backend: PlanningBackend
    registry: ToolRegistry

    def plan(self, user_request: str, runtime_context: str) -> TaskPlan:
        """Request and validate a plan; malformed model output is never executable."""
        request = user_request.strip()
        if not request:
            raise PlanningError("Cannot plan an empty request")
        schema = json.dumps(self.registry.planner_schemas(), ensure_ascii=False)
        system_instruction = f"{_PLANNER_INSTRUCTION}\n{schema}\n\nRuntime context:\n{runtime_context[:3000]}"
        try:
            raw = self.backend.generate_json(system_instruction, request)
        except Exception as error:
            raise PlanningError(f"Planning service unavailable: {error}") from error
        return self._parse(raw, request)

    def _parse(self, raw: Mapping[str, Any], user_request: str) -> TaskPlan:
        if not isinstance(raw, Mapping):
            raise PlanningError("Planner returned a non-object response")
        intent = self._bounded_string(raw.get("intent"), "conversation", 80)
        reply = self._bounded_string(raw.get("reply"), "I need a little more detail to help with that.", 1000)
        confidence = raw.get("confidence", 0.0)
        if not isinstance(confidence, (float, int)) or isinstance(confidence, bool):
            confidence = 0.0
        raw_steps = raw.get("steps", [])
        if not isinstance(raw_steps, list) or len(raw_steps) > 6:
            raise PlanningError("Planner returned an invalid number of steps")
        steps: list[PlanStep] = []
        known_ids: set[str] = set()
        for index, raw_step in enumerate(raw_steps, start=1):
            if not isinstance(raw_step, Mapping):
                raise PlanningError("Planner step must be an object")
            step_id = self._bounded_string(raw_step.get("id"), f"step_{index}", 48)
            if step_id in known_ids or not step_id.replace("_", "").isalnum():
                raise PlanningError("Planner step IDs must be unique identifiers")
            objective = self._bounded_string(raw_step.get("objective"), "Complete requested action", 300)
            tool_name = raw_step.get("tool")
            if not isinstance(tool_name, str) or not tool_name:
                raise PlanningError("Every executable step must specify a tool")
            try:
                self.registry.get(tool_name)
            except ToolInvocationError as error:
                raise PlanningError(f"Planner requested an unavailable capability: {tool_name}") from error
            arguments = raw_step.get("arguments", {})
            if not isinstance(arguments, Mapping):
                raise PlanningError("Tool arguments must be an object")
            dependencies = raw_step.get("depends_on", [])
            if not isinstance(dependencies, list) or any(not isinstance(item, str) or item not in known_ids for item in dependencies):
                raise PlanningError("A step may depend only on an earlier step")
            rationale = self._bounded_string(raw_step.get("rationale"), "", 300)
            steps.append(
                PlanStep(step_id, objective, ToolCall(tool_name, dict(arguments), rationale), tuple(dependencies))
            )
            known_ids.add(step_id)
        return TaskPlan(
            id=str(uuid4()),
            user_request=user_request,
            intent=intent,
            response_if_no_action=reply,
            steps=tuple(steps),
            confidence=max(0.0, min(float(confidence), 1.0)),
        )

    @staticmethod
    def _bounded_string(value: Any, fallback: str, limit: int) -> str:
        if not isinstance(value, str):
            return fallback
        return value.strip()[:limit] or fallback
