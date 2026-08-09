

from __future__ import annotations

import importlib
from typing import Any

from core.contracts import RiskLevel
from core.logging import logger
from core.tooling import ParameterSpec, ToolRegistry, ToolSpec


def _register(
    registry: ToolRegistry,
    module_name: str,
    function_name: str,
    description: str,
    parameters: tuple[ParameterSpec, ...] = (),
    *,
    risk: RiskLevel = RiskLevel.LOW,
    idempotent: bool = False,
    max_attempts: int = 1,
    tags: tuple[str, ...] = (),
) -> None:
    
    try:
        module = importlib.import_module(module_name)
        handler = getattr(module, function_name)
        registry.register(ToolSpec(function_name, description, handler, parameters, risk, idempotent, max_attempts, tags))
    except (ImportError, AttributeError, ValueError) as error:
        logger.warning("Capability unavailable (%s.%s): %s", module_name, function_name, error)


def build_default_registry() -> ToolRegistry:
    
    registry = ToolRegistry()
    text = lambda name, description, required=True: ParameterSpec(name, description, "string", required)
    integer = lambda name, description, required=True: ParameterSpec(name, description, "integer", required)

    _register(registry, "tools.system_tools", "open_application", "Open an installed Windows application by common name.", (text("app_name", "Application name, such as calculator or notepad"),), idempotent=True, max_attempts=2, tags=("desktop",))
    _register(registry, "tools.system_tools", "system_control", "Shut down, restart, lock, sleep, or hibernate Windows.", (text("action", "Requested power action"),), risk=RiskLevel.CRITICAL, tags=("desktop", "power"))
    _register(registry, "tools.system_tools", "control_brightness_volume", "Adjust display brightness or system volume.", (text("command", "Natural adjustment instruction"),), risk=RiskLevel.MEDIUM, tags=("desktop",))
    _register(registry, "tools.system_tools", "get_system_status", "Read CPU, memory, disk, battery, and uptime status.", risk=RiskLevel.LOW, idempotent=True, max_attempts=2, tags=("system",))
    _register(registry, "tools.system_tools", "send_notification", "Show a Windows notification.", (text("title", "Short notification title"), text("message", "Notification body")), risk=RiskLevel.MEDIUM, tags=("desktop",))
    _register(registry, "system.health_agent", "diagnose_system_health", "Analyze current resource pressure and likely performance causes.", risk=RiskLevel.LOW, idempotent=True, max_attempts=2, tags=("system", "health"))
    _register(registry, "system.health_agent", "list_running_processes", "List the most memory-intensive running processes.", risk=RiskLevel.LOW, idempotent=True, max_attempts=2, tags=("system", "processes"))
    _register(registry, "system.health_agent", "stop_process", "Stop a named running process or PID.", (text("name_or_pid", "Exact process name or numeric PID"),), risk=RiskLevel.HIGH, tags=("system", "processes"))

    _register(registry, "tools.web_tools", "web_search", "Search the web in the default browser.", (text("query", "Search query"),), idempotent=True, max_attempts=2, tags=("web",))
    _register(registry, "tools.web_tools", "open_website", "Open a website or well-known web application.", (text("name_or_url", "Website name or HTTPS URL"),), tags=("web",))
    _register(registry, "tools.web_tools", "play_youtube", "Open a YouTube search and start the requested media.", (text("song", "Song, artist, or video title"),), tags=("web", "media"))
    _register(registry, "tools.web_tools", "get_weather", "Look up current weather using the configured weather provider.", (text("city", "City to query", False),), risk=RiskLevel.LOW, idempotent=True, max_attempts=2, tags=("web",))
    _register(registry, "tools.web_tools", "get_news_headlines", "Retrieve configured news headlines by category.", (text("category", "News category", False),), risk=RiskLevel.LOW, idempotent=True, max_attempts=2, tags=("web",))

    _register(registry, "tools.file_tools", "file_search", "Find a file by name and open the first matching result.", (text("filename", "Name or partial filename"),), tags=("files",))
    _register(registry, "tools.file_tools", "take_screenshot", "Capture the current screen to a PNG file.", (text("filename", "Optional destination filename", False),), risk=RiskLevel.MEDIUM, tags=("vision",))
    _register(registry, "tools.file_tools", "read_file", "Read a UTF-8 text file.", (text("filepath", "Absolute or relative text-file path"),), risk=RiskLevel.LOW, idempotent=True, max_attempts=2, tags=("files",))
    _register(registry, "tools.file_tools", "write_file", "Write supplied content to a text file.", (text("filepath", "Exact destination path"), text("content", "Full file content")), risk=RiskLevel.MEDIUM, tags=("files",))
    _register(registry, "tools.file_tools", "copy_to_clipboard", "Copy text to the Windows clipboard.", (text("text", "Text to copy"),), risk=RiskLevel.MEDIUM, tags=("desktop",))
    _register(registry, "tools.file_tools", "paste_from_clipboard", "Read the current clipboard text.", risk=RiskLevel.LOW, idempotent=True, max_attempts=2, tags=("desktop",))

    _register(registry, "vision.service", "read_screen_text", "Capture the current screen and extract visible text.", risk=RiskLevel.MEDIUM, tags=("vision", "ocr"))
    _register(registry, "vision.service", "find_ui_element", "Dynamically find a labeled element on the current screen.", (text("query", "Visible UI label to locate"),), risk=RiskLevel.MEDIUM, tags=("vision", "desktop"))
    _register(registry, "vision.service", "analyze_image", "Analyze a supplied local image using the reasoning model.", (text("image_path", "Image path"), text("question", "Question about the image", False)), risk=RiskLevel.MEDIUM, tags=("vision",))
    _register(registry, "vision.service", "get_active_window", "Read the title of the active application window.", risk=RiskLevel.LOW, idempotent=True, max_attempts=2, tags=("vision", "desktop"))
    _register(registry, "communication.whatsapp", "send_whatsapp_message", "Send a WhatsApp message to a named contact from contact.md.", (text("recipient", "Contact name, for example sister or Mom"), text("message", "Exact message to send")), risk=RiskLevel.MEDIUM, tags=("communication", "whatsapp"))

    _register(registry, "tools.study_tools", "study_timer", "Start a focus timer for a study subject.", (integer("minutes", "Positive duration in minutes"), text("subject", "Study subject", False)), tags=("study",))
    _register(registry, "tools.study_tools", "log_study", "Persist completed study hours.", (ParameterSpec("hours", "Hours to record", "number"), text("subject", "Study subject", False)), tags=("study",))
    _register(registry, "tools.study_tools", "study_status", "Read today's study progress.", risk=RiskLevel.LOW, idempotent=True, max_attempts=2, tags=("study",))
    _register(registry, "tools.study_tools", "add_todo", "Add a task to IKONYA's todo list.", (text("task", "Task to create"), ParameterSpec("priority", "Task priority", "string", False, ("low", "medium", "high"))), tags=("study",))
    _register(registry, "tools.study_tools", "list_todos", "Read pending tasks.", risk=RiskLevel.LOW, idempotent=True, max_attempts=2, tags=("study",))
    _register(registry, "tools.study_tools", "set_reminder", "Set a local reminder for a future number of minutes.", (text("message", "Reminder message"), integer("minutes_from_now", "Minutes from now")), tags=("study",))
    return registry
