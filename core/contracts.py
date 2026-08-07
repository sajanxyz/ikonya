"""Stable domain contracts shared across IKONYA systems.

Keeping cross-system data in one small, dependency-free module prevents the
brain, planner, memory, and automation layers from importing each other.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import IntEnum
from typing import Any, Mapping
from uuid import uuid4


def utc_now() -> str:
    """Return an unambiguous UTC timestamp suitable for persistence."""
    return datetime.now(timezone.utc).isoformat()


class RiskLevel(IntEnum):
    """Impact classification used by the authorization gate."""

    READ_ONLY = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


@dataclass(frozen=True, slots=True)
class ToolCall:
    """A validated, semantic instruction to invoke one registered capability."""

    tool_name: str
    arguments: Mapping[str, Any] = field(default_factory=dict)
    rationale: str = ""


@dataclass(frozen=True, slots=True)
class PlanStep:
    """One ordered operation in a task plan."""

    id: str
    objective: str
    tool_call: ToolCall | None = None
    requires_success_of: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class TaskPlan:
    """Planner output before it reaches the action authorization boundary."""

    id: str
    user_request: str
    intent: str
    response_if_no_action: str
    steps: tuple[PlanStep, ...] = ()
    confidence: float = 0.0
    created_at: str = field(default_factory=utc_now)

    @classmethod
    def conversation(cls, request: str, response: str) -> "TaskPlan":
        return cls(
            id=str(uuid4()),
            user_request=request,
            intent="conversation",
            response_if_no_action=response,
            confidence=1.0,
        )


@dataclass(frozen=True, slots=True)
class ToolResult:
    """Result of a tool call, without exposing implementation exceptions."""

    tool_name: str
    ok: bool
    message: str
    data: Mapping[str, Any] = field(default_factory=dict)
    recoverable: bool = False


@dataclass(frozen=True, slots=True)
class TurnOutcome:
    """The externally visible result of processing one user utterance."""

    text: str
    plan: TaskPlan
    tool_results: tuple[ToolResult, ...] = ()
    needs_confirmation: bool = False
    confirmation_prompt: str | None = None


def as_json(value: Any) -> dict[str, Any]:
    """Convert a dataclass contract into JSON-compatible data."""
    return asdict(value)
