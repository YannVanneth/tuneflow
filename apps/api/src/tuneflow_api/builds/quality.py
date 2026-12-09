"""Cheap, local quality checks (no extra AI call). They only mark examples for the review table; nothing is
removed automatically.

- duplicate: Jaccard similarity of word 3-shingles >= 0.8 against an earlier example (inverted index, so
  thousands of examples stay fast).
- not_in_source: under 30% of the answer's content words appear in the source text (not for brand_voice,
  whose rewrites are not meant to repeat the source). Words are matched as substrings of the source, so
  scripts written without spaces (Khmer) work too.
- too_short / too_long: an answer under 15 or over 4000 characters.
- personal_info: an email address, a phone number or a card-like number.
"""

from __future__ import annotations

import re
from collections import defaultdict

DUPLICATE_JACCARD = 0.8
GROUNDED_SHARE = 0.3
MIN_ANSWER_CHARS, MAX_ANSWER_CHARS = 15, 4000
SHINGLE = 3

_WORD = re.compile(r"\w+", re.UNICODE)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<![\w-])\+?\(?\d[\d ().-]{6,}\d(?![\w-])")
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
STOPWORDS = frozenset(["a", "an", "the", "and", "or", "but", "if", "then", "so", "of", "to", "in", "on", "at", "by", "for", "with", "from", "as", "is", "are", "was", "were", "be", "been", "being", "it", "its", "this", "that", "these", "those", "there", "here", "what", "which", "who", "whom", "whose", "when", "where", "why", "how", "i", "you", "he", "she", "we", "they", "me", "him", "her", "us", "them", "my", "your", "his", "our", "their", "not", "no", "yes", "do", "does", "did", "done", "can", "could", "will", "would", "should", "may", "might", "must", "have", "has", "had", "about", "into", "over", "under", "than", "too", "very", "just", "also", "only", "any", "all", "some", "each", "more", "most", "other", "such", "own", "same", "both", "few", "out", "up", "down", "off", "again"])


def _answers(messages: list[dict]) -> list[str]:
    return [m.get("content") or "" for m in messages if m.get("role") == "assistant"]


def shingles(messages: list[dict]) -> frozenset[tuple[str, ...]]:
    words = _WORD.findall(" ".join(m.get("content") or "" for m in messages).lower())
    if len(words) < SHINGLE:
        return frozenset([tuple(words)]) if words else frozenset()
    return frozenset(tuple(words[i:i + SHINGLE]) for i in range(len(words) - SHINGLE + 1))


class DuplicateIndex:
    """Shingle sets of the examples seen so far, with an inverted index to find near-copies quickly."""

    def __init__(self) -> None:
        self._sets: dict[int, frozenset] = {}
        self._by_shingle: dict[tuple, set[int]] = defaultdict(set)

    def add(self, example_id: int, messages: list[dict]) -> None:
        self.remove(example_id)
        s = shingles(messages)
        self._sets[example_id] = s
        for sh in s:
            self._by_shingle[sh].add(example_id)

    def remove(self, example_id: int) -> None:
        for sh in self._sets.pop(example_id, frozenset()):
            self._by_shingle[sh].discard(example_id)

    def is_duplicate(self, messages: list[dict], *, self_id: int | None = None) -> bool:
        s = shingles(messages)
        if not s:
            return False
        overlap: dict[int, int] = defaultdict(int)
        for sh in s:
            for other in self._by_shingle.get(sh, ()):
                if other != self_id:
                    overlap[other] += 1
        for other, common in overlap.items():
            union = len(s) + len(self._sets[other]) - common
            if union and common / union >= DUPLICATE_JACCARD:
                return True
        return False


def _not_in_source(messages: list[dict], source: str) -> bool:
    src = source.lower()
    words = [w for a in _answers(messages) for w in _WORD.findall(a.lower())
             if w not in STOPWORDS and not w.isdigit() and len(w) > 2]
    if not words:
        return False
    found = sum(1 for w in words if w in src)
    return found / len(words) < GROUNDED_SHARE


def _personal_info(messages: list[dict]) -> bool:
    for m in messages:
        text = m.get("content") or ""
        if _EMAIL.search(text):
            return True
        for match in _PHONE.finditer(text):
            digits = re.sub(r"\D", "", match.group(0))
            looks_like_dates = re.fullmatch(r"[\d]{4}[-/.][\d]{1,4}([-/.][\d]{1,4})?", match.group(0).strip())
            if 8 <= len(digits) <= 15 and not looks_like_dates:
                return True
        if _CARD.search(text):
            return True
    return False


def check_example(messages: list[dict], source_text: str | None, goal: str, seen: DuplicateIndex,
                  *, self_id: int | None = None) -> list[str]:
    """IssueCodes for one example, in a stable order. `seen` holds the examples it is compared with."""
    issues: list[str] = []
    if seen.is_duplicate(messages, self_id=self_id):
        issues.append("duplicate")
    if source_text and goal != "brand_voice" and _not_in_source(messages, source_text):
        issues.append("not_in_source")
    answers = _answers(messages)
    if any(len(a.strip()) < MIN_ANSWER_CHARS for a in answers):
        issues.append("too_short")
    if any(len(a) > MAX_ANSWER_CHARS for a in answers):
        issues.append("too_long")
    if _personal_info(messages):
        issues.append("personal_info")
    return issues
