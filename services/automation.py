"""Scheduled tasks: morning routine, study reminders, system health checks."""

import time
import threading
import schedule
from services.speech import speak
from services.monitor import get_monitor
from core.mood import get_mood_analyzer
from config import USER_PROFILE

class AutomationEngine:
    def __init__(self):
        self.running = True
        self.thread = None
    
    def start(self):
        schedule.every().day.at(USER_PROFILE["schedule"]["wake_up"]).do(self.morning_routine)
        schedule.every().day.at("17:00").do(self.study_reminder)
        schedule.every().day.at("21:00").do(self.evening_check)
        schedule.every(2).hours.do(self.system_health_check)
        
        def _run():
            while self.running:
                schedule.run_pending()
                time.sleep(60)
        self.thread = threading.Thread(target=_run, daemon=True)
        self.thread.start()
    
    def morning_routine(self):
        speak(f"Good morning {USER_PROFILE['nickname']}! Starting your day.")
        # Gradually increase brightness
        try:
            import screen_brightness_control as sbc
            for i in range(0, 101, 20):
                sbc.set_brightness(i)
                time.sleep(1)
        except:
            pass
        status = get_monitor().get_formatted_status()
        speak(f"System status: {status}")
        # Ask for mood
        speak("How are you feeling this morning?")
    
    def study_reminder(self):
        speak(f"It's study time, {USER_PROFILE['nickname']}! Would you like to start a focus session?")
    
    def evening_check(self):
        mood = get_mood_analyzer().get_current_mood()
        speak(f"Good evening. How was your day? I noticed you've been feeling {mood} lately. Remember to take breaks.")
    
    def system_health_check(self):
        status = get_monitor().get_status()
        if status['cpu_usage'] > 90:
            speak("Warning: CPU usage is very high. Consider closing some applications.")
        if status['memory_usage'] > 85:
            speak("Memory usage is high. You might want to free up some RAM.")
    
    def stop(self):
        self.running = False

_automation = None
def get_automation():
    global _automation
    if _automation is None:
        _automation = AutomationEngine()
        _automation.start()
    return _automation