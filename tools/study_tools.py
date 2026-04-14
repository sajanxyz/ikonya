"""Study tools: timer, logging, todos, reminders."""

import time
import threading
import json
from datetime import datetime, timedelta
from pathlib import Path
from config import STUDY_LOG_FILE, TODOS_FILE, REMINDERS_FILE, DAILY_STUDY_GOAL_HOURS
from services.speech import speak

def _load_json(filepath, default=None):
    if default is None:
        default = {}
    try:
        if filepath.exists():
            with open(filepath, 'r') as f:
                return json.load(f)
    except:
        pass
    return default

def _save_json(filepath, data):
    with open(filepath, 'w') as f:
        json.dump(data, f, indent=2)

def study_timer(minutes: int, subject: str = "General") -> str:
    """Start a focus timer; after minutes, log study time and notify."""
    def timer():
        speak(f"Starting {minutes}-minute session for {subject}. Stay focused!")
        time.sleep(minutes * 60)
        hours = minutes / 60.0
        log_study_time(hours, subject)
        speak(f"Session complete! Logged {hours} hours for {subject}. Great work!")
    threading.Thread(target=timer, daemon=True).start()
    return f"Timer started: {minutes} minutes for {subject}."

def log_study_time(hours: float, subject: str = "General"):
    """Internal function to log study hours."""
    today = datetime.now().date().isoformat()
    log = _load_json(STUDY_LOG_FILE, {})
    if today not in log:
        log[today] = {"total": 0.0, "subjects": {}, "sessions": []}
    log[today]["total"] += hours
    log[today]["subjects"][subject] = log[today]["subjects"].get(subject, 0) + hours
    log[today]["sessions"].append({
        "subject": subject,
        "hours": hours,
        "timestamp": datetime.now().isoformat()
    })
    _save_json(STUDY_LOG_FILE, log)

def log_study(hours: float, subject: str = "General") -> str:
    """Log study hours for a subject (user-facing tool)."""
    log_study_time(hours, subject)
    stats = study_status()
    return f"Logged {hours} hours for {subject}. {stats}"

def study_status() -> str:
    """Get today's study summary and progress toward daily goal."""
    today = datetime.now().date().isoformat()
    log = _load_json(STUDY_LOG_FILE, {})
    stats = log.get(today, {"total": 0.0, "subjects": {}})
    total = stats["total"]
    if total == 0:
        return "No study time logged today."
    progress = (total / DAILY_STUDY_GOAL_HOURS) * 100
    subs = ", ".join([f"{s}: {h:.1f}h" for s, h in stats["subjects"].items()])
    return f"Today: {total:.2f}/{DAILY_STUDY_GOAL_HOURS} hours ({progress:.0f}%). Subjects: {subs}."

def add_todo(task: str, priority: str = "medium") -> str:
    """Add a task to todo list with priority (high/medium/low)."""
    todos = _load_json(TODOS_FILE, {"tasks": []})
    todos["tasks"].append({
        "task": task,
        "priority": priority,
        "completed": False,
        "created": datetime.now().isoformat()
    })
    _save_json(TODOS_FILE, todos)
    return f"Added todo: {task} (priority {priority})"

def list_todos() -> str:
    """List all incomplete todos."""
    todos = _load_json(TODOS_FILE, {"tasks": []})
    incomplete = [t for t in todos["tasks"] if not t.get("completed", False)]
    if not incomplete:
        return "No pending tasks. Great job!"
    result = "Your todos:\n"
    for i, t in enumerate(incomplete, 1):
        result += f"{i}. [{t['priority'].upper()}] {t['task']}\n"
    return result.strip()

def set_reminder(message: str, minutes_from_now: int) -> str:
    """Set a reminder for minutes from now."""
    remind_time = datetime.now() + timedelta(minutes=minutes_from_now)
    reminders = _load_json(REMINDERS_FILE, {"reminders": []})
    reminders["reminders"].append({
        "message": message,
        "time": remind_time.isoformat(),
        "created": datetime.now().isoformat()
    })
    _save_json(REMINDERS_FILE, reminders)
    
    # Schedule the reminder (simple background thread)
    def remind():
        time.sleep(minutes_from_now * 60)
        speak(f"Reminder: {message}")
    threading.Thread(target=remind, daemon=True).start()
    return f"Reminder set for {minutes_from_now} minutes: {message}"