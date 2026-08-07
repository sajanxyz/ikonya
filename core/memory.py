"""Compact, structured, and retrievable long-term memory for IKONYA.

Raw dialogue is a short-lived working set.  As it ages, it is replaced by a
concise episodic summary, while durable user facts are merged by stable keys.
Both summaries and facts are embedded into the local vector database so only
relevant knowledge is returned to the brain for a given turn.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator, Protocol, Sequence
from uuid import uuid4

from config import MEMORY_FILE, Settings, get_settings
from core.contracts import utc_now
from core.logging import logger
from core.vector_store import HashingEmbeddingProvider, SQLiteVectorStore, VectorMatch


@dataclass(frozen=True, slots=True)
class ConversationTurn:
    """A short-lived interaction retained for immediate conversational context."""

    id: str
    session_id: str
    user: str
    assistant: str
    created_at: str


@dataclass(frozen=True, slots=True)
class MemoryFact:
    """A merged, durable statement about a user or their preferences."""

    key: str
    subject: str
    predicate: str
    value: str
    confidence: float
    updated_at: str

    @property
    def text(self) -> str:
        return f"{self.subject} {self.predicate.replace('_', ' ')} {self.value}."


@dataclass(frozen=True, slots=True)
class RetrievedMemory:
    """Relevant memory payload given to the conversation manager."""

    facts: tuple[MemoryFact, ...]
    episodes: tuple[str, ...]

    def render(self, character_limit: int = 1800) -> str:
        """Render bounded, untrusted memory for inclusion in an LLM prompt."""
        lines: list[str] = []
        if self.facts:
            lines.append("Relevant user facts:")
            lines.extend(f"- {fact.text}" for fact in self.facts)
        if self.episodes:
            lines.append("Relevant past episodes:")
            lines.extend(f"- {episode}" for episode in self.episodes)
        return "\n".join(lines)[:character_limit]


class ConversationSummarizer(Protocol):
    """A pluggable summarizer; an LLM-backed one may be injected at startup."""

    def summarize(self, turns: Sequence[ConversationTurn]) -> str: ...


class CompactSummarizer:
    """Deterministic fallback that safely compacts dialogue without an LLM."""

    def summarize(self, turns: Sequence[ConversationTurn]) -> str:
        requests = [f"User requested: {turn.user.strip()}" for turn in turns if turn.user.strip()]
        outcomes = [f"IKONYA responded: {turn.assistant.strip()}" for turn in turns if turn.assistant.strip()]
        parts = (requests[-4:] + outcomes[-3:])
        return " ".join(part[:300] for part in parts)[:1800]


class MemoryService:
    """Owns transactional memory persistence and deterministic compaction."""

    _preference_pattern = re.compile(
        r"\b(?:i\s+(?:prefer|like|love|hate)|my\s+favorite)\s+(?P<value>.+)", re.IGNORECASE
    )
    _name_pattern = re.compile(r"\bmy\s+name\s+is\s+(?P<value>[A-Za-z][A-Za-z .'-]{0,60})", re.IGNORECASE)
    _location_pattern = re.compile(r"\bI\s+(?:live|am\s+based)\s+in\s+(?P<value>[A-Za-z][A-Za-z ,.'-]{0,80})", re.IGNORECASE)

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        summarizer: ConversationSummarizer | None = None,
        vector_store: SQLiteVectorStore | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._lock = threading.RLock()
        self._summarizer = summarizer or CompactSummarizer()
        self._vectors = vector_store or SQLiteVectorStore(
            self._settings.database_path,
            HashingEmbeddingProvider(self._settings.embedding_dimensions),
        )
        self._initialize()
        self._migrate_legacy_memory_once()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._settings.database_path, timeout=10, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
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
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS memory_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS recent_turns (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL, user_text TEXT NOT NULL,
                    assistant_text TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_recent_turns_session_created
                    ON recent_turns(session_id, created_at);
                CREATE TABLE IF NOT EXISTS episode_summaries (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL, content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS memory_facts (
                    fact_key TEXT PRIMARY KEY, subject TEXT NOT NULL, predicate TEXT NOT NULL,
                    value TEXT NOT NULL, confidence REAL NOT NULL, source TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def _migrate_legacy_memory_once(self) -> None:
        """Import prior JSON memory once, then let the compact store own data."""
        with self._lock, self._connect() as connection:
            migrated = connection.execute("SELECT 1 FROM memory_meta WHERE key='legacy_memory_migrated'").fetchone()
        if migrated or not MEMORY_FILE.exists():
            return
        try:
            legacy = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
            for key, value in legacy.get("preferences", {}).items():
                self.set_preference(str(key), str(value), source="legacy-import")
            for entry in legacy.get("conversation", []):
                user = str(entry.get("user", "")).strip()
                assistant = str(entry.get("ai", "")).strip()
                if user or assistant:
                    self.record_turn(user, assistant, session_id="legacy")
        except (OSError, ValueError, TypeError) as error:
            logger.warning("Legacy memory migration skipped: %s", error)
        finally:
            with self._lock, self._connect() as connection:
                connection.execute(
                    "INSERT OR REPLACE INTO memory_meta(key, value) VALUES ('legacy_memory_migrated', ?)", (utc_now(),)
                )

    def record_turn(self, user: str, assistant: str, *, session_id: str = "default") -> ConversationTurn:
        """Persist one turn, derive facts, and compact old dialogue automatically."""
        user = user.strip()
        assistant = assistant.strip()
        if not user:
            raise ValueError("Cannot store an empty user turn")
        turn = ConversationTurn(str(uuid4()), session_id, user, assistant, utc_now())
        with self._lock, self._connect() as connection:
            connection.execute(
                "INSERT INTO recent_turns(id, session_id, user_text, assistant_text, created_at) VALUES (?, ?, ?, ?, ?)",
                (turn.id, turn.session_id, turn.user, turn.assistant, turn.created_at),
            )
        for fact in self._extract_facts(user):
            self.upsert_fact(*fact, source=f"turn:{turn.id}")
        self._compact_if_needed(session_id)
        return turn

    def _extract_facts(self, text: str) -> Iterable[tuple[str, str, str, str, float]]:
        """Extract only explicit durable facts; guesses are deliberately excluded."""
        match = self._name_pattern.search(text)
        if match:
            yield ("profile:name", "User", "name_is", match.group("value").strip(" ."), 0.98)
        match = self._location_pattern.search(text)
        if match:
            yield ("profile:location", "User", "location_is", match.group("value").strip(" ."), 0.92)
        match = self._preference_pattern.search(text)
        if match:
            value = match.group("value").strip(" .")
            if 2 <= len(value) <= 160:
                yield (f"preference:{value.casefold()[:48]}", "User", "preference", value, 0.78)

    def _compact_if_needed(self, session_id: str) -> None:
        with self._lock:
            turns = self.get_recent_turns(session_id=session_id, limit=10_000)
            if len(turns) <= self._settings.recent_turn_limit:
                return
            compact_count = min(self._settings.summary_turn_threshold, len(turns) - self._settings.recent_turn_limit + 1)
            compacted = turns[:compact_count]
            summary = self._summarizer.summarize(compacted).strip()
            if not summary:
                return
            summary_id = str(uuid4())
            with self._connect() as connection:
                connection.execute(
                    "INSERT INTO episode_summaries(id, session_id, content, created_at) VALUES (?, ?, ?, ?)",
                    (summary_id, session_id, summary, utc_now()),
                )
                connection.executemany("DELETE FROM recent_turns WHERE id = ?", ((turn.id,) for turn in compacted))
            self._vectors.upsert("episode", summary, {"session_id": session_id}, document_id=f"episode:{summary_id}")

    def upsert_fact(
        self, key: str, subject: str, predicate: str, value: str, confidence: float, *, source: str
    ) -> MemoryFact:
        """Merge a fact by its stable key; newer explicit statements supersede older ones."""
        if not key or not value.strip():
            raise ValueError("Fact key and value are required")
        fact = MemoryFact(key, subject, predicate, value.strip(), max(0.0, min(confidence, 1.0)), utc_now())
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO memory_facts(fact_key, subject, predicate, value, confidence, source, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(fact_key) DO UPDATE SET subject=excluded.subject, predicate=excluded.predicate,
                   value=excluded.value, confidence=excluded.confidence, source=excluded.source,
                   updated_at=excluded.updated_at""",
                (fact.key, fact.subject, fact.predicate, fact.value, fact.confidence, source, fact.updated_at),
            )
        self._vectors.upsert("fact", fact.text, {"fact_key": key}, document_id=f"fact:{key}")
        return fact

    def set_preference(self, key: str, value: Any, *, source: str = "user") -> MemoryFact:
        return self.upsert_fact(f"preference:{key}", "User", key, str(value), 0.9, source=source)

    def get_preference(self, key: str, default: Any = None) -> Any:
        fact = self.get_fact(f"preference:{key}")
        return fact.value if fact else default

    def get_fact(self, key: str) -> MemoryFact | None:
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT * FROM memory_facts WHERE fact_key = ?", (key,)).fetchone()
        return self._row_to_fact(row) if row else None

    @staticmethod
    def _row_to_fact(row: sqlite3.Row) -> MemoryFact:
        return MemoryFact(row["fact_key"], row["subject"], row["predicate"], row["value"], row["confidence"], row["updated_at"])

    def get_recent_turns(self, *, session_id: str = "default", limit: int = 8) -> list[ConversationTurn]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM recent_turns WHERE session_id = ? ORDER BY created_at DESC LIMIT ?", (session_id, limit)
            ).fetchall()
        return [ConversationTurn(row["id"], row["session_id"], row["user_text"], row["assistant_text"], row["created_at"]) for row in reversed(rows)]

    def retrieve(self, query: str, *, limit: int = 5) -> RetrievedMemory:
        """Retrieve relevant facts and episode summaries, never raw old transcripts."""
        matches = self._vectors.search(query, namespaces=("fact", "episode"), limit=limit)
        facts: list[MemoryFact] = []
        episodes: list[str] = []
        seen_facts: set[str] = set()
        for match in matches:
            if match.namespace == "fact":
                key = str(match.metadata.get("fact_key", ""))
                if key and key not in seen_facts:
                    fact = self.get_fact(key)
                    if fact:
                        facts.append(fact)
                        seen_facts.add(key)
            elif match.namespace == "episode":
                episodes.append(match.text)
        return RetrievedMemory(tuple(facts), tuple(episodes))


_memory: MemoryService | None = None


def get_memory() -> MemoryService:
    """Return the process-wide memory system."""
    global _memory
    if _memory is None:
        _memory = MemoryService()
    return _memory


# Compatibility functions retained for existing integrations.
def add_to_conversation_memory(user_msg: str, ai_msg: str) -> None:
    get_memory().record_turn(user_msg, ai_msg)


def recall_relevant_context(query: str, top_k: int = 3) -> str:
    return get_memory().retrieve(query, limit=top_k).render()


def get_recent_conversation(limit: int = 10) -> list[dict[str, str]]:
    return [
        {"user": turn.user, "ai": turn.assistant, "timestamp": turn.created_at}
        for turn in get_memory().get_recent_turns(limit=limit)
    ]


def set_user_preference(key: str, value: Any) -> None:
    get_memory().set_preference(key, value)


def get_user_preference(key: str, default: Any = None) -> Any:
    return get_memory().get_preference(key, default)


def get_memory_system() -> dict[str, Any]:
    return {
        "add": add_to_conversation_memory,
        "recall": recall_relevant_context,
        "recent": get_recent_conversation,
        "set_pref": set_user_preference,
        "get_pref": get_user_preference,
    }
