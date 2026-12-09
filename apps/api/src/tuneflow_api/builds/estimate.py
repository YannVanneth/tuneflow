"""The price shown before any example is made, and the plan (and spending cap) generation then follows.

Rough rules:
- Examples per piece of text = target / pieces, between 3 and 8. When the target is smaller than 3 per piece,
  only enough pieces (spread evenly through the files) are used.
- Each piece is one AI call: the instructions + the piece in, the examples (plus some reasoning) out.
- Each call reserves 1.5x its expected input and its longest possible answer (max_tokens), so no call can
  cost more than it reserved. usd_high is the sum of those, rounded up to whole cents: it is the "at most"
  people see AND the cap generation keeps (it stops before the call that could take the spend past it).
- AI spend counts toward the same monthly budget as GPU runs.
- With a model whose price isn't known (and not in demo mode) nothing is made: the estimate says so and
  generating refuses with `price_unknown`, since no cap could be enforced.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from tuneflow_api.builds.export import MIN_EXAMPLES
from tuneflow_api.builds.prompts import MAX_PER_CHUNK, examples_per_chunk, system_prompt
from tuneflow_api.builds.schemas import GenEstimate
from tuneflow_api.estimator import count_tokens
from tuneflow_api.llm import demo as demo_llm
from tuneflow_api.llm.factory import demo_on, llm_model, llm_price
from tuneflow_api.models import BuildChunk, BuildSource, DatasetBuild, User
from tuneflow_api.runs.budget import available_budget_usd
from tuneflow_api.settings_service import SettingsService

# Output size of one example, by goal (the JSON around it included).
OUT_TOKENS_PER_EXAMPLE = {"answer_questions": 150, "brand_voice": 250, "support_bot": 450, "extract_classify": 150}
REASONING_TOKENS_PER_CALL = 500  # models that think before answering bill it as output
PROMPT_EXTRA_TOKENS = 80  # the request line and file/section names around the piece
HIGH_INPUT = 1.5
CHARS_PER_PAGE = 3000  # for files with no page count (text, web pages)
CONCURRENCY = 4
SECONDS_PER_CALL = 30.0
BUDGET_EPSILON = 1e-9


# The sentences of GenEstimate.explanations. The web translates them by template ({name} placeholders), so a
# change here needs its Khmer in apps/web/lib/i18n/km-builds.ts (tests/test_server_strings.py checks it).
EXPLAIN: dict[str, str] = {
    "parts": "About {per_chunk} examples from each of {parts} parts of your files ({pages} pages in all).",
    "some_parts": "Only {used} of the {total} parts are used, to make about the number of examples you asked for.",
    "need_more_files": "Your files have enough text for about {n} examples. Add more files for more.",
    "small_files": ("Your files are short, so they give only about {n} examples, just enough to train. "
                    "Add more files for a better result."),
    "demo": "Demo mode: a built-in demo AI writes the examples, so nothing is charged.",
    "no_price": ("The price of the AI model {model} isn't known, so examples can't be made with it yet. "
                 "Your admin can enter its price in Settings."),
    "priced": "The AI model {model} writes the examples. It stops before the cost would go over ${usd}.",
    "over_budget": "This is more than the ${left} left in your monthly budget.",
}


@dataclass
class GenPlan:
    per_chunk: int
    chunk_ids: list[int]
    cap_usd: float
    call_high_usd: dict[int, float] = field(default_factory=dict)
    max_tokens: int = 8000
    cap_is_budget: bool = False  # the cap is the monthly budget left, not the price shown

    def to_dict(self) -> dict:
        return {"per_chunk": self.per_chunk, "chunk_ids": self.chunk_ids, "cap_usd": self.cap_usd,
                "call_high_usd": {str(k): v for k, v in self.call_high_usd.items()}, "max_tokens": self.max_tokens,
                "cap_is_budget": self.cap_is_budget}

    @classmethod
    def from_dict(cls, d: dict) -> GenPlan:
        return cls(per_chunk=int(d["per_chunk"]), chunk_ids=[int(c) for c in d["chunk_ids"]],
                   cap_usd=float(d["cap_usd"]),
                   call_high_usd={int(k): float(v) for k, v in (d.get("call_high_usd") or {}).items()},
                   max_tokens=int(d.get("max_tokens", 8000)), cap_is_budget=bool(d.get("cap_is_budget", False)))


def pick_chunks(chunk_ids: list[int], n: int) -> list[int]:
    """n of the pieces, spread evenly from the first to the last."""
    if n >= len(chunk_ids):
        return list(chunk_ids)
    return [chunk_ids[math.floor(i * len(chunk_ids) / n)] for i in range(n)]


def call_usd(price: tuple[float, float] | None, in_tok: float, out_tok: float) -> float:
    if price is None:
        return 0.0
    return (in_tok * price[0] + out_tok * price[1]) / 1_000_000


def cents_up(usd: float) -> float:
    """Round up to whole cents, so the dollars people see are exactly the cap that is kept."""
    return math.ceil(round(usd * 100, 6)) / 100


def default_target(n_chunks: int) -> int:
    return max(10, min(5000, n_chunks * 5))


def make_estimate(db: Session, build: DatasetBuild, user: User, settings: SettingsService,
                  target: int | None) -> tuple[GenEstimate, GenPlan]:
    chunks = db.execute(select(BuildChunk.id, BuildChunk.n_tokens).where(BuildChunk.build_id == build.id)
                        .order_by(BuildChunk.source_id, BuildChunk.idx, BuildChunk.id)).all()
    tokens = {cid: n for cid, n in chunks}
    n_chunks = len(chunks)
    target = target or default_target(n_chunks)
    per_chunk = examples_per_chunk(target, n_chunks)
    used = pick_chunks([cid for cid, _ in chunks], max(1, math.ceil(target / per_chunk)))
    # Training needs at least MIN_EXAMPLES: never suggest fewer, even when the files are very short.
    small = 0 < n_chunks * MAX_PER_CHUNK < MIN_EXAMPLES
    if small:
        per_chunk = math.ceil(MIN_EXAMPLES / n_chunks)
        used = [cid for cid, _ in chunks]

    model = llm_model(settings)
    price = llm_price(settings)
    sys_tokens = count_tokens(system_prompt(build.goal))
    out_per_call = per_chunk * OUT_TOKENS_PER_EXAMPLE.get(build.goal, 200) + REASONING_TOKENS_PER_CALL
    max_tokens = min(16000, max(4000, int(out_per_call * 3)))
    usd = usd_high = 0.0
    highs: dict[int, float] = {}
    for cid in used:
        in_tok = sys_tokens + PROMPT_EXTRA_TOKENS + tokens[cid]
        usd += call_usd(price, in_tok, out_per_call)
        highs[cid] = call_usd(price, in_tok * HIGH_INPUT, max_tokens)  # the answer can't be longer
        usd_high += highs[cid]

    sources = db.scalars(select(BuildSource).where(BuildSource.build_id == build.id,
                                                   BuildSource.status == "ready")).all()
    n_pages = sum(s.n_pages or max(1, math.ceil(s.n_chars / CHARS_PER_PAGE)) for s in sources)
    seconds = (demo_llm.PAUSE_SECONDS if demo_on() else SECONDS_PER_CALL) * math.ceil(len(used) / CONCURRENCY)
    left = available_budget_usd(db, user)  # GPU and AI spend and holds together (runs/budget.py)
    usd_high = cents_up(usd_high)
    n_examples = per_chunk * len(used)

    explanations = [EXPLAIN["parts"].format(per_chunk=per_chunk, parts=len(used), pages=n_pages)]
    if small:
        explanations.append(EXPLAIN["small_files"].format(n=n_examples))
    elif len(used) < n_chunks:
        explanations.append(EXPLAIN["some_parts"].format(used=len(used), total=n_chunks))
    elif target > MAX_PER_CHUNK * n_chunks:
        explanations.append(EXPLAIN["need_more_files"].format(n=n_examples))
    if demo_on():
        explanations.append(EXPLAIN["demo"])
    elif price is None:
        explanations.append(EXPLAIN["no_price"].format(model=model))
    else:
        explanations.append(EXPLAIN["priced"].format(model=model, usd=f"{usd_high:.2f}"))
    fits = usd_high <= left + BUDGET_EPSILON
    if not fits:
        explanations.append(EXPLAIN["over_budget"].format(left=f"{left:.2f}"))

    usd = round(usd, 4)
    est = GenEstimate(
        n_examples=n_examples, n_pages=n_pages, usd=usd, usd_high=usd_high,
        minutes=round(max(seconds / 60, 0.1), 1), model=model, explanations=explanations,
        remaining_budget_usd=left, fits_monthly_budget=fits,
    )
    plan = GenPlan(per_chunk=per_chunk, chunk_ids=used, cap_usd=min(usd_high, left),
                   call_high_usd=highs, max_tokens=max_tokens, cap_is_budget=left < usd_high)
    return est, plan
