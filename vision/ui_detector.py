

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from vision.ocr import OcrEngine, TextRegion


@dataclass(frozen=True, slots=True)
class UIElement:
    

    label: str
    confidence: float
    left: int
    top: int
    width: int
    height: int


class UiDetector:
    

    def __init__(self, ocr: OcrEngine | None = None) -> None:
        self._ocr = ocr or OcrEngine()

    def find(self, image_path: Path, query: str, limit: int = 5) -> list[UIElement]:
        
        if not query.strip():
            raise ValueError("A UI query is required")
        elements = [self._as_element(region, query) for region in self._ocr.detect_regions(image_path)]
        return sorted(elements, key=lambda item: item.confidence, reverse=True)[:max(1, limit)]

    @staticmethod
    def rank(query: str, label: str) -> float:
        
        normalized_query = " ".join(query.casefold().split())
        normalized_label = " ".join(label.casefold().split())
        if normalized_query == normalized_label:
            return 1.0
        query_tokens = set(normalized_query.split())
        label_tokens = set(normalized_label.split())
        overlap = len(query_tokens & label_tokens) / max(1, len(query_tokens | label_tokens))
        sequence = SequenceMatcher(None, normalized_query, normalized_label).ratio()
        return max(overlap, sequence * 0.85)

    def _as_element(self, region: TextRegion, query: str) -> UIElement:
        return UIElement(region.text, self.rank(query, region.text) * (region.confidence / 100.0), region.left, region.top, region.width, region.height)
