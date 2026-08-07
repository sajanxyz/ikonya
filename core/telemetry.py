"""Local operational audit trail with secret-aware metadata redaction."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator, Mapping

from config import Settings, get_settings
from core.contracts import ToolResult, utc_now


class TelemetryService:
    """Persists capability outcomes for diagnosis and recovery without raw secrets."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS action_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, plan_id TEXT NOT NULL, step_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL, success INTEGER NOT NULL, message TEXT NOT NULL,
                    arguments_json TEXT NOT NULL, created_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS recovery_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, plan_id TEXT NOT NULL, step_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL, action TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL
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

    def record(self, plan_id: str, step_id: str, result: ToolResult, arguments: Mapping[str, Any]) -> None:
        safe_arguments = {
            key: "[redacted]" if any(marker in key.casefold() for marker in ("key", "token", "password", "secret")) else value
            for key, value in arguments.items()
        }
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO action_audit(plan_id, step_id, tool_name, success, message, arguments_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (plan_id, step_id, result.tool_name, int(result.ok), result.message[:2000], json.dumps(safe_arguments), utc_now()),
            )

    def record_recovery(self, plan_id: str, step_id: str, tool_name: str, action: str, message: str) -> None:
        """Record why a bounded retry, stop, or user handoff occurred."""
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO recovery_audit(plan_id, step_id, tool_name, action, message, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (plan_id, step_id, tool_name, action, message[:2000], utc_now()),
            )
