import asyncio
import json
import re
import typing
from pathlib import Path

import pytest
from sqlalchemy import inspect

from tests.fakes.vast import FakeVast, make_offer
from tuneflow_api.providers.vast.types import OfferQuery, VastError
from tuneflow_api.runs import schemas
from tuneflow_api.runs.errors import ERRORS, describe

ROOT = Path(__file__).resolve().parents[3]
TS = (ROOT / "apps/web/lib/runs-types.ts").read_text()


def ts_fields(name: str) -> set[str]:
    m = re.search(r"export interface " + name + r"(?: extends (\w+))? \{(.*?)\n\}", TS, re.DOTALL)
    assert m, f"{name} missing from runs-types.ts"
    fields = set(re.findall(r"^\s+(\w+)\??:", m.group(2), re.MULTILINE))
    return fields | (ts_fields(m.group(1)) if m.group(1) else set())


@pytest.mark.parametrize(
    "model",
    [schemas.ModelCard, schemas.DatasetOut, schemas.EstimateRequest, schemas.Estimate, schemas.NewRun,
     schemas.RunFailure, schemas.ArtifactOut, schemas.MetricPoint, schemas.RunSummary, schemas.RunDetail,
     schemas.RunEventOut],
    ids=lambda m: m.__name__,
)
def test_ts_mirror_matches_python(model):
    assert ts_fields(model.__name__) == set(model.model_fields)


def test_ts_phase_union_matches():
    py = set(typing.get_args(schemas.RunPhase))
    ts = set(re.findall(r'"(\w+)"', re.search(r"export type RunPhase =(.*?);", TS, re.DOTALL).group(1)))
    assert py == ts
    assert schemas.ACTIVE_PHASES | schemas.FINAL_PHASES == py


def test_every_runner_status_maps_to_a_phase():
    events = json.loads((ROOT / "packages/jobspec/events.schema.json").read_text())
    runner_statuses = set(events["$defs"]["RunStatus"]["enum"])
    assert runner_statuses == set(schemas.STAGE_TO_PHASE)
    assert set(schemas.STAGE_TO_PHASE.values()) <= set(typing.get_args(schemas.RunPhase))


def test_every_runner_failure_code_has_plain_words():
    events = json.loads((ROOT / "packages/jobspec/events.schema.json").read_text())
    assert set(events["$defs"]["FailureCode"]["enum"]) <= set(ERRORS)
    for title, message in ERRORS.values():
        assert title and message.endswith(".")
        assert "CUDA" not in message and "HTTP" not in message


def test_describe_hides_detail_from_members():
    assert describe("out_of_memory", "CUDA OOM").detail is None
    assert describe("out_of_memory", "CUDA OOM", is_admin=True).detail == "CUDA OOM"
    assert describe("gremlins").code == "unknown"


def test_run_tables_exist(app, db):
    names = set(inspect(db.get_bind()).get_table_names())
    assert {"datasets", "runs", "instances", "run_events", "artifacts"} <= names


def test_fake_vast_filters_rents_and_destroys():
    async def go():
        v = FakeVast(offers=[make_offer(1, gpu_ram_gb=24, dph_usd=0.4), make_offer(2, gpu_ram_gb=12, dph_usd=0.2)])
        found = await v.search_offers(OfferQuery(min_gpu_ram_gb=16, max_dph_usd=1.0))
        assert [o.id for o in found] == [1]
        iid = await v.create_instance(1, image="img", env={}, disk_gb=60, label="tuneflow-run_x", onstart="")
        assert (await v.show_instance(iid)).state == "loading"
        await v.destroy_instance(iid)
        await v.destroy_instance(iid)  # idempotent
        assert await v.show_instance(iid) is None
        v.fail_next("create_instance", VastError("insufficient_credit"))
        with pytest.raises(VastError):
            await v.create_instance(1, image="img", env={}, disk_gb=60, label="l", onstart="")

    asyncio.run(go())


def test_catalog_and_first_estimator_rules():
    from tuneflow_api.estimator import rank_offers, training_plan
    from tuneflow_api.estimator.catalog import MODELS, get_model

    assert get_model("llama-3.2-3b") is MODELS[0]
    assert get_model("nope") is None
    small = MODELS[0]
    offers = [make_offer(1, gpu_ram_gb=8, dph_usd=0.1), make_offer(2, dph_usd=0.5), make_offer(3, dph_usd=0.3)]
    assert [o.id for o in rank_offers(offers, small, 100_000, "standard")] == [3, 2]
    assert training_plan(small, 500, 100_000, "quick").epochs == 1


def test_spent_this_month_counts_only_this_month(db):
    from datetime import UTC, datetime

    from tuneflow_api.models import Run, User
    from tuneflow_api.runs.budget import remaining_budget_usd, spent_this_month

    u = User(email="a@x.io", name="A", password_hash="x", role="member", monthly_budget_usd=10)
    db.add(u)
    db.commit()
    now = datetime(2026, 12, 15, tzinfo=UTC)
    for i, (created, spent) in enumerate([(datetime(2026, 12, 2, tzinfo=UTC), 1.5),
                                          (datetime(2026, 11, 30, tzinfo=UTC), 9.0)]):
        db.add(Run(id=f"run_{i}", user_id=u.id, name="r", model_id="m", cost_cap_usd=2,
                   spent_usd=spent, created_at=created))
    db.commit()
    assert spent_this_month(db, u.id, now) == 1.5
    assert remaining_budget_usd(db, u, now) == 8.5
