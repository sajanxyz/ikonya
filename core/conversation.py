"""Conversation manager coordinating memory, planning, authorization, and action."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from core.contracts import TaskPlan, ToolResult, TurnOutcome
from core.execution import PlanExecutor
from core.logging import logger
from core.memory import MemoryService
from core.planning import PlanningError, SemanticPlanner
from core.policy import ActionPolicy


@dataclass(slots=True)
class ConversationManager:
    """The central intelligence loop for one IKONYA session."""

    planner: SemanticPlanner
    policy: ActionPolicy
    executor: PlanExecutor
    memory: MemoryService
    context_builder: Callable[[str], str]
    session_id: str = "default"

    def process(self, user_input: str) -> TurnOutcome:
        """Process a turn while making state-changing actions explicit and auditable."""
        request = user_input.strip()
        if not request:
            return TurnOutcome("I did not catch that, Boss. Please say it again.", TaskPlan.conversation("", ""))

        resolution, pending = self.policy.resolve(request)
        if resolution in {"approved", "approved_and_trusted"} and pending:
            if resolution == "approved_and_trusted":
                self.policy.grant_medium_risk_trust(pending.plan)
            results = self.executor.execute(pending.plan)
            outcome = TurnOutcome(self._render_execution(results), pending.plan, results)
            return self._remember(request, outcome)
        if resolution == "rejected" and pending:
            outcome = TurnOutcome("Cancelled. I have not performed that action.", pending.plan)
            return self._remember(request, outcome)
        if resolution == "expired" and pending:
            outcome = TurnOutcome("That confirmation expired, so I did not perform the action.", pending.plan)
            return self._remember(request, outcome)
        if resolution == "waiting" and pending:
            outcome = TurnOutcome(pending.prompt, pending.plan, needs_confirmation=True, confirmation_prompt=pending.prompt)
            return self._remember(request, outcome)

        try:
            plan = self.planner.plan(request, self.context_builder(request))
        except PlanningError as error:
            logger.warning("Unable to create plan: %s", error)
            outcome = TurnOutcome(
                "I could not reach my planning system just now. Please try again in a moment.",
                TaskPlan.conversation(request, ""),
            )
            return self._remember(request, outcome)
        if not plan.steps:
            return self._remember(request, TurnOutcome(plan.response_if_no_action, plan))

        decision = self.policy.evaluate(plan)
        if not decision.allowed and not decision.needs_confirmation:
            outcome = TurnOutcome(f"I cannot execute that plan: {decision.reason}", plan)
            return self._remember(request, outcome)
        if decision.needs_confirmation:
            pending = self.policy.request_confirmation(plan)
            outcome = TurnOutcome(pending.prompt, plan, needs_confirmation=True, confirmation_prompt=pending.prompt)
            return self._remember(request, outcome)
        results = self.executor.execute(plan)
        return self._remember(request, TurnOutcome(self._render_execution(results), plan, results))

    def _remember(self, user_input: str, outcome: TurnOutcome) -> TurnOutcome:
        try:
            self.memory.record_turn(user_input, outcome.text, session_id=self.session_id)
        except Exception:
            logger.exception("Could not persist conversation memory")
        return outcome

    @staticmethod
    def _render_execution(results: tuple[ToolResult, ...]) -> str:
        if not results:
            return "Nothing needed to be changed."
        succeeded = [result.message for result in results if result.ok]
        failed = [result.message for result in results if not result.ok]
        fragments = []
        if succeeded:
            fragments.append("Completed: " + " ".join(succeeded))
        if failed:
            fragments.append("Needs attention: " + " ".join(failed))
        return " ".join(fragments)
