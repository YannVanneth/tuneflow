"""What Autopilot needs to know about a training file: how long a long example is, and how much of the text is
in a non-Latin script (Khmer, Thai, ...). Read once per file version and kept in memory."""

import json
import math
import os
from functools import lru_cache
from pathlib import Path

from tuneflow_api.autopilot import DataStats
from tuneflow_api.estimator import _NON_LATIN, count_tokens


def _strings(value: object) -> list[str]:
    """Every piece of text in one example (all formats: messages, instruction/output, prompt/chosen/rejected, text)."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


@lru_cache(maxsize=64)
def _stats(path: str, fmt: str, _mtime_ns: int, _size: int) -> DataStats:
    lengths: list[float] = []
    chars = other = 0
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            texts = _strings(obj)
            lengths.append(sum(count_tokens(t) for t in texts))
            for t in texts:
                chars += sum(1 for c in t if not c.isspace())
                other += len(_NON_LATIN.findall(t))
    lengths.sort()
    p95 = math.ceil(lengths[max(0, math.ceil(0.95 * len(lengths)) - 1)]) if lengths else None
    return DataStats(
        n_examples=len(lengths),
        n_tokens=max(1, round(sum(lengths))),
        p95_example_tokens=p95,
        non_latin_share=round(other / chars, 4) if chars else 0.0,
        format="preference" if fmt == "preference" else "instruction" if fmt == "instruction" else "chat",
    )


def dataset_stats(path: str | Path, format: str) -> DataStats:
    """Stats of the training file at `path`. Raises OSError when it cannot be read."""
    st = os.stat(path)
    return _stats(str(path), format, st.st_mtime_ns, st.st_size)
