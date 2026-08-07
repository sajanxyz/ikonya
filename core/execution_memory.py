"""Performance memory that turns completed plans into reusable operational knowledge."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from typing import Iterator, Sequence

from config import Settings, get_settings
from core.contracts import TaskPlan, ToolResult, utc_now


class ExecutionMemory:
    """Stores aggregate task success, failures, and practical improvement signals."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS execution_runs (
                    plan_id TEXT PRIMARY KEY, intent TEXT NOT NULL, plan_json TEXT NOT NULL,
                    success INTEGER NOT NULL, failure_summary TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS execution_skill_metrics (
                    intent TEXT PRIMARY KEY, attempts INTEGER NOT NULL, successes INTEGER NOT NULL,
                    failures INTEGER NOT NULL, last_failure TEXT NOT NULL, suggested_improvement TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._settings.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def record(self, plan: TaskPlan, results: Sequence[ToolResult]) -> None:
        """Persist a completed plan and merge it into its intent-level skill metric."""
        failures = [result.message[:500] for result in results if not result.ok]
        success = not failures and bool(results or not plan.steps)
        failure_summary = " | ".join(failures)
        improvement = self._improvement_for(failures)
        with self._connect() as connection:
            connection.execute(
                """INSERT OR REPLACE INTO execution_runs(plan_id, intent, plan_json, success, failure_summary, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (plan.id, plan.intent, json.dumps(asdict(plan), ensure_ascii=False), int(success), failure_summary, utc_now()),
            )
            connection.execute(
                """INSERT INTO execution_skill_metrics(intent, attempts, successes, failures, last_failure,
                   suggested_improvement, updated_at) VALUES (?, 1, ?, ?, ?, ?, ?)
                   ON CONFLICT(intent) DO UPDATE SET attempts=attempts+1, successes=successes+excluded.successes,
                   failures=failures+excluded.failures, last_failure=excluded.last_failure,
                   suggested_improvement=excluded.suggested_improvement, updated_at=excluded.updated_at""",
                (plan.intent, int(success), int(not success), failure_summary, improvement, utc_now()),
            )

    @staticmethod
    def _improvement_for(failures: Sequence[str]) -> str:
        if not failures:
            return "No recovery improvement is currently needed."
        text = " ".join(failures).casefold()
        if "not found" in text or "unknown app" in text:
            return "Validate the target before execution and offer an alternative target when discovery fails."
        if "not configured" in text:
            return "Request the missing configuration before repeating this task."
        return "Retain the failure context and request user guidance before retrying a non-idempotent action."

    def metrics_for(self, intent: str) -> dict[str, object] | None:
        """Return a task skill's success rate and last observed improvement signal."""
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM execution_skill_metrics WHERE intent = ?", (intent,)).fetchone()
        if not row:
            return None
        attempts = int(row["attempts"])
        return {
            "intent": row["intent"],
            "attempts": attempts,
            "successes": int(row["successes"]),
            "failures": int(row["failures"]),
            "success_rate": int(row["successes"]) / attempts if attempts else 0.0,
            "last_failure": row["last_failure"],
            "suggested_improvement": row["suggested_improvement"],
        }
