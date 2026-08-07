"""Authorization policy for plans that can affect the user's computer."""

from __future__ import annotations

import re
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterator

from config import Settings, get_settings
from core.contracts import RiskLevel, TaskPlan
from core.tooling import ToolRegistry


@dataclass(frozen=True, slots=True)
class AuthorizationDecision:
    """Whether a plan can execute now or needs an explicit approval."""

    allowed: bool
    needs_confirmation: bool
    reason: str = ""


@dataclass(frozen=True, slots=True)
class PendingConfirmation:
    """A short-lived plan waiting for the user to approve or reject it."""

    plan: TaskPlan
    prompt: str
    expires_at: datetime


class ActionPolicy:
    """Requires confirmation for high-impact and irreversible operations."""

    def __init__(
        self, registry: ToolRegistry, confirmation_ttl_seconds: int = 300, settings: Settings | None = None
    ) -> None:
        self._registry = registry
        self._settings = settings or get_settings()
        self._ttl = timedelta(seconds=confirmation_ttl_seconds)
        self._pending: PendingConfirmation | None = None
        self._lock = threading.RLock()
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS trusted_capabilities (
                    capability_name TEXT PRIMARY KEY, expires_at TEXT NOT NULL, granted_at TEXT NOT NULL
                )"""
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._settings.database_path, timeout=10)
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def evaluate(self, plan: TaskPlan) -> AuthorizationDecision:
        """Validate tool names and decide whether the plan is safe to run directly."""
        highest = RiskLevel.READ_ONLY
        try:
            for step in plan.steps:
                if step.tool_call:
                    highest = max(highest, self._registry.get(step.tool_call.tool_name).risk)
        except ValueError as error:
            return AuthorizationDecision(False, False, str(error))
        if highest >= RiskLevel.HIGH:
            return AuthorizationDecision(False, True, "This plan changes system or external state.")
        if highest >= RiskLevel.MEDIUM and not self._plan_is_trusted(plan):
            return AuthorizationDecision(False, True, "This plan needs approval before changing local or external state.")
        return AuthorizationDecision(True, False)

    def _plan_is_trusted(self, plan: TaskPlan) -> bool:
        """Trust is deliberately scoped to exact medium-risk capability names."""
        capability_names = [
            step.tool_call.tool_name
            for step in plan.steps
            if step.tool_call and self._registry.get(step.tool_call.tool_name).risk == RiskLevel.MEDIUM
        ]
        return bool(capability_names) and all(self._is_trusted(name) for name in capability_names)

    def _is_trusted(self, capability_name: str) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT expires_at FROM trusted_capabilities WHERE capability_name = ?", (capability_name,)
            ).fetchone()
            if not row:
                return False
            expires_at = datetime.fromisoformat(row[0])
            if expires_at <= datetime.now(timezone.utc):
                connection.execute("DELETE FROM trusted_capabilities WHERE capability_name = ?", (capability_name,))
                return False
            return True

    def grant_medium_risk_trust(self, plan: TaskPlan, days: int = 30) -> None:
        """Persist explicit, revocable trust only for medium-risk capabilities."""
        expiry = datetime.now(timezone.utc) + timedelta(days=days)
        with self._connect() as connection:
            for step in plan.steps:
                if not step.tool_call:
                    continue
                spec = self._registry.get(step.tool_call.tool_name)
                if spec.risk == RiskLevel.MEDIUM:
                    connection.execute(
                        """INSERT INTO trusted_capabilities(capability_name, expires_at, granted_at)
                           VALUES (?, ?, ?)
                           ON CONFLICT(capability_name) DO UPDATE SET expires_at=excluded.expires_at,
                           granted_at=excluded.granted_at""",
                        (spec.name, expiry.isoformat(), datetime.now(timezone.utc).isoformat()),
                    )

    def revoke_trust(self, capability_name: str) -> None:
        """Remove a remembered capability permission immediately."""
        with self._connect() as connection:
            connection.execute("DELETE FROM trusted_capabilities WHERE capability_name = ?", (capability_name,))

    def request_confirmation(self, plan: TaskPlan) -> PendingConfirmation:
        """Store a plan only after it has passed capability validation."""
        decision = self.evaluate(plan)
        if not decision.needs_confirmation:
            raise ValueError("Only a confirmation-required plan can be pending")
        descriptions = []
        for step in plan.steps:
            if step.tool_call:
                descriptions.append(f"{step.objective} ({step.tool_call.tool_name})")
        can_remember = all(
            self._registry.get(step.tool_call.tool_name).risk <= RiskLevel.MEDIUM
            for step in plan.steps
            if step.tool_call
        )
        suffix = " Say 'confirm' to proceed or 'cancel' to stop."
        if can_remember:
            suffix = " Say 'confirm' to proceed, 'confirm and remember' to trust these medium-risk capabilities for 30 days, or 'cancel' to stop."
        prompt = "I am ready to " + "; then ".join(descriptions) + "." + suffix
        pending = PendingConfirmation(plan, prompt, datetime.now(timezone.utc) + self._ttl)
        with self._lock:
            self._pending = pending
        return pending

    def resolve(self, user_text: str) -> tuple[str, PendingConfirmation | None]:
        """Interpret a response to the current confirmation only, never a new task intent."""
        with self._lock:
            pending = self._pending
            if not pending:
                return "none", None
            if datetime.now(timezone.utc) >= pending.expires_at:
                self._pending = None
                return "expired", pending
            normalized = re.sub(r"[^a-z ]", "", user_text.casefold()).strip()
            if normalized in {"confirm and remember", "yes and remember", "always allow"}:
                self._pending = None
                can_remember = all(
                    self._registry.get(step.tool_call.tool_name).risk <= RiskLevel.MEDIUM
                    for step in pending.plan.steps
                    if step.tool_call
                )
                return ("approved_and_trusted" if can_remember else "approved"), pending
            if normalized in {"confirm", "yes", "yes proceed", "go ahead", "do it", "approve"}:
                self._pending = None
                return "approved", pending
            if normalized in {"cancel", "no", "stop", "dont", "do not", "never mind"}:
                self._pending = None
                return "rejected", pending
            return "waiting", pending
