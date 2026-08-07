"""System control tools: apps, brightness, volume, shutdown, notifications."""

import os
import time
import subprocess
import platform
from datetime import datetime

def open_application(app_name: str) -> str:
    """Opens a Windows application. Supports: chrome, notepad, calculator, explorer, cmd, vs code, spotify, settings, taskmgr."""
    app_map = {
        "chrome": "chrome.exe", "browser": "chrome.exe",
        "notepad": "notepad.exe", "calculator": "calc.exe",
        "file explorer": "explorer.exe", "cmd": "cmd.exe",
        "vs code": "code", "visual studio code": "code",
        "spotify": "spotify.exe",
        "settings": "ms-settings:",
        "task manager": "taskmgr.exe", "taskmgr": "taskmgr.exe",
        "paint": "mspaint.exe", "word": "winword.exe", "excel": "excel.exe"
    }
    key = app_name.lower().strip()
    for alias, path in app_map.items():
        if alias in key:
            try:
                if path.startswith("ms-"):
                    os.system(f"start {path}")
                else:
                    os.startfile(path)
                return f"Opened {alias}"
            except Exception as e:
                return f"Failed to open {alias}: {e}"
    return f"Unknown app: {app_name}"

def system_control(action: str) -> str:
    """Shutdown, restart, lock, sleep, or hibernate the computer."""
    a = action.lower()
    if "shutdown" in a:
        os.system("shutdown /s /t 10")
        return "Shutting down in 10 seconds."
    elif "restart" in a:
        os.system("shutdown /r /t 10")
        return "Restarting in 10 seconds."
    elif "lock" in a:
        os.system("rundll32.exe user32.dll,LockWorkStation")
        return "System locked."
    elif "sleep" in a:
        os.system("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")
        return "Going to sleep."
    elif "hibernate" in a:
        os.system("shutdown /h")
        return "Hibernating."
    return "Unknown system command."

def control_brightness_volume(command: str) -> str:
    """Adjust brightness (up/down/50) or volume (up/down/mute/unmute)."""
    cmd = command.lower()
    if "brightness" in cmd:
        try:
            import screen_brightness_control as sbc
            cur = sbc.get_brightness()[0]
            if "up" in cmd or "increase" in cmd:
                new = min(100, cur + 20)
            elif "down" in cmd or "decrease" in cmd:
                new = max(0, cur - 20)
            else:
                import re
                nums = re.findall(r'\d+', cmd)
                new = max(0, min(100, int(nums[0]))) if nums else cur
            sbc.set_brightness(new)
            return f"Brightness set to {new}%"
        except Exception as e:
            return f"Brightness error: {e}"
    elif "volume" in cmd:
        import pyautogui
        if "up" in cmd or "increase" in cmd:
            pyautogui.press('volumeup', presses=5, interval=0.05)
            return "Volume increased"
        elif "down" in cmd or "decrease" in cmd:
            pyautogui.press('volumedown', presses=5, interval=0.05)
            return "Volume decreased"
        elif "mute" in cmd:
            pyautogui.press('volumemute')
            return "Volume muted"
        elif "unmute" in cmd:
            # Toggle mute twice to ensure unmute
            pyautogui.press('volumemute')
            time.sleep(0.1)
            pyautogui.press('volumemute')
            return "Volume unmuted"
    return "Could not adjust. Use: brightness up/down/50 or volume up/down/mute."

def get_system_status() -> str:
    """Return current system stats: CPU, RAM, disk, battery, uptime."""
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=0.5)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        battery = psutil.sensors_battery()
        boot_time = datetime.fromtimestamp(psutil.boot_time())
        uptime = datetime.now() - boot_time
        status = f"CPU: {cpu}%, RAM: {mem.percent}% ({mem.used//(1024**3)}/{mem.total//(1024**3)} GB), Disk: {disk.percent}%"
        if battery:
            status += f", Battery: {battery.percent}% {'Plugged' if battery.power_plugged else 'Unplugged'}"
        status += f", Uptime: {uptime.days}d {uptime.seconds//3600}h"
        return status
    except Exception as e:
        return f"System status unavailable: {e}"

def send_notification(title: str, message: str) -> str:
    """Send a Windows toast notification."""
    try:
        from plyer import notification
        notification.notify(title=title, message=message, timeout=5)
        return f"Notification sent: {title}"
    except ImportError:
        # Fallback: use PowerShell
        ps_cmd = f'powershell -Command "& {{[System.Reflection.Assembly]::LoadWithPartialName(\'System.Windows.Forms\'); [System.Windows.Forms.MessageBox]::Show(\'{message}\', \'{title}\')}}"'
        subprocess.run(ps_cmd, shell=True)
        return f"Notification shown: {title}"
    except Exception as e:
        return f"Failed to send notification: {e}"
