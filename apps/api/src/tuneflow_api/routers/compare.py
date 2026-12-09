"""Read before/after compare answers for a training run and record preference votes."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from tuneflow_api.auth import CurrentUser, DbSession
from tuneflow_api.models import RunCompareRow
from tuneflow_api.routers.runs import get_visible_run

router = APIRouter(prefix="/api/runs", tags=["compare"])

VoteValue = Literal["before", "after", "same"]


class CompareRowOut(BaseModel):
    idx: int
    question: str
    before: str
    after: str
    vote: VoteValue | None = None


class CompareSummaryOut(BaseModel):
    total: int
    voted: int
    after: int
    before: int
    same: int


class CompareOut(BaseModel):
    run_id: str
    run_name: str
    can_vote: bool
    rows: list[CompareRowOut]
    summary: CompareSummaryOut


class VoteIn(BaseModel):
    vote: VoteValue | None


class VoteOut(BaseModel):
    idx: int
    vote: VoteValue | None
    summary: CompareSummaryOut


def _summarize(rows: list[RunCompareRow]) -> CompareSummaryOut:
    after = sum(1 for r in rows if r.vote == "after")
    before = sum(1 for r in rows if r.vote == "before")
    same = sum(1 for r in rows if r.vote == "same")
    return CompareSummaryOut(
        total=len(rows),
        voted=after + before + same,
        after=after,
        before=before,
        same=same,
    )


@router.get("/{run_id}/compare", response_model=CompareOut)
def get_compare(run_id: str, user: CurrentUser, db: DbSession) -> CompareOut:
    run = get_visible_run(db, user, run_id)
    rows = db.scalars(
        select(RunCompareRow).where(RunCompareRow.run_id == run.id).order_by(RunCompareRow.idx)
    ).all()
    return CompareOut(
        run_id=run.id,
        run_name=run.name,
        can_vote=run.user_id == user.id,
        rows=[
            CompareRowOut(idx=r.idx, question=r.question, before=r.before, after=r.after, vote=r.vote)
            for r in rows
        ],
        summary=_summarize(rows),
    )


@router.put("/{run_id}/compare/{idx}/vote", response_model=VoteOut)
def vote_compare(run_id: str, idx: int, body: VoteIn, user: CurrentUser, db: DbSession) -> VoteOut:
    run = get_visible_run(db, user, run_id)
    if run.user_id != user.id:
        raise HTTPException(403, "Only the person who ran this training can vote on its answers.")
    row = db.get(RunCompareRow, (run.id, idx))
    if row is None:
        raise HTTPException(404, "We couldn't find that question.")
    row.vote = body.vote
    db.commit()
    rows = db.scalars(
        select(RunCompareRow).where(RunCompareRow.run_id == run.id).order_by(RunCompareRow.idx)
    ).all()
    return VoteOut(idx=row.idx, vote=row.vote, summary=_summarize(rows))
