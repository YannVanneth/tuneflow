"""Cut extracted text into pieces of about `target_tokens`, with a little overlap so no fact is split
across two pieces without context. Pieces never cross a heading, except that small neighbouring
sections are packed together so a file of many short sections does not cost one AI call each."""

import math
import re
from dataclasses import dataclass

from tuneflow_api.estimator import count_tokens as _rough_tokens

_PIECE = re.compile(r"\S+\s*")


@dataclass(frozen=True)
class ChunkText:
    heading: str | None
    text: str
    n_tokens: int


def count_tokens(text: str) -> int:
    """Whole tokens, by script: Latin ~4 characters per token, other scripts (Khmer, ...) ~1.5.
    Same rule as the training estimator."""
    return math.ceil(_rough_tokens(text) - 1e-9) if text else 0


def _pieces(text: str, limit: int) -> list[str]:
    """Words with their trailing space; a run longer than `limit` tokens (Khmer has no spaces between
    words) is cut into character slices that fit."""
    out: list[str] = []
    for word in _PIECE.findall(text):
        if count_tokens(word) <= limit:
            out.append(word)
            continue
        step = max(1, math.floor(limit * 1.5))  # 1.5 characters per token is the most expensive script
        out.extend(word[i:i + step] for i in range(0, len(word), step))
    return out


def _split(heading: str | None, text: str, target: int, overlap: int) -> list[ChunkText]:
    pieces = _pieces(text, target)
    raw = [_rough_tokens(p) for p in pieces]  # token counts add up exactly; round only at the end
    chunks: list[ChunkText] = []
    start = 0
    while start < len(pieces):
        end, total = start + 1, raw[start]
        while end < len(pieces) and math.ceil(total + raw[end] - 1e-9) <= target:
            total += raw[end]
            end += 1
        body = "".join(pieces[start:end]).strip()
        if body:
            chunks.append(ChunkText(heading, body, count_tokens(body)))
        if end >= len(pieces):
            break
        # Step back over the last pieces worth up to `overlap` tokens, but always move forward.
        back, back_tokens = end, 0.0
        while back - 1 > start and back_tokens + raw[back - 1] <= overlap:
            back -= 1
            back_tokens += raw[back]
        start = back
    return chunks


def chunk(sections: list[tuple[str | None, str]], target_tokens: int = 1500,
          overlap_tokens: int = 150) -> list[ChunkText]:
    overlap_tokens = min(overlap_tokens, target_tokens // 2)
    out: list[ChunkText] = []
    pack_heading: str | None = None
    pack: list[str] = []

    def flush() -> None:
        nonlocal pack, pack_heading
        if pack:
            out.extend(_split(pack_heading, "\n\n".join(pack), target_tokens, overlap_tokens))
        pack, pack_heading = [], None

    for heading, text in sections:
        text = text.strip()
        if not text:
            continue
        if pack:
            joined = "\n\n".join([*pack, f"{heading}\n{text}" if heading else text])
            if count_tokens(joined) <= target_tokens:
                pack.append(f"{heading}\n{text}" if heading else text)
                continue
            flush()
        pack_heading, pack = heading, [text]
        if count_tokens(text) > target_tokens:
            flush()
    flush()
    return out
