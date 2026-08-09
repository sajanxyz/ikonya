

from __future__ import annotations

from core.logging import logger
from core.vector_store import EmbeddingProvider, HashingEmbeddingProvider
from services.model_router import ModelRouter, ModelRouterError


class ResilientGeminiEmbeddingProvider:
    

    def __init__(self, router: ModelRouter, dimensions: int) -> None:
        self._router = router
        self._fallback = HashingEmbeddingProvider(dimensions)

    @property
    def dimensions(self) -> int:
        return self._fallback.dimensions

    def embed(self, text: str) -> list[float]:
        
        try:
            vector = self._router.embed(text)
            if len(vector) != self.dimensions:
                raise ModelRouterError(
                    f"Embedding service returned {len(vector)} dimensions; expected {self.dimensions}."
                )
            return vector
        except (ModelRouterError, ValueError) as error:
            logger.warning("Gemini embedding unavailable; using local continuity embedding: %s", error)
            return self._fallback.embed(text)
