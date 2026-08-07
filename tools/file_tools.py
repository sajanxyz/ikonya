"""File operations: search, read/write, screenshots, clipboard."""

import os
import time
from pathlib import Path
from datetime import datetime

def file_search(filename: str) -> str:
    """Search for a file in user's home directory and open first match."""
    search_path = os.path.expanduser('~')
    results = []
    try:
        for root, dirs, files in os.walk(search_path):
            # Skip system and hidden folders
            if any(x in root for x in ['AppData', 'Windows', 'System32', '.git', '__pycache__']):
                continue
            for f in files:
                if filename.lower() in f.lower():
                    full = os.path.join(root, f)
                    results.append(full)
                    if len(results) >= 5:
                        break
            if len(results) >= 5:
                break
    except Exception as e:
        return f"Search error: {e}"
    
    if results:
        try:
            os.startfile(results[0])
            return f"Found {len(results)} file(s). Opened: {os.path.basename(results[0])}"
        except:
            return f"Found {len(results)} file(s). First: {results[0]}"
    return f"No file found: {filename}"

def take_screenshot(filename: str = None) -> str:
    """Take a screenshot and save to current directory."""
    try:
        import pyautogui
        name = filename if filename else f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        pyautogui.screenshot().save(name)
        return f"Screenshot saved as {name}"
    except ImportError:
        return "Screenshot capability requires pyautogui. Install the desktop dependencies and retry."

def read_file(filepath: str) -> str:
    """Read content of a text file."""
    try:
        path = Path(filepath)
        if not path.exists():
            return f"File not found: {filepath}"
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
        # Truncate if too long
        if len(content) > 2000:
            content = content[:2000] + "\n... (truncated)"
        return content
    except Exception as e:
        return f"Error reading file: {e}"

def write_file(filepath: str, content: str) -> str:
    """Write content to a text file."""
    try:
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        return f"Successfully wrote to {filepath}"
    except Exception as e:
        return f"Error writing file: {e}"

def copy_to_clipboard(text: str) -> str:
    """Copy text to clipboard."""
    try:
        import pyperclip
        pyperclip.copy(text)
        return f"Copied to clipboard: {text[:100]}..."
    except Exception as e:
        return f"Copy error: {e}"

def paste_from_clipboard() -> str:
    """Get current clipboard content."""
    try:
        import pyperclip
        text = pyperclip.paste()
        if not text:
            return "Clipboard is empty."
        return text[:500]
    except Exception as e:
        return f"Paste error: {e}"
