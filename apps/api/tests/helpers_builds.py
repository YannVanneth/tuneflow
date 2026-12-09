"""Shared setup for the example-making tests: builds with chunks inserted directly (no file reading)."""

import json

from tuneflow_api.auth import hash_password
from tuneflow_api.models import BuildChunk, BuildExample, BuildSource, DatasetBuild, User

TEXTS = [
    ("Our shop opens at nine in the morning and closes at six in the evening on weekdays. "
    "On Saturdays the shop opens at ten and closes at four. The shop is closed on Sundays and public holidays. "
    "Customers can return any item within thirty days if they keep the receipt. Refunds go back to the card "
    "that paid. Gift cards never expire and can be used online or in the shop."),
    ("Delivery inside the city takes one or two working days and costs three dollars. Orders over fifty dollars "
    "are delivered free. Parcels to other provinces take four to six working days. Every parcel has a tracking "
    "number that arrives by text message. Fragile items are packed in double boxes with paper padding."),
    ("The loyalty card gives one point for every dollar spent. One hundred points become a five dollar voucher. "
    "Members get early access to sales and a birthday discount of ten percent. Points stay valid for two years. "
    "Lost cards can be replaced at the counter for free with an identity document."),
]


def make_user(db, *, email: str = "maker@example.com", role: str = "member", budget: float = 20.0) -> User:
    user = User(email=email, name=email.split("@")[0], password_hash=hash_password("x" * 10), role=role,
                monthly_budget_usd=budget)
    db.add(user)
    db.commit()
    return user


def make_build(db, user: User, *, build_id: str = "bld_test", goal: str = "answer_questions",
               status: str = "ready", n_sources: int = 2, chunks_per_source: int = 2) -> DatasetBuild:
    b = DatasetBuild(id=build_id, user_id=user.id, name="Shop help", goal=goal, status=status)
    db.add(b)
    db.flush()
    for s in range(n_sources):
        sid = f"src_{build_id}_{s}"
        db.add(BuildSource(id=sid, build_id=build_id, kind="file", name=f"file{s}.pdf", status="ready", n_pages=3,
                           n_chars=3000))
        db.flush()
        for i in range(chunks_per_source):
            text = TEXTS[(s * chunks_per_source + i) % len(TEXTS)]
            db.add(BuildChunk(build_id=build_id, source_id=sid, idx=i, heading=f"Part {i}", text=text,
                              n_tokens=len(text) // 4))
    db.commit()
    return b


def add_examples(db, build_id: str, n: int, *, chunk_id: int | None = None, **kw) -> list[BuildExample]:
    rows = []
    for i in range(n):
        msgs = [{"role": "user", "content": f"Question number {i} about topic {i * 7}?"},
                {"role": "assistant", "content": f"Answer number {i}: the details for topic {i * 7} are here."}]
        rows.append(BuildExample(build_id=build_id, chunk_id=chunk_id, messages_json=json.dumps(msgs), **kw))
    db.add_all(rows)
    db.commit()
    return rows
