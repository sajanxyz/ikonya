"""Typed capability registry and safe adapter for IKONYA tools."""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Protocol

from core.contracts import RiskLevel, ToolResult
from core.logging import logger


class ToolInvocationError(ValueError):
    """Raised when a planner proposes an invalid invocation."""


class ToolHandler(Protocol):
    """A callable capability exposed to the reasoning system."""

    def __call__(self, **kwargs: Any) -> str | ToolResult: ...


@dataclass(frozen=True, slots=True)
class ParameterSpec:
    """One JSON-schema-like tool input exposed to the planner."""

    name: str
    description: str
    kind: str = "string"
    required: bool = True
    enum: tuple[str, ...] = ()

    def as_schema(self) -> dict[str, Any]:
        schema: dict[str, Any] = {"type": self.kind, "description": self.description}
        if self.enum:
            schema["enum"] = list(self.enum)
        return schema


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Declarative description of a capability, separate from its implementation."""

    name: str
    description: str
    handler: ToolHandler
    parameters: tuple[ParameterSpec, ...] = ()
    risk: RiskLevel = RiskLevel.LOW
    idempotent: bool = False
    max_attempts: int = 1
    tags: tuple[str, ...] = ()

    def planner_schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                "type": "object",
                "properties": {parameter.name: parameter.as_schema() for parameter in self.parameters},
                "required": [parameter.name for parameter in self.parameters if parameter.required],
            },
            "risk": self.risk.name.lower(),
        }


class ToolRegistry:
    """The only supported route from a model plan to an actual side effect."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        """Register a tool once, rejecting ambiguous names and invalid signatures."""
        if not spec.name.replace("_", "").isalnum() or not spec.name:
            raise ValueError(f"Invalid tool name: {spec.name!r}")
        if spec.name in self._tools:
            raise ValueError(f"Tool already registered: {spec.name}")
        signature = inspect.signature(spec.handler)
        parameter_names = set(signature.parameters)
        declared_names = {parameter.name for parameter in spec.parameters}
        if not declared_names.issubset(parameter_names):
            unknown = ", ".join(sorted(declared_names - parameter_names))
            raise ValueError(f"Tool {spec.name} declares parameters absent from its handler: {unknown}")
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec:
        try:
            return self._tools[name]
        except KeyError as error:
            raise ToolInvocationError(f"IKONYA does not have a capability named {name!r}") from error

    def all(self) -> tuple[ToolSpec, ...]:
        return tuple(self._tools.values())

    def planner_schemas(self) -> list[dict[str, Any]]:
        return [tool.planner_schema() for tool in self._tools.values()]

    def invoke(self, name: str, arguments: Mapping[str, Any]) -> ToolResult:
        """Validate and invoke one declared capability without leaking tracebacks."""
        spec = self.get(name)
        if not isinstance(arguments, Mapping):
            raise ToolInvocationError(f"Arguments for {name} must be an object")
        allowed = {parameter.name for parameter in spec.parameters}
        unknown = set(arguments) - allowed
        if unknown:
            raise ToolInvocationError(f"Unsupported argument(s) for {name}: {', '.join(sorted(unknown))}")
        missing = [parameter.name for parameter in spec.parameters if parameter.required and parameter.name not in arguments]
        if missing:
            raise ToolInvocationError(f"Missing required argument(s) for {name}: {', '.join(missing)}")
        for parameter in spec.parameters:
            if parameter.name in arguments and not self._matches_kind(arguments[parameter.name], parameter.kind):
                raise ToolInvocationError(f"Argument {parameter.name!r} for {name} must be {parameter.kind}")
            if parameter.enum and parameter.name in arguments and arguments[parameter.name] not in parameter.enum:
                raise ToolInvocationError(f"Argument {parameter.name!r} for {name} must be one of {', '.join(parameter.enum)}")
        try:
            value = spec.handler(**dict(arguments))
            if isinstance(value, ToolResult):
                return value
            message = str(value).strip() or f"{name} completed."
            failure = message.casefold().startswith(("error", "failed", "unknown", "could not", "no file"))
            return ToolResult(name, not failure, message, recoverable=False)
        except Exception as error:
            logger.exception("Tool execution failed: %s", name)
            return ToolResult(name, False, f"{name} could not complete: {error}", recoverable=spec.idempotent)

    @staticmethod
    def _matches_kind(value: Any, kind: str) -> bool:
        if kind == "string":
            return isinstance(value, str)
        if kind == "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        if kind == "number":
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        if kind == "boolean":
            return isinstance(value, bool)
        if kind == "object":
            return isinstance(value, Mapping)
        return False
