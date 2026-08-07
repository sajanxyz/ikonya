"""Small persistent vector database used for durable IKONYA memory.

The store has no server dependency. It uses SQLite for atomic persistence and
an injectable embedding provider.  Its default hashing embedding is a genuine
dense vector representation and keeps the assistant usable offline; deployers
can swap in a neural provider without changing memory code.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import struct
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Protocol, Sequence
from uuid import uuid4

from core.logging import logger


class EmbeddingProvider(Protocol):
    """Produces normalized dense vectors for semantically retrievable text."""

    @property
    def dimensions(self) -> int: ...

    def embed(self, text: str) -> list[float]: ...


class HashingEmbeddingProvider:
    """Deterministic feature-hashing embedder with word and character signals."""

    _token_re = re.compile(r"[\w']+", re.UNICODE)

    def __init__(self, dimensions: int = 384) -> None:
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self._dimensions
        tokens = self._token_re.findall(text.casefold())
        features = list(tokens)
        features.extend(" ".join(tokens[index : index + 2]) for index in range(len(tokens) - 1))
        for token in tokens:
            compact = f"<{token}>"
            features.extend(compact[index : index + 3] for index in range(max(0, len(compact) - 2)))
        for feature in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            number = int.from_bytes(digest, "big")
            index = number % self._dimensions
            vector[index] += 1.0 if number & 1 else -1.0
        magnitude = math.sqrt(sum(component * component for component in vector))
        return [component / magnitude for component in vector] if magnitude else vector


@dataclass(frozen=True, slots=True)
class VectorMatch:
    """A memory returned from a similarity query."""

    id: str
    namespace: str
    text: str
    metadata: dict[str, Any]
    score: float


class SQLiteVectorStore:
    """Thread-safe cosine-similarity vector store backed by SQLite."""

    def __init__(self, database_path: Path, embeddings: EmbeddingProvider) -> None:
        self._database_path = database_path
        self._embeddings = embeddings
        self._lock = threading.RLock()
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._database_path, timeout=10, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS vector_documents (
                    id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    text TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    embedding BLOB NOT NULL,
                    dimensions INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_vector_namespace ON vector_documents(namespace)")

    @staticmethod
    def _pack(vector: Sequence[float]) -> bytes:
        return struct.pack(f"!{len(vector)}f", *vector)

    @staticmethod
    def _unpack(blob: bytes, dimensions: int) -> tuple[float, ...]:
        return struct.unpack(f"!{dimensions}f", blob)

    def upsert(self, namespace: str, text: str, metadata: dict[str, Any], document_id: str | None = None) -> str:
        """Create or replace a vector document and return its stable ID."""
        if not namespace or not text.strip():
            raise ValueError("namespace and text are required for vector storage")
        vector = self._embeddings.embed(text)
        document_id = document_id or str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO vector_documents(id, namespace, text, metadata_json, embedding, dimensions, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
                   ON CONFLICT(id) DO UPDATE SET namespace=excluded.namespace, text=excluded.text,
                   metadata_json=excluded.metadata_json, embedding=excluded.embedding, dimensions=excluded.dimensions""",
                (document_id, namespace, text, json.dumps(metadata, ensure_ascii=False), self._pack(vector), len(vector)),
            )
        return document_id

    def delete(self, document_id: str) -> None:
        with self._lock, self._connect() as connection:
            connection.execute("DELETE FROM vector_documents WHERE id = ?", (document_id,))

    def search(self, query: str, *, namespaces: Sequence[str] = (), limit: int = 5) -> list[VectorMatch]:
        """Return highest cosine matches, filtering low-value zero matches."""
        if not query.strip() or limit < 1:
            return []
        query_vector = self._embeddings.embed(query)
        placeholders = ",".join("?" for _ in namespaces)
        query_sql = "SELECT * FROM vector_documents"
        params: list[Any] = []
        if namespaces:
            query_sql += f" WHERE namespace IN ({placeholders})"
            params.extend(namespaces)
        with self._lock, self._connect() as connection:
            rows = connection.execute(query_sql, params).fetchall()
        matches: list[VectorMatch] = []
        for row in rows:
            if row["dimensions"] != len(query_vector):
                logger.warning("Skipping vector document with incompatible dimensions: %s", row["id"])
                continue
            vector = self._unpack(row["embedding"], row["dimensions"])
            score = sum(left * right for left, right in zip(query_vector, vector, strict=True))
            if score > 0:
                matches.append(
                    VectorMatch(row["id"], row["namespace"], row["text"], json.loads(row["metadata_json"]), score)
                )
        return sorted(matches, key=lambda item: item.score, reverse=True)[:limit]
