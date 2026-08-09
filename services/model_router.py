

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterator, Mapping, Sequence
from urllib.parse import quote

import requests

from config import Settings, get_settings
from core.contracts import utc_now
from core.logging import logger


class ModelRouterError(RuntimeError):
    pass
    


class TaskKind(str, Enum):
    

    CONVERSATION = "conversation"
    REASONING = "reasoning"
    ENGINEERING = "engineering"
    FAST = "fast"
    EMBEDDING = "embedding"


@dataclass(slots=True)
class KeyHealth:
    

    fingerprint: str
    key: str = field(repr=False)
    validated: bool = False
    disabled: bool = False
    available_models: set[str] = field(default_factory=set)
    requests: int = 0
    successes: int = 0
    failures: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    consecutive_failures: int = 0
    cooldown_until: float = 0.0
    last_error: str = ""

    def score(self, now: float) -> tuple[int, int, int, int]:
        
        cooling_down = int(self.cooldown_until > now)
        return (cooling_down, self.consecutive_failures, self.failures, self.requests)


class APIKeyManager:
    

    def __init__(self, api_keys: Sequence[str]) -> None:
        self._states = [
            KeyHealth(hashlib.sha256(key.encode("utf-8")).hexdigest()[:12], key)
            for key in dict.fromkeys(key.strip() for key in api_keys if key.strip())
        ]
        self._lock = threading.RLock()

    def all_states(self) -> tuple[KeyHealth, ...]:
        with self._lock:
            return tuple(self._states)

    def candidates(self, model: str) -> list[KeyHealth]:
        
        now = time.monotonic()
        with self._lock:
            eligible = [
                state
                for state in self._states
                if not state.disabled
                and state.cooldown_until <= now
                and (not state.available_models or model in state.available_models)
            ]
            return sorted(eligible, key=lambda state: state.score(now))

    def mark_validated(self, state: KeyHealth, models: set[str]) -> None:
        with self._lock:
            state.validated = True
            state.available_models = models
            state.consecutive_failures = 0
            state.cooldown_until = 0.0

    def record_success(self, state: KeyHealth, input_tokens: int = 0, output_tokens: int = 0) -> None:
        with self._lock:
            state.requests += 1
            state.successes += 1
            state.input_tokens += max(0, input_tokens)
            state.output_tokens += max(0, output_tokens)
            state.consecutive_failures = 0
            state.last_error = ""
            state.cooldown_until = 0.0

    def record_failure(self, state: KeyHealth, status_code: int, detail: str) -> None:
        
        lower_detail = detail.casefold()
        with self._lock:
            state.requests += 1
            state.failures += 1
            state.consecutive_failures += 1
            state.last_error = detail[:300]
            authentication_failure = status_code in {401, 403} or "api key not valid" in lower_detail
            if authentication_failure:
                state.disabled = True
                return
            retryable = status_code == 429 or status_code >= 500 or any(
                marker in lower_detail for marker in ("quota", "rate limit", "temporar", "unavailable", "timeout")
            )
            if retryable:
                state.cooldown_until = time.monotonic() + min(120.0, 2.0 ** min(state.consecutive_failures, 6))

    def mark_model_unavailable(self, state: KeyHealth, model: str) -> None:
        with self._lock:
            state.available_models.discard(model)

    def snapshot(self) -> list[dict[str, Any]]:
        
        with self._lock:
            return [
                {
                    "key": state.fingerprint,
                    "validated": state.validated,
                    "disabled": state.disabled,
                    "requests": state.requests,
                    "successes": state.successes,
                    "failures": state.failures,
                    "input_tokens": state.input_tokens,
                    "output_tokens": state.output_tokens,
                    "available": state.cooldown_until <= time.monotonic() and not state.disabled,
                    "last_error": state.last_error,
                }
                for state in self._states
            ]


class QuotaTracker:
    

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS model_key_usage (
                    key_fingerprint TEXT NOT NULL, model_name TEXT NOT NULL, requests INTEGER NOT NULL,
                    successes INTEGER NOT NULL, failures INTEGER NOT NULL, input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL, last_updated TEXT NOT NULL,
                    PRIMARY KEY(key_fingerprint, model_name)
                )"""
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

    def record_success(self, state: KeyHealth, model: str, input_tokens: int, output_tokens: int) -> None:
        self._record(state.fingerprint, model, success=True, input_tokens=input_tokens, output_tokens=output_tokens)

    def record_failure(self, state: KeyHealth, model: str) -> None:
        self._record(state.fingerprint, model, success=False, input_tokens=0, output_tokens=0)

    def _record(self, fingerprint: str, model: str, *, success: bool, input_tokens: int, output_tokens: int) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO model_key_usage(key_fingerprint, model_name, requests, successes, failures,
                   input_tokens, output_tokens, last_updated) VALUES (?, ?, 1, ?, ?, ?, ?, ?)
                   ON CONFLICT(key_fingerprint, model_name) DO UPDATE SET requests=requests+1,
                   successes=successes+excluded.successes, failures=failures+excluded.failures,
                   input_tokens=input_tokens+excluded.input_tokens, output_tokens=output_tokens+excluded.output_tokens,
                   last_updated=excluded.last_updated""",
                (fingerprint, model, int(success), int(not success), max(0, input_tokens), max(0, output_tokens), utc_now()),
            )

    def snapshot(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM model_key_usage ORDER BY last_updated DESC").fetchall()
        return [dict(row) for row in rows]


class ModelRouter:
    

    def __init__(self, settings: Settings | None = None, *, session: requests.Session | None = None) -> None:
        self._settings = settings or get_settings()
        self._session = session or requests.Session()
        self._keys = APIKeyManager(self._settings.gemini_api_keys)
        self._quota = QuotaTracker(self._settings)
        self._validated = False
        self._validation_lock = threading.Lock()

    @property
    def is_configured(self) -> bool:
        return bool(self._keys.all_states())

    def health_snapshot(self) -> list[dict[str, Any]]:
        return self._keys.snapshot()

    def usage_snapshot(self) -> list[dict[str, Any]]:
        
        return self._quota.snapshot()

    def validate_keys(self) -> list[dict[str, Any]]:
        
        with self._validation_lock:
            if self._validated:
                return self.health_snapshot()
            for state in self._keys.all_states():
                self._validate_key(state)
            self._validated = True
        return self.health_snapshot()

    def _validate_key(self, state: KeyHealth) -> None:
        models: set[str] = set()
        page_token: str | None = None
        while True:
            parameters: dict[str, Any] = {"pageSize": 1000}
            if page_token:
                parameters["pageToken"] = page_token
            try:
                response = self._session.get(
                    f"{self._settings.gemini_base_url.rstrip('/')}/models",
                    headers={"X-goog-api-key": state.key},
                    params=parameters,
                    timeout=(5, 20),
                )
            except requests.RequestException as error:
                self._keys.record_failure(state, 503, "Temporary model-list request failure")
                logger.warning("Gemini key %s could not be validated: %s", state.fingerprint, error)
                return
            body = self._response_body(response)
            if not 200 <= response.status_code < 300:
                detail = self._error_detail(body)
                self._keys.record_failure(state, response.status_code, detail)
                logger.warning("Gemini key %s validation failed (%s): %s", state.fingerprint, response.status_code, detail)
                return
            models.update(
                str(item.get("name", "")).removeprefix("models/")
                for item in body.get("models", [])
                if isinstance(item, Mapping) and item.get("name")
            )
            page_token = body.get("nextPageToken") if isinstance(body.get("nextPageToken"), str) else None
            if not page_token:
                self._keys.mark_validated(state, models)
                return

    def generate_content(
        self,
        contents: Sequence[Mapping[str, Any]],
        *,
        system_instruction: str | None = None,
        tools: Sequence[Mapping[str, Any]] = (),
        generation_config: Mapping[str, Any] | None = None,
        task_kind: TaskKind | None = None,
        model_override: str | None = None,
    ) -> dict[str, Any]:
        
        if not contents:
            raise ValueError("Gemini requires at least one content message")
        self._ensure_validated()
        task_kind = task_kind or self.classify_task(self._text_from_contents(contents))
        models = (model_override,) if model_override else self.model_chain(task_kind)
        errors: list[str] = []
        for model in models:
            if not model:
                continue
            for state in self._keys.candidates(model):
                payload: dict[str, Any] = {"contents": list(contents)}
                if system_instruction:
                    payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
                if tools:
                    payload["tools"] = list(tools)
                config = {"maxOutputTokens": self._settings.llm_max_tokens}
                if generation_config:
                    config.update(generation_config)
                if config:
                    payload["generationConfig"] = config
                response = self._post(model, state, payload, "generateContent")
                if response is None:
                    errors.append(f"{model} via {state.fingerprint} failed")
                    continue
                input_tokens, output_tokens = self._usage(response)
                self._keys.record_success(state, input_tokens, output_tokens)
                self._quota.record_success(state, model, input_tokens, output_tokens)
                return response
        raise ModelRouterError("No healthy Gemini model/key route is currently available. " + "; ".join(errors[-5:]))

    def generate_json(self, system_instruction: str, user_request: str) -> Mapping[str, Any]:
        
        response = self.generate_content(
            [{"role": "user", "parts": [{"text": user_request}]}],
            system_instruction=system_instruction,
            generation_config={"responseMimeType": "application/json"},
        )
        try:
            parts = response["candidates"][0]["content"]["parts"]
            text = "".join(str(part.get("text", "")) for part in parts if isinstance(part, Mapping))
            value = json.loads(text)
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise ModelRouterError("Gemini returned invalid structured planner output") from error
        if not isinstance(value, Mapping):
            raise ModelRouterError("Gemini planner output must be a JSON object")
        return value

    def embed(self, text: str) -> list[float]:
        
        if not text.strip():
            raise ValueError("Cannot embed empty text")
        self._ensure_validated()
        model = self._settings.gemini_embedding_model
        payload = {
            "model": f"models/{model}",
            "content": {"parts": [{"text": text}]},
            "outputDimensionality": self._settings.embedding_dimensions,
        }
        for state in self._keys.candidates(model):
            response = self._post(model, state, payload, "embedContent")
            if response is None:
                continue
            try:
                values = response["embedding"]["values"]
                vector = [float(value) for value in values]
            except (KeyError, TypeError, ValueError) as error:
                self._keys.record_failure(state, 502, "Embedding response missing values")
                self._quota.record_failure(state, model)
                continue
            self._keys.record_success(state)
            self._quota.record_success(state, model, 0, 0)
            return vector
        raise ModelRouterError("No healthy Gemini embedding route is currently available")

    def model_chain(self, task_kind: TaskKind) -> tuple[str, ...]:
        
        settings = self._settings
        base = {
            TaskKind.CONVERSATION: (
                settings.gemini_primary_model, settings.gemini_reasoning_model, "gemini-2.5-flash",
                settings.gemini_fast_model, settings.gemini_fast_fallback_model,
            ),
            TaskKind.REASONING: (
                settings.gemini_reasoning_model, settings.gemini_primary_model, settings.gemini_engineering_model,
                "gemini-2.5-flash", settings.gemini_fast_model,
            ),
            TaskKind.ENGINEERING: (
                settings.gemini_engineering_model, settings.gemini_reasoning_model, settings.gemini_primary_model,
                "gemini-2.5-flash", settings.gemini_fast_model,
            ),
            TaskKind.FAST: (
                settings.gemini_fast_model, settings.gemini_fast_fallback_model, "gemini-3.1-flash-lite",
                settings.gemini_primary_model,
            ),
            TaskKind.EMBEDDING: (settings.gemini_embedding_model,),
        }[task_kind]
        return tuple(dict.fromkeys(base))

    @staticmethod
    def classify_task(text: str) -> TaskKind:
        
        normalized = text.casefold()
        if any(term in normalized for term in ("architecture", "security review", "threat model", "large codebase", "system design")):
            return TaskKind.ENGINEERING
        if len(text) > 1_200 or any(term in normalized for term in ("debug", "investigate", "analyze", "reason", "research", "plan")):
            return TaskKind.REASONING
        if len(text) < 400 and any(term in normalized for term in ("classify", "extract", "summarize", "intent", "compress")):
            return TaskKind.FAST
        return TaskKind.CONVERSATION

    def _ensure_validated(self) -> None:
        if not self.is_configured:
            raise ModelRouterError("Gemini is not configured. Set GEMINI_API_KEYS or GEMINI_API_KEY in .env.")
        self.validate_keys()

    def _post(self, model: str, state: KeyHealth, payload: Mapping[str, Any], operation: str) -> dict[str, Any] | None:
        url = f"{self._settings.gemini_base_url.rstrip('/')}/models/{quote(model, safe='-_.')}:{operation}"
        try:
            response = self._session.post(
                url,
                headers={"Content-Type": "application/json", "X-goog-api-key": state.key},
                json=dict(payload),
                timeout=(10, 90),
            )
        except requests.RequestException:
            self._keys.record_failure(state, 503, "Temporary Gemini network failure")
            self._quota.record_failure(state, model)
            return None
        body = self._response_body(response)
        if 200 <= response.status_code < 300:
            return body
        detail = self._error_detail(body)
        self._keys.record_failure(state, response.status_code, detail)
        self._quota.record_failure(state, model)
        if response.status_code == 404 or "not found" in detail.casefold() or "unexpected model name" in detail.casefold():
            self._keys.mark_model_unavailable(state, model)
        return None

    @staticmethod
    def _response_body(response: requests.Response) -> dict[str, Any]:
        try:
            body = response.json()
            return body if isinstance(body, dict) else {}
        except ValueError:
            return {}

    @staticmethod
    def _error_detail(body: Mapping[str, Any]) -> str:
        error = body.get("error", {})
        return str(error.get("message", "Unknown Gemini error")) if isinstance(error, Mapping) else "Unknown Gemini error"

    @staticmethod
    def _usage(response: Mapping[str, Any]) -> tuple[int, int]:
        metadata = response.get("usageMetadata", {})
        if not isinstance(metadata, Mapping):
            return 0, 0
        return int(metadata.get("promptTokenCount", 0) or 0), int(metadata.get("candidatesTokenCount", 0) or 0)

    @staticmethod
    def _text_from_contents(contents: Sequence[Mapping[str, Any]]) -> str:
        return " ".join(
            str(part.get("text", ""))
            for content in contents
            for part in content.get("parts", [])
            if isinstance(part, Mapping)
        )


_router: ModelRouter | None = None
_router_lock = threading.Lock()


def get_model_router() -> ModelRouter:
    
    global _router
    if _router is None:
        with _router_lock:
            if _router is None:
                _router = ModelRouter()
    return _router
