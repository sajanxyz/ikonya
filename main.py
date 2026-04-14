#!/usr/bin/env python3
"""IKONYA AI Assistant - Entry point with voice loop."""

import sys
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from services.speech import get_audio, speak, listen
from services.automation import get_automation
from core.mood import get_mood_analyzer
from core.memory import add_to_conversation_memory
from agent import run_agent

def main():
    print("IKONYA Assistant starting (LlamaIndex advanced agent)...")
    speak("IKONYA activated. How can I help you, Boss?")
    
    # Start background automation
    get_automation()
    mood = get_mood_analyzer()
    
    while True:
        try:
            user_input = listen(timeout=5, phrase_limit=10)
            if not user_input:
                continue
            print(f"You: {user_input}")
            
            # Update mood based on input
            mood.analyze(user_input)
            
            # Stop ongoing speech
            get_audio().stop()
            
            # Process via agent
            response = run_agent(user_input)
            print(f"IKONYA: {response}")
            speak(response)
            
            # Save to long-term memory (JSON + vector)
            add_to_conversation_memory(user_input, response)
            
        except KeyboardInterrupt:
            speak("Shutting down. Goodbye, Boss!")
            break
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(1)

if __name__ == "__main__":
    main()