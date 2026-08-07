#!/usr/bin/env python3
"""IKONYA entry point with a dependable text smoke-test mode and voice loop."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent import run_agent
from core.logging import logger
from core.mood import get_mood_analyzer


def process_turn(user_input: str) -> str:
    """Process, remember, and return one completed user interaction."""
    mood = get_mood_analyzer()
    mood.analyze(user_input)
    return run_agent(user_input)


def _run_voice_loop() -> None:
    """Run voice IO only after optional audio and scheduling dependencies load."""
    try:
        from services.automation import get_automation
        from services.speech import get_audio, listen, speak
    except ModuleNotFoundError as error:
        raise RuntimeError(
            "Voice mode needs the optional runtime packages. Run `pip install -r requirements.txt`, "
            "or use `python main.py --text \"hello\"` to verify Gemini."
        ) from error

    print("IKONYA starting in voice mode (Gemini backend)...")
    speak("IKONYA activated. How can I help you, Boss?")
    get_automation()
    while True:
        try:
            user_input = listen(timeout=5, phrase_limit=10)
            if not user_input:
                continue
            print(f"You: {user_input}")
            get_audio().stop()
            response = process_turn(user_input)
            print(f"IKONYA: {response}")
            speak(response)
        except KeyboardInterrupt:
            speak("Shutting down. Goodbye, Boss!")
            return
        except Exception:
            logger.exception("Voice loop turn failed")
            time.sleep(1)


def main() -> int:
    parser = argparse.ArgumentParser(description="IKONYA AI operating-system assistant")
    parser.add_argument("--text", help="Process one text turn without audio dependencies")
    args = parser.parse_args()
    if args.text:
        print(process_turn(args.text))
        return 0
    try:
        _run_voice_loop()
    except RuntimeError as error:
        print(f"IKONYA could not start: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
