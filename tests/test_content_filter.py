

from __future__ import annotations

import unittest

from core.content_filter import filter_for_prompt


class ContextFilterTests(unittest.TestCase):
    def test_redacts_credentials_and_prefers_relevant_lines(self) -> None:
        text = "API_KEY=do-not-send\nProject IKONYA uses Python\nUnrelated grocery notes"
        filtered = filter_for_prompt(text, "Tell me about the IKONYA project")
        self.assertNotIn("do-not-send", filtered)
        self.assertIn("IKONYA", filtered)
