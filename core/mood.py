"""Mood analysis with trend tracking."""

import json
from datetime import datetime, date
from pathlib import Path
from typing import Dict, List, Optional

from config import MOOD_FILE

class MoodAnalyzer:
    def __init__(self):
        self.data = self._load()
        self.current_mood = self.data.get("current", "neutral")
    
    def _load(self) -> dict:
        default = {"history": [], "current": "neutral", "daily_summary": {}}
        if not MOOD_FILE.exists():
            return default
        try:
            with open(MOOD_FILE, "r", encoding="utf-8") as file:
                data = json.load(file)
            if not isinstance(data, dict):
                return default
            data.setdefault("history", [])
            data.setdefault("current", "neutral")
            data.setdefault("daily_summary", {})
            if not isinstance(data["history"], list):
                data["history"] = []
            if not isinstance(data["daily_summary"], dict):
                data["daily_summary"] = {}
            return data
        except (OSError, ValueError, TypeError):
            return default
    
    def _save(self):
        with open(MOOD_FILE, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
    
    def analyze(self, text: str) -> str:
        tl = text.lower()
        if any(w in tl for w in ["great","awesome","happy","excited","love"]):
            mood = "happy"
        elif any(w in tl for w in ["tired","exhausted","sleepy","thak","fatigue"]):
            mood = "tired"
        elif any(w in tl for w in ["stress","pressure","overwhelmed","anxious","worry"]):
            mood = "stressed"
        elif any(w in tl for w in ["focus","study","work","code","productive"]):
            mood = "focused"
        elif any(w in tl for w in ["sad","depressed","unhappy","down"]):
            mood = "sad"
        else:
            mood = "neutral"
        
        self.current_mood = mood
        self.data["history"].append({
            "mood": mood,
            "trigger": text[:100],
            "timestamp": datetime.now().isoformat()
        })
        if len(self.data["history"]) > 200:
            self.data["history"] = self.data["history"][-200:]
        self.data["current"] = mood
        
        # Update daily summary
        today = date.today().isoformat()
        if today not in self.data["daily_summary"]:
            self.data["daily_summary"][today] = []
        self.data["daily_summary"][today].append(mood)
        self._save()
        return mood
    
    def get_current_mood(self) -> str:
        return self.current_mood
    
    def get_mood_trend(self, days: int = 7) -> Dict:
        """Return mood frequency over last N days."""
        from collections import Counter
        moods = []
        cutoff = datetime.now().timestamp() - days * 86400
        for entry in self.data["history"]:
            try:
                ts = datetime.fromisoformat(entry["timestamp"]).timestamp()
                if ts >= cutoff:
                    moods.append(entry["mood"])
            except (KeyError, TypeError, ValueError):
                continue
        if not moods:
            return {}
        counter = Counter(moods)
        return dict(counter)
    
    def get_daily_mood_summary(self) -> str:
        today = date.today().isoformat()
        moods = self.data["daily_summary"].get(today, [])
        if not moods:
            return "No mood data today."
        most_common = max(set(moods), key=moods.count)
        return f"Today's dominant mood: {most_common}. Recorded {len(moods)} mood shifts."

# Singleton
_mood_analyzer = None
def get_mood_analyzer():
    global _mood_analyzer
    if _mood_analyzer is None:
        _mood_analyzer = MoodAnalyzer()
    return _mood_analyzer
