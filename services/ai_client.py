"""Gemini REST client used by IKONYA's language-model boundary.

The implementation uses the documented ``generateContent`` HTTP endpoint,
which keeps the app independent of a heavyweight SDK and makes every request
shape explicit and testable.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping, Sequence
from urllib.parse import quote

import requests

from config import Settings, get_settings
from core.logging import logger


class AIConfigurationError(RuntimeError):
    """Raised when IKONYA is started without a Gemini API key."""


class AIServiceError(RuntimeError):
    """Raised for a failed or malformed Gemini API response."""


@dataclass(frozen=True, slots=True)
class GeminiMessage:
    """A text chat message sent to Gemini."""

    role: str
    text: str

    def as_payload(self) -> dict[str, Any]:
        return {"role": self.role, "parts": [{"text": self.text}]}


class GeminiClient:
    """Small, synchronous Gemini client with robust response validation."""

    def __init__(self, settings: Settings | None = None, *, session: requests.Session | None = None) -> None:
        self._settings = settings or get_settings()
        self._session = session or requests.Session()

    @property
    def is_configured(self) -> bool:
        return bool(self._settings.gemini_api_key)

    def generate_content(
        self,
        contents: Sequence[Mapping[str, Any]],
        *,
        system_instruction: str | None = None,
        tools: Sequence[Mapping[str, Any]] = (),
        generation_config: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Call Gemini and return its full JSON payload for text or function calls."""
        if not self.is_configured:
            raise AIConfigurationError("Gemini is not configured. Add GEMINI_API_KEY to .env and restart IKONYA.")
        if not contents:
            raise ValueError("Gemini requires at least one content message")
        url = f"{self._settings.gemini_base_url.rstrip('/')}/models/{quote(self._settings.gemini_model, safe='-_.')}:generateContent"
        payload: dict[str, Any] = {"contents": list(contents)}
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
        if tools:
            payload["tools"] = list(tools)
        config = {
            "temperature": self._settings.llm_temperature,
            "maxOutputTokens": self._settings.llm_max_tokens,
        }
        if generation_config:
            config.update(generation_config)
        payload["generationConfig"] = config
        try:
            response = self._session.post(
                url,
                headers={"Content-Type": "application/json", "X-goog-api-key": self._settings.gemini_api_key},
                json=payload,
                timeout=(10, 90),
            )
        except requests.RequestException as error:
            raise AIServiceError("Could not reach the Gemini API. Check the network and try again.") from error
        if not response.ok:
            try:
                detail = response.json().get("error", {}).get("message", "Unknown Gemini error")
            except ValueError:
                detail = "Unknown Gemini error"
            logger.warning("Gemini request failed with status %s: %s", response.status_code, detail)
            raise AIServiceError(f"Gemini request failed ({response.status_code}): {detail}")
        try:
            body = response.json()
        except ValueError as error:
            raise AIServiceError("Gemini returned a non-JSON response") from error
        if not body.get("candidates"):
            reason = body.get("promptFeedback", {}).get("blockReason", "no candidate was returned")
            raise AIServiceError(f"Gemini could not answer this request: {reason}")
        return body

    @staticmethod
    def extract_text(response: Mapping[str, Any]) -> str:
        """Extract all textual candidate parts while ignoring non-text tool parts."""
        try:
            parts = response["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError, TypeError) as error:
            raise AIServiceError("Gemini response did not contain candidate content") from error
        text = "".join(str(part["text"]) for part in parts if isinstance(part, Mapping) and part.get("text"))
        if not text.strip():
            raise AIServiceError("Gemini returned no text response")
        return text.strip()

    def chat(self, messages: Sequence[GeminiMessage], *, system_instruction: str | None = None) -> str:
        response = self.generate_content([message.as_payload() for message in messages], system_instruction=system_instruction)
        return self.extract_text(response)

    def generate_json(self, system_instruction: str, user_request: str) -> Mapping[str, Any]:
        """Generate a JSON object for planners without trusting unvalidated model text."""
        response = self.generate_content(
            [{"role": "user", "parts": [{"text": user_request}]}],
            system_instruction=system_instruction,
            generation_config={"responseMimeType": "application/json"},
        )
        try:
            value = json.loads(self.extract_text(response))
        except (ValueError, AIServiceError) as error:
            raise AIServiceError("Gemini returned invalid planner JSON") from error
        if not isinstance(value, Mapping):
            raise AIServiceError("Gemini planner response must be a JSON object")
        return value


_client: GeminiClient | None = None


def get_ai_client() -> GeminiClient:
    """Return the process-wide Gemini client."""
    global _client
    if _client is None:
        _client = GeminiClient()
    return _client


def get_ai_response(prompt: str, system_prompt: str | None = None) -> str:
    """Generate one Gemini response, preserving the legacy helper API."""
    try:
        return get_ai_client().chat([GeminiMessage("user", prompt)], system_instruction=system_prompt)
    except (AIConfigurationError, AIServiceError) as error:
        return f"AI unavailable: {error}"
