

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from config import Settings
from services.model_router import ModelRouter, TaskKind


class _Response:
    def __init__(self, status_code: int, body: dict) -> None:
        self.status_code = status_code
        self._body = body

    def json(self) -> dict:
        return self._body


class _Session:
    def __init__(self, post_responses: list[_Response]) -> None:
        self.post_responses = post_responses
        self.get_calls: list[dict] = []
        self.post_calls: list[dict] = []

    def get(self, url: str, **kwargs: object) -> _Response:
        self.get_calls.append({"url": url, **kwargs})
        return _Response(
            200,
            {"models": [{"name": f"models/{model}"} for model in (
                "gemini-3.6-flash", "gemini-3.5-flash", "gemini-2.5-pro", "gemini-2.5-flash",
                "gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-embedding-2",
            )]},
        )

    def post(self, url: str, **kwargs: object) -> _Response:
        self.post_calls.append({"url": url, **kwargs})
        return self.post_responses.pop(0)


class ModelRouterTests(unittest.TestCase):
    def _settings(self, root: Path) -> Settings:
        return Settings(data_dir=root, log_dir=root / "logs", gemini_api_keys=("key-one", "key-two"))

    def test_rate_limited_key_fails_over_to_next_healthy_key(self) -> None:
        responses = [
            _Response(429, {"error": {"message": "Rate limit reached"}}),
            _Response(200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}], "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 2}}),
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            session = _Session(responses)
            router = ModelRouter(self._settings(Path(temporary_directory)), session=session)  
            response = router.generate_content([{"role": "user", "parts": [{"text": "Hello"}]}])

            self.assertIn("candidates", response)
            self.assertEqual(len(session.get_calls), 2)
            self.assertEqual(session.post_calls[0]["headers"]["X-goog-api-key"], "key-one")  
            self.assertEqual(session.post_calls[1]["headers"]["X-goog-api-key"], "key-two")  
            states = router.health_snapshot()
            self.assertEqual(states[1]["input_tokens"], 3)
            self.assertEqual(states[1]["output_tokens"], 2)
            usage = router.usage_snapshot()
            self.assertEqual(sum(item["requests"] for item in usage), 2)
            self.assertEqual(sum(item["failures"] for item in usage), 1)

    def test_engineering_and_fast_tasks_choose_different_primary_models(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            router = ModelRouter(self._settings(Path(temporary_directory)), session=_Session([]))  
            self.assertEqual(router.classify_task("Perform a security review of this system design"), TaskKind.ENGINEERING)
            self.assertEqual(router.classify_task("Extract the email address"), TaskKind.FAST)
            self.assertEqual(router.model_chain(TaskKind.ENGINEERING)[0], "gemini-2.5-pro")
            self.assertEqual(router.model_chain(TaskKind.FAST)[0], "gemini-3.5-flash-lite")

    def test_embedding_uses_embedding_model_and_tracks_key_success(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            session = _Session([_Response(200, {"embedding": {"values": [0.5, 0.25]}})])
            router = ModelRouter(self._settings(Path(temporary_directory)), session=session)  
            vector = router.embed("Remember this preference")

            self.assertEqual(vector, [0.5, 0.25])
            self.assertIn("gemini-embedding-2:embedContent", session.post_calls[0]["url"])  
            self.assertEqual(router.health_snapshot()[0]["successes"], 1)
