"""Configuration and constants for IKONYA Assistant."""

import os
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

MEMORY_FILE = DATA_DIR / "memory.json"
STUDY_LOG_FILE = DATA_DIR / "study_log.json"
MOOD_FILE = DATA_DIR / "mood.json"
TODOS_FILE = DATA_DIR / "todos.json"
REMINDERS_FILE = DATA_DIR / "reminders.json"
VECTOR_DB_DIR = DATA_DIR / "vector_db"
VECTOR_DB_DIR.mkdir(exist_ok=True)

# NVIDIA API (OpenAI-compatible)
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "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")
LLM_MODEL = "deepseek-ai/deepseek-v3.1"
LLM_TEMPERATURE = 0.7
LLM_MAX_TOKENS = 2000

# Embedding model (local or API)
# For local: pip install sentence-transformers, then use HuggingFaceEmbedding
USE_LOCAL_EMBEDDINGS = True
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

# TTS settings
TTS_VOICE = "hi-IN-SwaraNeural"
TTS_RATE = "+20%"
TTS_PITCH = "+8Hz"

# User profile
USER_PROFILE = {
    "name": "Sajan Rai",
    "nickname": "Boss",
    "age": 15,
    "location": "Ilam, Nepal",
    "occupation": "Student / Aspiring Founder",
    "interests": ["coding", "AI", "astronomy", "guitar", "gaming"],
    "schedule": {"wake_up": "5:00 AM", "study_time": "5 PM - 8 PM", "sleep": "9:30 PM"}
}

# Optional API keys (set env vars)
WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "")
NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")
EMAIL_ADDRESS = os.getenv("IKONYA_EMAIL", "")
EMAIL_PASSWORD = os.getenv("IKONYA_EMAIL_PASSWORD", "")

# Daily study goal (hours)
DAILY_STUDY_GOAL_HOURS = 4.0