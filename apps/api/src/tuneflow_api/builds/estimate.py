"""The price shown before any example is made, and the plan (and spending cap) generation then follows.

Rough rules:
- Examples per piece of text = target / pieces, between 3 and 8. When the target is smaller than 3 per piece,
  only enough pieces (spread evenly through the files) are used.
- Each piece is one AI call: the instructions + the piece in, the examples (plus some reasoning) out.
- usd_high = 1.5x the expected input and 2x the expected output. Generation stops before the call that would
  take the spend past min(usd_high x 1.2, the monthly budget left).
- AI spend counts toward the same monthly budget as GPU runs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tuneflow_api.builds.prompts import MAX_PER_CHUNK, examples_per_chunk, system_prompt
from tuneflow_api.builds.schemas import GenEstimate
from tuneflow_api.estimator import count_tokens
from tuneflow_api.llm import demo as demo_llm
from tuneflow_api.llm.factory import demo_on, llm_model, llm_price
from tuneflow_api.models import BuildChunk, BuildSource, DatasetBuild, User
from tuneflow_api.runs.budget import available_budget_usd, month_start
from tuneflow_api.settings_service import SettingsService

# Output size of one example, by goal (the JSON around it included).
OUT_TOKENS_PER_EXAMPLE = {"answer_questions": 150, "brand_voice": 250, "support_bot": 450, "extract_classify": 150}
REASONING_TOKENS_PER_CALL = 500  # models that think before answering bill it as output
PROMPT_EXTRA_TOKENS = 80  # the request line and file/section names around the piece
HIGH_INPUT, HIGH_OUTPUT = 1.5, 2.0
CAP_ROOM = 1.2  # generation may go 20% over the high estimate, never more
CHARS_PER_PAGE = 3000  # for files with no page count (text, web pages)
CONCURRENCY = 4
SECONDS_PER_CALL = 30.0
BUDGET_EPSILON = 1e-9


@dataclass
class GenPlan:
    per_chunk: int
    chunk_ids: list[int]
    cap_usd: float
    call_high_usd: dict[int, float] = field(default_factory=dict)
    max_tokens: int = 8000

    def to_dict(self) -> dict:
        return {"per_chunk": self.per_chunk, "chunk_ids": self.chunk_ids, "cap_usd": self.cap_usd,
                "call_high_usd": {str(k): v for k, v in self.call_high_usd.items()}, "max_tokens": self.max_tokens}

    @classmethod
    def from_dict(cls, d: dict) -> GenPlan:
        return cls(per_chunk=int(d["per_chunk"]), chunk_ids=[int(c) for c in d["chunk_ids"]],
                   cap_usd=float(d["cap_usd"]),
                   call_high_usd={int(k): float(v) for k, v in (d.get("call_high_usd") or {}).items()},
                   max_tokens=int(d.get("max_tokens", 8000)))


def llm_spent_this_month(db: Session, user_id: int) -> float:
    """What making examples cost this person this month (builds created since the 1st, UTC)."""
    total = db.scalar(select(func.coalesce(func.sum(DatasetBuild.gen_cost_usd), 0.0)).where(
        DatasetBuild.user_id == user_id, DatasetBuild.created_at >= month_start()))
    return float(total or 0.0)


def budget_left_usd(db: Session, user: User) -> float:
    """The monthly budget left for AI spend: the GPU figure (runs/budget.py) less this month's AI spend."""
    return max(0.0, round(available_budget_usd(db, user) - llm_spent_this_month(db, user.id), 2))


def pick_chunks(chunk_ids: list[int], n: int) -> list[int]:
    """n of the pieces, spread evenly from the first to the last."""
    if n >= len(chunk_ids):
        return list(chunk_ids)
    return [chunk_ids[math.floor(i * len(chunk_ids) / n)] for i in range(n)]


def call_usd(price: tuple[float, float] | None, in_tok: float, out_tok: float) -> float:
    if price is None:
        return 0.0
    return (in_tok * price[0] + out_tok * price[1]) / 1_000_000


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

    model = llm_model(settings)
    price = llm_price(settings)
    sys_tokens = count_tokens(system_prompt(build.goal))
    out_per_call = per_chunk * OUT_TOKENS_PER_EXAMPLE.get(build.goal, 200) + REASONING_TOKENS_PER_CALL
    usd = usd_high = 0.0
    highs: dict[int, float] = {}
    for cid in used:
        in_tok = sys_tokens + PROMPT_EXTRA_TOKENS + tokens[cid]
        usd += call_usd(price, in_tok, out_per_call)
        highs[cid] = call_usd(price, in_tok * HIGH_INPUT, out_per_call * HIGH_OUTPUT)
        usd_high += highs[cid]

    sources = db.scalars(select(BuildSource).where(BuildSource.build_id == build.id,
                                                   BuildSource.status == "ready")).all()
    n_pages = sum(s.n_pages or max(1, math.ceil(s.n_chars / CHARS_PER_PAGE)) for s in sources)
    seconds = (demo_llm.PAUSE_SECONDS if demo_on() else SECONDS_PER_CALL) * math.ceil(len(used) / CONCURRENCY)
    left = budget_left_usd(db, user)
    n_examples = per_chunk * len(used)

    explanations = [(f"About {per_chunk} examples from each of {len(used)} parts of your files "
                    f"({n_pages} pages in all).")]
    if len(used) < n_chunks:
        explanations.append(f"Only {len(used)} of the {n_chunks} parts are used, to make about the number of "
                            f"examples you asked for.")
    elif target > MAX_PER_CHUNK * n_chunks:
        explanations.append(f"Your files have enough text for about {n_examples} examples. Add more files for more.")
    if demo_on():
        explanations.append("Demo mode: a built-in demo AI writes the examples, so nothing is charged.")
    elif price is None:
        explanations.append(f"The price of the AI model {model} isn't known, so the cost shows as $0. "
                            f"Your admin can enter its price in Settings.")
    else:
        explanations.append(f"The AI model {model} writes the examples. It stops before the cost would go over "
                            f"${min(usd_high * CAP_ROOM, left):.2f}.")
    fits = usd_high <= left + BUDGET_EPSILON
    if not fits:
        explanations.append(f"This is more than the ${left:.2f} left in your monthly budget.")

    usd, usd_high = round(usd, 4), round(usd_high, 4)
    est = GenEstimate(
        n_examples=n_examples, n_pages=n_pages, usd=usd, usd_high=usd_high,
        minutes=round(max(seconds / 60, 0.1), 1), model=model, explanations=explanations,
        remaining_budget_usd=left, fits_monthly_budget=fits,
    )
    max_tokens = min(16000, max(4000, int(out_per_call * 3)))
    plan = GenPlan(per_chunk=per_chunk, chunk_ids=used, cap_usd=min(usd_high * CAP_ROOM, left),
                   call_high_usd=highs, max_tokens=max_tokens)
    return est, plan
