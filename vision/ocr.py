

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


class OcrUnavailableError(RuntimeError):
    pass
    


@dataclass(frozen=True, slots=True)
class TextRegion:
    

    text: str
    confidence: float
    left: int
    top: int
    width: int
    height: int


class OcrEngine:
    

    def extract_text(self, image_path: Path) -> str:
        
        pytesseract = self._load()
        try:
            return pytesseract.image_to_string(str(image_path)).strip()
        except Exception as error:
            raise OcrUnavailableError(f"OCR could not read {image_path.name}: {error}") from error

    def detect_regions(self, image_path: Path, min_confidence: float = 45.0) -> list[TextRegion]:
        
        pytesseract = self._load()
        try:
            data = pytesseract.image_to_data(str(image_path), output_type=pytesseract.Output.DICT)
        except Exception as error:
            raise OcrUnavailableError(f"OCR could not inspect {image_path.name}: {error}") from error
        regions: list[TextRegion] = []
        for index, raw_text in enumerate(data.get("text", [])):
            text = str(raw_text).strip()
            try:
                confidence = float(data["conf"][index])
            except (KeyError, IndexError, TypeError, ValueError):
                confidence = -1.0
            if text and confidence >= min_confidence:
                regions.append(
                    TextRegion(
                        text=text,
                        confidence=confidence,
                        left=int(data["left"][index]),
                        top=int(data["top"][index]),
                        width=int(data["width"][index]),
                        height=int(data["height"][index]),
                    )
                )
        return regions

    @staticmethod
    def _load():
        try:
            import pytesseract

            return pytesseract
        except ImportError as error:
            raise OcrUnavailableError("OCR requires pytesseract and the Tesseract Windows application.") from error
