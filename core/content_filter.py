

from __future__ import annotations

import re


class ContextFilter:
    

    _sensitive = re.compile(
        r"(?im)^\s*(?:api[_ -]?key|password|secret|token|authorization|private[_ -]?key)\s*[:=].*$"
    )
    _word = re.compile(r"[a-zA-Z0-9_]{3,}")
    _stop_words = frozenset({"this", "that", "with", "from", "your", "what", "when", "where", "please", "could", "would", "about"})

    def for_prompt(self, text: str, query: str, maximum_characters: int = 1800) -> str:
        
        redacted = self._sensitive.sub("[sensitive value redacted]", text)
        lines = [line for line in redacted.splitlines() if line.strip()]
        query_terms = {word.casefold() for word in self._word.findall(query) if word.casefold() not in self._stop_words}
        if query_terms:
            scored = [
                (len(query_terms & {word.casefold() for word in self._word.findall(line)}), index, line)
                for index, line in enumerate(lines)
            ]
            relevant = [line for score, _, line in sorted(scored, key=lambda item: (-item[0], item[1])) if score > 0]
            lines = relevant or lines[:6]
        return "\n".join(lines)[:maximum_characters]


_filter = ContextFilter()


def filter_for_prompt(text: str, query: str, maximum_characters: int = 1800) -> str:
    return _filter.for_prompt(text, query, maximum_characters)
