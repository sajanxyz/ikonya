"""Bounded recovery analysis for failed, approved capability calls."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from core.contracts import ToolResult
from core.tooling import ToolSpec


class RecoveryAction(str, Enum):
    """The only recovery outcomes an executor is permitted to take."""

    RETRY = "retry"
    ASK_USER = "ask_user"
    STOP = "stop"


@dataclass(frozen=True, slots=True)
class RecoveryDecision:
    """A transparent recovery decision without exposing internal chain-of-thought."""

    action: RecoveryAction
    message: str


class RecoveryManager:
    """Chooses safe recovery paths from tool metadata and observed results."""

    def decide(self, spec: ToolSpec, result: ToolResult, attempt: int) -> RecoveryDecision:
        """Return a bounded action; never retry a non-idempotent side effect."""
        if result.ok:
            return RecoveryDecision(RecoveryAction.STOP, "Capability completed.")
        if spec.idempotent and attempt < spec.max_attempts:
            return RecoveryDecision(RecoveryAction.RETRY, f"Retrying {spec.name} after a recoverable failure.")
        message = result.message.casefold()
        if any(marker in message for marker in ("unknown app", "not found", "not configured", "missing")):
            return RecoveryDecision(
                RecoveryAction.ASK_USER,
                f"I could not complete {spec.name}. Please provide a valid alternative or the missing detail.",
            )
        return RecoveryDecision(RecoveryAction.STOP, f"{spec.name} did not complete and has no safe automatic recovery.")
