

from __future__ import annotations

import unittest

from services.embeddings import ResilientGeminiEmbeddingProvider
from services.model_router import ModelRouterError


class _Router:
    def __init__(self, value: object) -> None:
        self.value = value

    def embed(self, text: str) -> list[float]:
        if isinstance(self.value, Exception):
            raise self.value
        return self.value  


class EmbeddingProviderTests(unittest.TestCase):
    def test_uses_remote_vector_when_its_dimensions_match(self) -> None:
        provider = ResilientGeminiEmbeddingProvider(_Router([0.1, 0.2, 0.3, 0.4]), 4)  
        self.assertEqual(provider.embed("hello"), [0.1, 0.2, 0.3, 0.4])

    def test_falls_back_to_local_embedding_when_remote_route_fails(self) -> None:
        provider = ResilientGeminiEmbeddingProvider(_Router(ModelRouterError("quota exceeded")), 64)  
        vector = provider.embed("hello")
        self.assertEqual(len(vector), 64)
        self.assertNotEqual(vector, [0.0] * 64)
