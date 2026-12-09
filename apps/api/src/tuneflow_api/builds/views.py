"""DatasetBuild rows -> API shapes. Shared by the sources/build routes and the generation routes."""

import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tuneflow_api.builds.errors import build_message
from tuneflow_api.builds.schemas import BuildOut, ExampleOut, SourceOut
from tuneflow_api.models import BuildChunk, BuildExample, BuildSource, DatasetBuild


def source_out(s: BuildSource) -> SourceOut:
    return SourceOut(
        id=s.id, kind=s.kind, name=s.name, status=s.status, n_pages=s.n_pages, n_chars=s.n_chars, error=s.error
    )


def build_out(db: Session, b: DatasetBuild, *, is_admin: bool) -> BuildOut:
    sources = db.scalars(select(BuildSource).where(BuildSource.build_id == b.id).order_by(BuildSource.created_at)).all()
    live = select(BuildExample).where(BuildExample.build_id == b.id, BuildExample.deleted.is_(False)).subquery()
    n_examples = db.scalar(select(func.count()).select_from(live)) or 0
    n_test = db.scalar(select(func.count()).select_from(live).where(live.c.is_test.is_(True))) or 0
    n_flagged = db.scalar(select(func.count()).select_from(live).where(live.c.issues_json != "[]")) or 0
    n_chunks = db.scalar(select(func.count()).select_from(BuildChunk).where(BuildChunk.build_id == b.id)) or 0
    return BuildOut(
        id=b.id, name=b.name, goal=b.goal, status=b.status, sources=[source_out(s) for s in sources],
        n_chunks=n_chunks, n_examples=n_examples, n_test=n_test, n_flagged=n_flagged,
        target_examples=b.target_examples, progress=b.progress, gen_cost_usd=round(b.gen_cost_usd, 4),
        error=build_message(b.error_code), error_detail=b.error_detail if is_admin else None,
        dataset_id=b.dataset_id, created_at=b.created_at, updated_at=b.updated_at,
    )


def example_out(e: BuildExample, source_name: str | None = None) -> ExampleOut:
    return ExampleOut(
        id=e.id, messages=json.loads(e.messages_json), rating=e.rating, is_test=e.is_test, origin=e.origin,
        issues=json.loads(e.issues_json), source_name=source_name,
    )
