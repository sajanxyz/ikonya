

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Mapping

from services.model_router import ModelRouter, TaskKind, get_model_router


class ImageAnalyzer:
    

    def __init__(self, router: ModelRouter | None = None) -> None:
        self._router = router or get_model_router()

    def analyze(self, image_path: Path, question: str) -> str:
        
        path = image_path.resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Image not found: {path}")
        mime_type = mimetypes.guess_type(path.name)[0]
        if mime_type not in {"image/png", "image/jpeg", "image/webp"}:
            raise ValueError("Image analysis supports PNG, JPEG, and WebP files")
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        response = self._router.generate_content(
            [{"role": "user", "parts": [{"text": question}, {"inlineData": {"mimeType": mime_type, "data": encoded}}]}],
            task_kind=TaskKind.REASONING,
        )
        return self._extract_text(response)

    @staticmethod
    def _extract_text(response: Mapping[str, object]) -> str:
        try:
            parts = response["candidates"][0]["content"]["parts"]  
            text = "".join(str(part.get("text", "")) for part in parts if isinstance(part, dict))
        except (KeyError, IndexError, TypeError):
            text = ""
        if not text.strip():
            raise RuntimeError("The image model returned no textual analysis")
        return text.strip()
