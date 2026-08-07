"""Unit tests for Gemini request construction and response parsing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from config import Settings
from services.ai_client import GeminiClient, GeminiMessage


class _Response:
    ok = True
    status_code = 200

    @staticmethod
    def json() -> dict:
        return {"candidates": [{"content": {"parts": [{"text": "Gemini connected."}]}}]}


class _Session:
    def __init__(self) -> None:
        self.calls: list[tuple[tuple, dict]] = []

    def post(self, *args: object, **kwargs: object) -> _Response:
        self.calls.append((args, kwargs))
        return _Response()


class GeminiClientTests(unittest.TestCase):
    def test_sends_google_endpoint_key_and_system_instruction(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            settings = Settings(
                data_dir=root, log_dir=root / "logs", gemini_api_key="test-key", gemini_model="gemini-flash-latest"
            )
            session = _Session()
            client = GeminiClient(settings, session=session)  # type: ignore[arg-type]

            response = client.chat([GeminiMessage("user", "Ping")], system_instruction="Be brief.")

            self.assertEqual(response, "Gemini connected.")
            args, kwargs = session.calls[0]
            self.assertTrue(str(args[0]).endswith("/models/gemini-flash-latest:generateContent"))
            self.assertEqual(kwargs["headers"]["X-goog-api-key"], "test-key")  # type: ignore[index]
            self.assertEqual(kwargs["json"]["systemInstruction"]["parts"][0]["text"], "Be brief.")  # type: ignore[index]
