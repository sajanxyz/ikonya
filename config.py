

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final


BASE_DIR: Final[Path] = Path(__file__).resolve().parent


def _load_dotenv(path: Path) -> None:
    
    if not path.is_file():
        return
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            key, separator, value = line.partition("=")
            key = key.strip()
            if not separator or not key or key in os.environ:
                continue
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
                value = value[1:-1]
            os.environ[key] = value
    except OSError as error:
        raise RuntimeError(f"Unable to read IKONYA .env configuration: {error}") from error


_load_dotenv(BASE_DIR / ".env")


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _gemini_model_from_env() -> str:
    
    value = os.getenv("IKONYA_GEMINI_MODEL", "gemini-flash-latest").strip()
    if value.startswith("models/"):
        value = value.removeprefix("models/")
    return value if value.startswith("gemini-") else "gemini-flash-latest"


def _gemini_api_keys_from_env() -> tuple[str, ...]:
    
    pooled = os.getenv("GEMINI_API_KEYS", "")
    legacy = os.getenv(
        "GEMINI_API_KEY",
        os.getenv("IKONYA_GEMINI_API_KEY", os.getenv("GEMINI_FLASH_LATEST_API_KEY", os.getenv("gemini-flash-latest", ""))),
    )
    values = [item.strip() for item in pooled.split(",") if item.strip()]
    if not values and legacy.strip():
        values = [legacy.strip()]
    return tuple(dict.fromkeys(values))


@dataclass(frozen=True, slots=True)
class Settings:
    

    data_dir: Path = field(default_factory=lambda: BASE_DIR / "data")
    log_dir: Path = field(default_factory=lambda: BASE_DIR / "data" / "logs")
    gemini_base_url: str = field(
        default_factory=lambda: os.getenv("IKONYA_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta")
    )
    gemini_api_key: str = ""  
    gemini_api_keys: tuple[str, ...] = field(default_factory=_gemini_api_keys_from_env)
    gemini_model: str = field(default_factory=_gemini_model_from_env)  
    gemini_primary_model: str = field(default_factory=lambda: os.getenv("IKONYA_MODEL_PRIMARY", "gemini-3.6-flash"))
    gemini_reasoning_model: str = field(default_factory=lambda: os.getenv("IKONYA_MODEL_REASONING", "gemini-3.5-flash"))
    gemini_engineering_model: str = field(default_factory=lambda: os.getenv("IKONYA_MODEL_ENGINEERING", "gemini-2.5-pro"))
    gemini_fast_model: str = field(default_factory=lambda: os.getenv("IKONYA_MODEL_FAST", "gemini-3.5-flash-lite"))
    gemini_fast_fallback_model: str = field(default_factory=lambda: os.getenv("IKONYA_MODEL_FAST_FALLBACK", "gemini-2.5-flash-lite"))
    gemini_embedding_model: str = field(default_factory=lambda: os.getenv("IKONYA_MODEL_EMBEDDING", "gemini-embedding-2"))
    llm_temperature: float = field(default_factory=lambda: float(os.getenv("IKONYA_LLM_TEMPERATURE", "0.2")))
    llm_max_tokens: int = field(default_factory=lambda: int(os.getenv("IKONYA_LLM_MAX_TOKENS", "1600")))
    embedding_dimensions: int = field(default_factory=lambda: int(os.getenv("IKONYA_EMBEDDING_DIMENSIONS", "384")))
    recent_turn_limit: int = field(default_factory=lambda: int(os.getenv("IKONYA_RECENT_TURN_LIMIT", "12")))
    summary_turn_threshold: int = field(default_factory=lambda: int(os.getenv("IKONYA_SUMMARY_TURN_THRESHOLD", "8")))
    allow_desktop_control: bool = field(default_factory=lambda: _env_bool("IKONYA_ALLOW_DESKTOP_CONTROL", True))
    autonomous_execution: bool = field(default_factory=lambda: _env_bool("IKONYA_AUTONOMOUS_MODE", True))
    tts_voice: str = field(default_factory=lambda: os.getenv("IKONYA_TTS_VOICE", "hi-IN-SwaraNeural"))
    tts_rate: str = field(default_factory=lambda: os.getenv("IKONYA_TTS_RATE", "+20%"))
    tts_pitch: str = field(default_factory=lambda: os.getenv("IKONYA_TTS_PITCH", "+8Hz"))

    def __post_init__(self) -> None:
        pooled_keys = tuple(dict.fromkeys((self.gemini_api_key.strip(), *self.gemini_api_keys))) if self.gemini_api_key else self.gemini_api_keys
        object.__setattr__(self, "gemini_api_keys", tuple(key for key in pooled_keys if key))
        object.__setattr__(self, "gemini_api_key", self.gemini_api_keys[0] if self.gemini_api_keys else "")
        if not self.gemini_base_url.startswith("https://generativelanguage.googleapis.com/"):
            raise ValueError("IKONYA_GEMINI_BASE_URL must use the Google Generative Language API HTTPS endpoint")
        for model in (
            self.gemini_model,
            self.gemini_primary_model,
            self.gemini_reasoning_model,
            self.gemini_engineering_model,
            self.gemini_fast_model,
            self.gemini_fast_fallback_model,
            self.gemini_embedding_model,
        ):
            if not model.replace("-", "").replace("_", "").replace(".", "").isalnum():
                raise ValueError(f"Invalid Gemini model identifier: {model!r}")
        if not 0 <= self.llm_temperature <= 2:
            raise ValueError("IKONYA_LLM_TEMPERATURE must be between 0 and 2")
        if self.llm_max_tokens < 64:
            raise ValueError("IKONYA_LLM_MAX_TOKENS must be at least 64")
        if self.embedding_dimensions < 64:
            raise ValueError("IKONYA_EMBEDDING_DIMENSIONS must be at least 64")

    @property
    def database_path(self) -> Path:
        return self.data_dir / "ikonya.db"



_settings: Settings | None = None


def get_settings() -> Settings:
    
    global _settings
    if _settings is None:
        _settings = Settings()
        _settings.data_dir.mkdir(parents=True, exist_ok=True)
        _settings.log_dir.mkdir(parents=True, exist_ok=True)
    return _settings


def reset_settings_for_tests(settings: Settings | None = None) -> None:
    
    global _settings
    _settings = settings



_legacy = get_settings()
DATA_DIR = _legacy.data_dir
MEMORY_FILE = DATA_DIR / "memory.json"
STUDY_LOG_FILE = DATA_DIR / "study_log.json"
MOOD_FILE = DATA_DIR / "mood.json"
TODOS_FILE = DATA_DIR / "todos.json"
REMINDERS_FILE = DATA_DIR / "reminders.json"
VECTOR_DB_DIR = DATA_DIR / "vector_db"
GEMINI_BASE_URL = _legacy.gemini_base_url
GEMINI_API_KEY = _legacy.gemini_api_key
GEMINI_MODEL = _legacy.gemini_model
LLM_TEMPERATURE = _legacy.llm_temperature
LLM_MAX_TOKENS = _legacy.llm_max_tokens
TTS_VOICE = _legacy.tts_voice
TTS_RATE = _legacy.tts_rate
TTS_PITCH = _legacy.tts_pitch
WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "")
NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")
EMAIL_ADDRESS = os.getenv("IKONYA_EMAIL", "")
EMAIL_PASSWORD = os.getenv("IKONYA_EMAIL_PASSWORD", "")

USER_PROFILE = {
    "name": os.getenv("IKONYA_USER_NAME", "Sajan Rai"),
    "nickname": os.getenv("IKONYA_USER_NICKNAME", "Boss"),
    "location": os.getenv("IKONYA_USER_LOCATION", "Ilam, Nepal"),
    "occupation": os.getenv("IKONYA_USER_OCCUPATION", "Student / Aspiring Founder"),
    "interests": ["coding", "AI", "astronomy", "guitar", "gaming"],
    "schedule": {"wake_up": "05:00", "study_time": "17:00 - 20:00", "sleep": "21:30"},
}
DAILY_STUDY_GOAL_HOURS = float(os.getenv("IKONYA_DAILY_STUDY_GOAL_HOURS", "4"))
