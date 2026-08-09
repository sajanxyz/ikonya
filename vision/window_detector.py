

from __future__ import annotations

import ctypes
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class WindowInfo:
    

    handle: int
    title: str


class WindowDetector:
    

    def active_window(self) -> WindowInfo | None:
        
        try:
            user32 = ctypes.windll.user32
            handle = int(user32.GetForegroundWindow())
            if not handle:
                return None
            length = int(user32.GetWindowTextLengthW(handle))
            buffer = ctypes.create_unicode_buffer(max(1, length + 1))
            user32.GetWindowTextW(handle, buffer, len(buffer))
            return WindowInfo(handle, buffer.value.strip())
        except (AttributeError, OSError):
            return None
