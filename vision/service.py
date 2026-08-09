

from __future__ import annotations

from pathlib import Path

from vision.image_analyzer import ImageAnalyzer
from vision.ocr import OcrEngine
from vision.screen_capture import ScreenCapture
from vision.ui_detector import UiDetector
from vision.window_detector import WindowDetector


class VisionService:
    

    def __init__(self) -> None:
        self._capture = ScreenCapture()
        self._ocr = OcrEngine()
        self._ui = UiDetector(self._ocr)
        self._windows = WindowDetector()
        self._analyzer = ImageAnalyzer()

    def read_screen_text(self) -> str:
        path = self._capture.capture()
        return self._ocr.extract_text(path)

    def find_ui_element(self, query: str) -> str:
        path = self._capture.capture()
        matches = self._ui.find(path, query)
        if not matches or matches[0].confidence < 0.35:
            return f"No current-screen element confidently matching '{query}' was found."
        element = matches[0]
        return f"Found '{element.label}' on the current screen (confidence {element.confidence:.0%})."

    def analyze_image(self, image_path: str, question: str = "Describe this image.") -> str:
        return self._analyzer.analyze(Path(image_path), question)

    def get_active_window(self) -> str:
        window = self._windows.active_window()
        return f"Active window: {window.title or '(untitled)'}" if window else "No active window was detected."


_vision: VisionService | None = None


def get_vision() -> VisionService:
    
    global _vision
    if _vision is None:
        _vision = VisionService()
    return _vision


def read_screen_text() -> str:
    return get_vision().read_screen_text()


def find_ui_element(query: str) -> str:
    return get_vision().find_ui_element(query)


def analyze_image(image_path: str, question: str = "Describe this image.") -> str:
    return get_vision().analyze_image(image_path, question)


def get_active_window() -> str:
    return get_vision().get_active_window()
