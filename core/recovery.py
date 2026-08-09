

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from core.contracts import ToolResult
from core.tooling import ToolSpec


class RecoveryAction(str, Enum):
    

    RETRY = "retry"
    ASK_USER = "ask_user"
    STOP = "stop"


@dataclass(frozen=True, slots=True)
class RecoveryDecision:
    

    action: RecoveryAction
    message: str


class RecoveryManager:
    

    def decide(self, spec: ToolSpec, result: ToolResult, attempt: int) -> RecoveryDecision:
        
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
