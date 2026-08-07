"""Tests for planning validation, authorization, recovery, and execution memory."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from config import Settings
from core.contracts import RiskLevel, ToolResult
from core.conversation import ConversationManager
from core.execution import PlanExecutor
from core.execution_memory import ExecutionMemory
from core.planning import PlanningError, SemanticPlanner
from core.policy import ActionPolicy
from core.recovery import RecoveryManager
from core.telemetry import TelemetryService
from core.tooling import ParameterSpec, ToolRegistry, ToolSpec


class _Backend:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def generate_json(self, system_instruction: str, user_request: str) -> dict:
        return self.payload


class AgentExecutionTests(unittest.TestCase):
    def _settings(self, root: Path) -> Settings:
        return Settings(data_dir=root, log_dir=root / "logs", gemini_api_key="test-key")

    def test_planner_rejects_unregistered_capability(self) -> None:
        planner = SemanticPlanner(
            _Backend({"intent": "bad", "reply": "", "steps": [{"tool": "invented", "arguments": {}}]}), ToolRegistry()
        )
        with self.assertRaises(PlanningError):
            planner.plan("Do something", "")

    def test_medium_capability_needs_then_remembers_explicit_trust(self) -> None:
        def write_note(content: str) -> str:
            return f"Saved {content}"

        registry = ToolRegistry()
        registry.register(
            ToolSpec("write_note", "Write a note", write_note, (ParameterSpec("content", "Content"),), RiskLevel.MEDIUM)
        )
        payload = {
            "intent": "write_note",
            "reply": "I can save that.",
            "confidence": 1,
            "steps": [{"id": "save", "objective": "Save note", "tool": "write_note", "arguments": {"content": "hello"}}],
        }
        with tempfile.TemporaryDirectory() as temporary_directory:
            policy = ActionPolicy(registry, settings=self._settings(Path(temporary_directory)))
            plan = SemanticPlanner(_Backend(payload), registry).plan("Save hello", "")
            self.assertTrue(policy.evaluate(plan).needs_confirmation)
            policy.request_confirmation(plan)
            decision, pending = policy.resolve("confirm and remember")
            self.assertEqual(decision, "approved_and_trusted")
            self.assertIsNotNone(pending)
            policy.grant_medium_risk_trust(plan)
            self.assertTrue(policy.evaluate(plan).allowed)

    def test_executor_retries_idempotent_work_and_records_skill_metric(self) -> None:
        calls = 0

        def flaky_status(target: str) -> ToolResult:
            nonlocal calls
            calls += 1
            if calls == 1:
                return ToolResult("flaky_status", False, "Temporary connection failure", recoverable=True)
            return ToolResult("flaky_status", True, f"Found {target}")

        registry = ToolRegistry()
        registry.register(
            ToolSpec(
                "flaky_status",
                "Read a transient status",
                flaky_status,
                (ParameterSpec("target", "Status target"),),
                RiskLevel.LOW,
                idempotent=True,
                max_attempts=2,
            )
        )
        payload = {
            "intent": "inspect_status",
            "reply": "", "confidence": 0.9,
            "steps": [{"id": "inspect", "objective": "Inspect status", "tool": "flaky_status", "arguments": {"target": "network"}}],
        }
        with tempfile.TemporaryDirectory() as temporary_directory:
            settings = self._settings(Path(temporary_directory))
            plan = SemanticPlanner(_Backend(payload), registry).plan("Check network", "")
            execution_memory = ExecutionMemory(settings)
            executor = PlanExecutor(registry, TelemetryService(settings), RecoveryManager(), execution_memory)
            results = executor.execute(plan)
            self.assertTrue(results[0].ok)
            self.assertEqual(calls, 2)
            metrics = execution_memory.metrics_for("inspect_status")
            self.assertEqual(metrics["successes"], 1)  # type: ignore[index]
            self.assertEqual(metrics["failures"], 0)  # type: ignore[index]

    def test_conversation_holds_medium_action_until_confirmation(self) -> None:
        calls: list[str] = []

        def write_note(content: str) -> str:
            calls.append(content)
            return "Note saved"

        registry = ToolRegistry()
        registry.register(
            ToolSpec("write_note", "Write a note", write_note, (ParameterSpec("content", "Content"),), RiskLevel.MEDIUM)
        )
        payload = {
            "intent": "write_note", "reply": "", "confidence": 1,
            "steps": [{"id": "save", "objective": "Save the note", "tool": "write_note", "arguments": {"content": "hello"}}],
        }
        with tempfile.TemporaryDirectory() as temporary_directory:
            settings = self._settings(Path(temporary_directory))
            from core.memory import MemoryService

            manager = ConversationManager(
                planner=SemanticPlanner(_Backend(payload), registry),
                policy=ActionPolicy(registry, settings=settings),
                executor=PlanExecutor(registry, TelemetryService(settings), RecoveryManager(), ExecutionMemory(settings)),
                memory=MemoryService(settings),
                context_builder=lambda _: "",
            )
            first = manager.process("Save a note")
            self.assertTrue(first.needs_confirmation)
            self.assertEqual(calls, [])
            second = manager.process("confirm")
            self.assertIn("Completed", second.text)
            self.assertEqual(calls, ["hello"])
