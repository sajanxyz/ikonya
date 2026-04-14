"""OpenAI-compatible client for NVIDIA API."""

from openai import OpenAI
from config import NVIDIA_BASE_URL, NVIDIA_API_KEY, LLM_MODEL, LLM_TEMPERATURE, LLM_MAX_TOKENS

_client = None

def get_ai_client():
    global _client
    if _client is None:
        _client = OpenAI(base_url=NVIDIA_BASE_URL, api_key=NVIDIA_API_KEY)
    return _client

def get_ai_response(prompt: str, system_prompt: str = None) -> str:
    """Direct call to LLM without tools."""
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    try:
        resp = get_ai_client().chat.completions.create(
            model=LLM_MODEL,
            messages=messages,
            temperature=LLM_TEMPERATURE,
            max_tokens=LLM_MAX_TOKENS
        )
        return resp.choices[0].message.content
    except Exception as e:
        return f"AI error: {str(e)}"