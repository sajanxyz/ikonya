

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Contact:
    name: str
    phone: str
    category: str = ""
    notes: str = ""
    aliases: tuple[str, ...] = ()


class ContactDirectory:
    

    _heading = re.compile(r"^##\s+(.+?)\s*$")
    _field = re.compile(r"^(Phone|Category|Notes):\s*(.*?)\s*$", re.IGNORECASE)

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or Path(__file__).resolve().parent.parent / "contact.md"

    def contacts(self) -> list[Contact]:
        if not self._path.is_file():
            raise FileNotFoundError("contact.md was not found in the IKONYA workspace.")
        records: list[dict[str, str]] = []
        current: dict[str, str] | None = None
        for raw_line in self._path.read_text(encoding="utf-8").splitlines():
            heading = self._heading.match(raw_line)
            if heading:
                if current:
                    records.append(current)
                current = {"name": heading.group(1).strip()}
                continue
            field = self._field.match(raw_line)
            if field and current is not None:
                current[field.group(1).casefold()] = field.group(2).strip()
        if current:
            records.append(current)
        return [
            Contact(
                self._aliases(record["name"])[0],
                self._normalize_phone(record["phone"]),
                record.get("category", ""),
                record.get("notes", ""),
                self._aliases(record["name"]),
            )
            for record in records
            if record.get("name") and record.get("phone")
        ]

    def resolve(self, name: str) -> Contact:
        query = self._normalize_name(name)
        candidates = self.contacts()
        scored = [
            (max(self._score(query, self._normalize_name(alias)) for alias in contact.aliases), contact)
            for contact in candidates
        ]
        if not scored:
            raise LookupError("No usable contacts are stored in contact.md.")
        score, contact = max(scored, key=lambda item: item[0])
        if score < 0.60:
            raise LookupError(f"No contact confidently matches '{name}'.")
        return contact

    def assistant_context(self) -> str:
        entries = []
        for contact in self.contacts():
            aliases = contact.aliases
            label = aliases[0]
            if len(aliases) > 1:
                label = f"{label} (also known as {', '.join(aliases[1:])})"
            entries.append(label)
        return "; ".join(entries)

    @staticmethod
    def _normalize_name(value: str) -> str:
        normalized = re.sub(r"\b(?:my|to|the|a|an|please)\b", "", value.casefold())
        return re.sub(r"\s+", " ", normalized).strip()

    @staticmethod
    def _aliases(value: str) -> tuple[str, ...]:
        aliases = tuple(alias.strip() for alias in re.split(r"[/,;|]", value) if alias.strip())
        return aliases or (value.strip(),)

    @staticmethod
    def _score(query: str, candidate: str) -> float:
        if query == candidate or query in candidate or candidate in query:
            return 1.0
        query_compact = re.sub(r"[^a-z0-9]", "", query)
        candidate_compact = re.sub(r"[^a-z0-9]", "", candidate)
        query_folded = re.sub(r"(.)\1+", r"\1", query_compact)
        candidate_folded = re.sub(r"(.)\1+", r"\1", candidate_compact)
        direct = SequenceMatcher(None, query_compact, candidate_compact).ratio()
        folded = SequenceMatcher(None, query_folded, candidate_folded).ratio()
        return max(direct, folded)

    @staticmethod
    def _normalize_phone(value: str) -> str:
        normalized = re.sub(r"[\s()-]", "", value)
        if not re.fullmatch(r"\+\d{7,15}", normalized):
            raise ValueError("Contact phone numbers must use international format, for example +9779812345678.")
        return normalized
