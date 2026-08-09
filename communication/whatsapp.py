

from __future__ import annotations

from time import sleep
from typing import Callable

from communication.contacts import ContactDirectory


class CommunicationAgent:
    

    def __init__(
        self,
        directory: ContactDirectory | None = None,
        sender: Callable[..., None] | None = None,
        submitter: Callable[[], None] | None = None,
    ) -> None:
        self._directory = directory or ContactDirectory()
        self._sender = sender
        self._submitter = submitter

    def send_whatsapp_message(self, recipient: str, message: str) -> str:
        
        if not message.strip():
            raise ValueError("A WhatsApp message cannot be empty.")
        contact = self._directory.resolve(recipient)
        sender = self._sender
        if sender is None:
            try:
                import pywhatkit

                sender = pywhatkit.sendwhatmsg_instantly
            except ImportError as error:
                raise RuntimeError("WhatsApp messaging requires pywhatkit. Run pip install -r requirements.txt.") from error
        sender(contact.phone, message.strip(), wait_time=15, tab_close=False)
        sleep(1)
        submitter = self._submitter
        if submitter is None:
            submitter = self._submit_message
        submitter()
        return f"WhatsApp message sent to {contact.name}."

    @staticmethod
    def _submit_message() -> None:
        try:
            import pyautogui
        except ImportError as error:
            raise RuntimeError("WhatsApp message was prepared but could not be submitted because pyautogui is unavailable.") from error
        try:
            import win32con
            import win32gui

            windows: list[int] = []

            def collect(handle: int, _: object) -> None:
                if win32gui.IsWindowVisible(handle) and "whatsapp" in win32gui.GetWindowText(handle).casefold():
                    windows.append(handle)

            win32gui.EnumWindows(collect, None)
            if windows:
                win32gui.ShowWindow(windows[0], win32con.SW_RESTORE)
                win32gui.SetForegroundWindow(windows[0])
                sleep(0.5)
        except Exception:
            pass
        pyautogui.press("enter", presses=2, interval=0.35)


_agent = CommunicationAgent()


def send_whatsapp_message(recipient: str, message: str) -> str:
    return _agent.send_whatsapp_message(recipient, message)
