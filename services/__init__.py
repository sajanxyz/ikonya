"""Service package.

Services intentionally are not imported here: speech, automation, and desktop
drivers have optional native dependencies and must not block the AI runtime.
Import the required submodule explicitly (for example,
``from services.ai_client import GeminiClient``).
"""
