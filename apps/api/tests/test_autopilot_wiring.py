"""Autopilot's decision used everywhere: the estimate, run creation, the run's lifecycle and its JobSpec."""

import asyncio
import base64
import json
import re
from pathlib import Path

import httpx
import pytest
import respx

from tests.fakes.vast import FakeVast, make_offer
from tests.helpers_runs import chat_line, connect_hf, connect_vast, setup_admin, upload
from tuneflow_api.autopilot import AdvancedSettings, Decision, rules
from tuneflow_api.autopilot.rules import SENTENCES, say
from tuneflow_api.estimator import training_plan
from tuneflow_api.estimator.catalog import MODELS, get_model
from tuneflow_api.jobspec import JobSpec
from tuneflow_api.models import Run, RunSettings
from tuneflow_api.routers import estimates
from tuneflow_api.routers.runs import get_enqueue
from tuneflow_api.runs import lifecycle
from tuneflow_api.runs.jobspec_compiler import compile_jobspec
from tuneflow_api.runs.schemas import RunChoices

ROOT = Path(__file__).resolve().parents[3]
KM_AUTOPILOT = ROOT / "apps/web/lib/i18n/km-autopilot.ts"
OFFERS = [make_offer(1, "RTX 3090", 24, 0.30), make_offer(2, "RTX 4090", 24, 0.40),
          make_offer(3, "H100 SXM", 80, 2.50, disk_gb=300)]


@pytest.fixture()
def vast(app):
    fake = FakeVast(offers=OFFERS)
    app.dependency_overrides[estimates.get_vast] = lambda: fake
    yield fake
    app.dependency_overrides.pop(estimates.get_vast, None)


@pytest.fixture()
def enqueued(app):
    jobs: list[tuple[str, str]] = []

    async def fake_enqueue(function: str, run_id: str) -> None:
        jobs.append((function, run_id))

    app.dependency_overrides[get_enqueue] = lambda: fake_enqueue
    # Hugging Face: every repository name is still free (hf_repos.py checks it before a run is accepted).
    with respx.mock(assert_all_called=False) as mock:
        mock.get(url__startswith="https://huggingface.co/api/models/").mock(return_value=httpx.Response(404))
        yield mock
    app.dependency_overrides.pop(get_enqueue, None)


def khmer_dataset(client, n: int = 30) -> str:
    lines = [chat_line(f"សំណួរ {i} អំពីផលិតផល", "ចម្លើយដែលវែងបន្តិច " * 20) for i in range(n)]
    r = upload(client, "\n".join(lines) + "\n")
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_estimate_auto_returns_decision(client, vast):
    setup_admin(client)
    ds = khmer_dataset(client)
    r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "auto"})
    assert r.status_code == 200, r.text
    est = r.json()
    d = est["decision"]
    assert d["model_id"] == "qwen-2.5-7b"  # mostly Khmer -> the multilingual model
    assert d["explanations"][0] == say("model_multilingual")
    assert est["gpu_name"] == "RTX 3090"  # cheapest total by default
    assert len(vast.calls) == 1  # one search for the decision and the price

    # A cap the first choice goes over steps down, and the price is the price of the stepped-down decision.
    vast.offers = [make_offer(9, "RTX 3090", 24, 3.0)]  # 7B: up to ~$4.04, 3B: up to ~$2.84
    r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "auto", "max_spend_usd": 3.5})
    small = r.json()
    assert small["decision"]["model_id"] == "llama-3.2-3b"
    assert small["decision"]["stepped_down"] == [say("down_model_small")]
    assert small["usd_high"] <= 3.5 and small["fits_run_cap"] is True
    vast.offers = OFFERS

    # Speed: "fastest" ranks by hours and says why.
    r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "auto", "speed": "fastest"})
    fast = r.json()
    assert fast["gpu_name"] == "H100 SXM"
    assert say("gpu_fastest", n="3") in fast["explanations"]

    # The old shape still prices a fixed model, and the decision keeps it.
    r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "llama-3.2-3b", "effort": "quick"})
    assert r.status_code == 200 and r.json()["decision"]["model_id"] == "llama-3.2-3b"


def test_estimate_refuses_unknown_model_but_not_auto(client, vast):
    setup_admin(client)
    ds = khmer_dataset(client)
    assert client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "gpt-9"}).status_code == 400
    assert client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "auto"}).status_code == 200


def run_settings(app, run_id: str) -> tuple[RunChoices, Decision]:
    db = app.state.session_factory()
    try:
        row = db.get(RunSettings, run_id)
        return RunChoices.model_validate_json(row.choices_json), Decision.model_validate_json(row.decision_json)
    finally:
        db.close()


def new_run(client, ds: str, **kw):
    body = {"name": "Bot", "dataset_id": ds, "model_id": "auto", "max_spend_usd": 5.0, "hf_repo": "team/bot"}
    body.update(kw)
    return client.post("/api/runs", json=body)


def test_run_uses_stored_decision_not_a_new_one(client, app, vast, enqueued, monkeypatch):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    ds = khmer_dataset(client)
    est = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "auto", "max_spend_usd": 5.0,
                                                  "effort": "thorough", "speed": "balanced",
                                                  "gguf_quant": "q8_0", "compare": False}).json()
    r = new_run(client, ds, effort="thorough", speed="balanced", gguf_quant="q8_0", compare=False)
    assert r.status_code == 201, r.text
    run_id = r.json()["id"]
    choices, decision = run_settings(app, run_id)
    assert decision == Decision.model_validate(est["decision"])  # the run is what was priced
    assert choices.speed == "balanced" and choices.gguf_quant == "q8_0" and choices.compare is False
    assert r.json()["model_id"] == decision.model_id != "auto"

    # From now on Autopilot is never asked again: the lifecycle uses the stored decision.
    monkeypatch.setattr(rules, "decide", lambda *a, **k: pytest.fail("decide() called after the run was created"))
    db = app.state.session_factory()
    try:
        asyncio.run(lifecycle.start_run(db, vast, run_id, public_url="https://tf.example.com", image="img",
                                        hmac_key="k", team_cap_usd=50.0, hf_token="hf_x", gguf_quant="q4_k_m"))
        db.expire_all()
        run = db.get(Run, run_id)
        assert run.status == "booting", run.failure_detail
        spec = JobSpec.model_validate_json(base64.b64decode(vast.created[0]["env"]["TF_JOBSPEC_B64"]))
    finally:
        db.close()
    assert spec.model.base == get_model(decision.model_id).hf_id
    assert spec.model.max_seq_len == decision.max_seq_len
    assert spec.train.epochs == decision.epochs and spec.train.lr == decision.learning_rate
    assert spec.method.lora.r == decision.lora_r
    assert spec.post.gguf == ["q8_0"]  # the person's choice beats the team default
    assert spec.post.compare_questions_url is None  # compare turned off
    assert run.gpu_name == est["gpu_name"]  # same offers, same speed -> the machine that was priced


def test_create_without_vast_answer_still_stores_a_decision(client, app, enqueued):
    """POST /api/runs with Vast.ai not answering: the run keeps the un-fitted decision; the worker still refuses
    anything over the cap before renting."""
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    ds = khmer_dataset(client)
    enqueued.route(host="console.vast.ai").mock(side_effect=httpx.ConnectError("down"))
    r = new_run(client, ds)
    assert r.status_code == 201, r.text
    _, decision = run_settings(app, r.json()["id"])
    assert decision.model_id == "qwen-2.5-7b" and decision.stepped_down == []


def test_old_newrun_shape_still_works(client, app, vast, enqueued):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    ds = khmer_dataset(client)
    body = {"name": "Support bot", "dataset_id": ds, "model_id": "llama-3.2-3b", "effort": "quick",
            "max_spend_usd": 2.0, "hf_repo": "team/bot"}
    r = client.post("/api/runs", json=body)
    assert r.status_code == 201, r.text
    assert r.json()["model_id"] == "llama-3.2-3b" and r.json()["effort"] == "quick"
    choices, decision = run_settings(app, r.json()["id"])
    assert choices.advanced == AdvancedSettings() and choices.style == "facts" and choices.speed == "cheapest"
    assert decision.model_id == "llama-3.2-3b" and decision.epochs == 1 and decision.method == "qlora"


def test_jobspec_uses_decision_settings(app, data_dir, db):
    from tests.helpers_runs import make_dataset, make_run, make_user

    user = make_user(db)
    ds = make_dataset(db, user, data_dir)
    run = make_run(db, user, ds)
    model = get_model("llama-3.2-3b")
    d = Decision(model_id=model.id, method="lora", objective="dpo", epochs=2, max_seq_len=4096, lora_r=32,
                 learning_rate=1e-4, batch_size=1, grad_accum=8, explanations=[])
    plan = training_plan(model, ds.n_examples, ds.n_tokens, d)
    qpath = Path(ds.path).parent / f"{ds.id}.questions.jsonl"
    qpath.write_text('{"question": "q"}\n')
    spec = compile_jobspec(run=run, dataset=ds, model=model, plan=plan, public_url="https://tf.example.com",
                           token="t", gguf_quant="q5_k_m", compare=False)
    assert spec.method.type == "lora" and spec.method.objective == "dpo" and spec.model.load_in_4bit is False
    assert spec.method.lora.r == 32 and spec.train.lr == 1e-4 and spec.train.epochs == 2
    assert (spec.train.batch_size, spec.train.grad_accum, spec.model.max_seq_len) == (1, 8, 4096)
    assert spec.post.gguf == ["q5_k_m"] and spec.post.compare_questions_url is None
    on = compile_jobspec(run=run, dataset=ds, model=model, plan=plan, public_url="https://tf.example.com", token="t")
    assert on.post.compare_questions_url is not None  # compare stays on by default when there are questions
    # The old call (an effort, not a decision) is unchanged.
    old = training_plan(model, ds.n_examples, ds.n_tokens, "standard")
    assert (old.method, old.max_seq_len, old.lora_r, old.lr) == ("qlora", 2048, 16, 2e-4)


def test_every_autopilot_sentence_has_khmer():
    km = KM_AUTOPILOT.read_text(encoding="utf-8")
    keys = {json.loads(m) for m in re.findall(r'^\s*("(?:[^"\\]|\\.)*"):', km, re.MULTILINE)}
    missing = [s for s in SENTENCES.values() if s not in keys]
    assert not missing, f"add Khmer for these to {KM_AUTOPILOT.name}: {missing}"
    assert {m.id for m in MODELS} >= {rules.SMALL, rules.BALANCED, rules.SMART}
