"""Tests for compact, durable conversational memory."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from config import Settings
from core.memory import MemoryService


class MemoryServiceTests(unittest.TestCase):
    def test_extracts_facts_compacts_turns_and_retrieves_memory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            settings = Settings(
                data_dir=root,
                log_dir=root / "logs",
                gemini_api_key="test-key",
                recent_turn_limit=4,
                summary_turn_threshold=3,
            )
            memory = MemoryService(settings)
            for user, assistant in (
                ("My name is Maya", "Nice to meet you, Maya."),
                ("I live in Kathmandu", "Noted."),
                ("I prefer dark mode", "I will remember that."),
                ("Help me plan my study session", "Sure."),
                ("Make it a two hour session", "Done."),
            ):
                memory.record_turn(user, assistant)

            self.assertEqual(memory.get_fact("profile:name").value, "Maya")  # type: ignore[union-attr]
            self.assertEqual(memory.get_fact("profile:location").value, "Kathmandu")  # type: ignore[union-attr]
            self.assertLessEqual(len(memory.get_recent_turns(limit=99)), 4)
            retrieved = memory.retrieve("What is my name and where do I live?")
            self.assertIn("profile:name", {fact.key for fact in retrieved.facts})
