"""Projects on the canvas: saving, checking and starting them through /api/workflows (M5 Task 3)."""

import asyncio
import json

import httpx
import pytest
import respx

from tests.fakes.vast import FakeVast, make_offer
from tests.helpers_runs import (
    add_member,
    chat_line,
    connect_hf,
    connect_vast,
    login,
    login_admin,
    setup_admin,
    upload,
)
from tuneflow_api.models import Run, Workflow, WorkflowRun
from tuneflow_api.routers import estimates
from tuneflow_api.routers.runs import get_enqueue
from tuneflow_api.workflows.registry import NODE_TYPES, TEMPLATES


@pytest.fixture()
def enqueued(app):
    jobs: list[tuple[str, str]] = []

    async def fake_enqueue(function: str, run_id: str) -> None:
        jobs.append((function, run_id))

    app.dependency_overrides[get_enqueue] = lambda: fake_enqueue
    with respx.mock(assert_all_called=False) as hf:  # every Hugging Face repository name is still free
        hf.get(url__startswith="https://huggingface.co/api/models/").mock(return_value=httpx.Response(404))
        yield jobs
    app.dependency_overrides.pop(get_enqueue, None)


@pytest.fixture()
def vast(app):
    fake = FakeVast(offers=[make_offer(1, "RTX 3090", 24, 0.30), make_offer(2, "RTX 4090", 24, 0.40)])
    app.dependency_overrides[estimates.get_vast] = lambda: fake
    yield fake
    app.dependency_overrides.pop(estimates.get_vast, None)


def dataset(client) -> str:
    r = upload(client, "\n".join(chat_line(f"q{i}", f"a{i}") for i in range(20)) + "\n")
    assert r.status_code == 201, r.text
    return r.json()["id"]


def new_project(client, template_id: str = "answer_questions", name: str = "Support bot") -> dict:
    r = client.post("/api/workflows", json={"name": name, "template_id": template_id})
    assert r.status_code == 201, r.text
    return r.json()


def node(graph: dict, type_: str) -> dict:
    return next(n for n in graph["nodes"] if n["type"] == type_)


def ready_graph(graph: dict, ds: str, *, model: str = "llama-3.2-3b", repo: str | None = "team/bot") -> dict:
    """The template graph with a training file, a brain and (when repo) a Hugging Face save step."""
    g = json.loads(json.dumps(graph))
    node(g, "data")["config"]["dataset_id"] = ds
    node(g, "brain")["config"]["model_id"] = model
    if repo:
        last = g["nodes"][-1]["id"]
        g["nodes"].append({"id": "hf", "type": "save_hf", "position": {"x": 2000, "y": 120},
                           "config": {"repo": repo}})
        g["edges"].append({"id": "e-hf", "source": last, "target": "hf"})
    return g


def save(client, wf_id: str, graph: dict):
    return client.put(f"/api/workflows/{wf_id}", json={"graph": graph})


def ready_project(client, ds: str, **kw) -> dict:
    wf = new_project(client)
    r = save(client, wf["id"], ready_graph(wf["graph"], ds, **kw))
    assert r.status_code == 200, r.text
    return r.json()


def check(client, wf_id: str, graph: dict | None = None):
    return client.post(f"/api/workflows/{wf_id}/check", json={"graph": graph} if graph else {})


def start(client, wf_id: str, seen: float):
    return client.post(f"/api/workflows/{wf_id}/start", json={"seen_usd_high": seen})


def admin_ready(client) -> str:
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    return dataset(client)


def count_runs(app) -> int:
    db = app.state.session_factory()
    try:
        return db.query(Run).count()
    finally:
        db.close()


# --- registry and templates ---------------------------------------------------------------------------


def test_node_types_and_templates_need_sign_in(client):
    assert client.get("/api/node-types").status_code == 401
    assert client.get("/api/templates").status_code == 401
    setup_admin(client)
    assert [t["type"] for t in client.get("/api/node-types").json()] == [t.type for t in NODE_TYPES]
    assert [t["id"] for t in client.get("/api/templates").json()] == [t.id for t in TEMPLATES]


def test_new_project_copies_the_template_graph(client):
    setup_admin(client)
    wf = new_project(client, "brand_voice", name="Voice")
    assert wf["id"].startswith("wf_") and wf["name"] == "Voice" and wf["template_id"] == "brand_voice"
    assert wf["graph"] == TEMPLATES[1].graph.model_dump(mode="json")
    assert wf["n_runs"] == 0 and wf["last_run_id"] is None
    assert client.get(f"/api/workflows/{wf['id']}").json() == wf


def test_put_saves_name_and_graph(client):
    setup_admin(client)
    ds = dataset(client)
    wf = new_project(client)
    g = ready_graph(wf["graph"], ds)
    r = client.put(f"/api/workflows/{wf['id']}", json={"name": "Renamed", "graph": g})
    assert r.status_code == 200, r.text
    got = client.get(f"/api/workflows/{wf['id']}").json()
    assert got["name"] == "Renamed" and node(got["graph"], "save_hf")["config"] == {"repo": "team/bot"}


def test_put_rejects_unknown_node_type(client):
    setup_admin(client)
    wf = new_project(client)
    g = json.loads(json.dumps(wf["graph"]))
    g["nodes"][0]["type"] = "run_shell"
    r = save(client, wf["id"], g)
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str) and r.json()["detail"].endswith(".")
    g = json.loads(json.dumps(wf["graph"]))
    node(g, "brain")["config"]["shell"] = "rm -rf /"
    r = save(client, wf["id"], g)
    assert r.status_code == 422 and "shell" not in r.json()["detail"]
    assert client.get(f"/api/workflows/{wf['id']}").json()["graph"] == wf["graph"]  # nothing stored


def test_member_sees_only_own_projects(client):
    setup_admin(client)
    add_member(client, "a@example.com")
    add_member(client, "b@example.com")
    admins = new_project(client, name="Admin's")
    login(client, "a@example.com")
    a = new_project(client, name="A's")
    login(client, "b@example.com")
    b = new_project(client, name="B's")
    assert [w["id"] for w in client.get("/api/workflows").json()] == [b["id"]]
    for method, path, body in [("GET", "", None), ("PUT", "", {"name": "mine"}), ("DELETE", "", None),
                               ("POST", "/check", {}), ("POST", "/start", {"seen_usd_high": 1})]:
        r = client.request(method, f"/api/workflows/{a['id']}{path}", json=body)
        assert r.status_code == 404, (method, path, r.text)
    login_admin(client)
    assert [w["id"] for w in client.get("/api/workflows").json()] == [b["id"], a["id"], admins["id"]]


# --- check ------------------------------------------------------------------------------------------------


def test_check_prices_a_ready_project(client, vast):
    ds = admin_ready(client)
    wf = ready_project(client, ds)
    r = check(client, wf["id"])
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["problems"] == [] and res["can_start"] is True
    assert res["estimate"]["usd_high"] > 0 and res["estimate"]["gpu_name"] in {"RTX 3090", "RTX 4090"}
    compute = node(wf["graph"], "compute")["id"]
    assert res["nodes"][compute]["explanations"] == res["estimate"]["explanations"]
    assert res["nodes"][node(wf["graph"], "brain")["id"]]["summary"] == "Small & cheap"
    assert vast.created == []  # only looked


def test_check_an_unsaved_graph(client, vast):
    ds = admin_ready(client)
    wf = new_project(client)
    r = check(client, wf["id"], ready_graph(wf["graph"], ds))
    assert r.status_code == 200 and r.json()["can_start"] is True
    assert check(client, wf["id"]).json()["can_start"] is False  # the stored one still has no training file


def test_check_reports_missing_step_with_add_fix(client, vast):
    ds = admin_ready(client)
    wf = new_project(client)
    g = ready_graph(wf["graph"], ds)
    gone = node(g, "compute")["id"]
    g["nodes"] = [n for n in g["nodes"] if n["id"] != gone]
    g["edges"] = [e for e in g["edges"] if gone not in (e["source"], e["target"])]
    res = check(client, wf["id"], g).json()
    missing = [p for p in res["problems"] if p["code"] == "missing_step"]
    assert len(missing) == 1 and missing[0]["fix"]["add_node"] == "compute"
    assert res["can_start"] is False and res["estimate"] is None


def test_check_asks_where_to_save(client, vast):
    ds = admin_ready(client)
    wf = ready_project(client, ds, repo=None)  # the template only makes a laptop file, saved nowhere
    res = check(client, wf["id"]).json()
    p = next(p for p in res["problems"] if p["code"] == "missing_step")
    assert p["fix"]["add_node"] == "save_hf" and res["can_start"] is False


def test_check_over_budget_offers_fix(client, vast):
    ds = admin_ready(client)
    wf = new_project(client)
    g = ready_graph(wf["graph"], ds, model="qwen-2.5-14b")
    node(g, "compute")["config"]["max_spend_usd"] = 0.5
    res = check(client, wf["id"], g).json()
    over = [p for p in res["problems"] if p["code"] == "over_budget"]
    assert len(over) == 1, res["problems"]
    # The person picked the big brain: never swapped silently, offered as a fix on that step.
    assert over[0]["node_id"] == node(g, "brain")["id"]
    assert over[0]["fix"]["set_config"] == {"model_id": "llama-3.2-3b"}
    assert "$0.50" in over[0]["message"] and res["can_start"] is False and res["estimate"] is not None

    # The smallest brain already: offer a quicker training on the "Teach" step.
    node(g, "brain")["config"]["model_id"] = "llama-3.2-3b"
    vast.offers = [make_offer(3, "RTX 4090", 24, 2.0)]  # only a pricey machine is free right now
    res = check(client, wf["id"], g).json()
    over = [p for p in res["problems"] if p["code"] == "over_budget"]
    assert len(over) == 1 and over[0]["node_id"] == node(g, "teach")["id"], res
    assert over[0]["fix"]["set_config"] == {"effort": "quick"}

    # Quick already: offer to let it spend a little more, within the team limit.
    node(g, "teach")["config"]["effort"] = "quick"
    res = check(client, wf["id"], g).json()
    over = [p for p in res["problems"] if p["code"] == "over_budget"]
    assert len(over) == 1 and over[0]["node_id"] == node(g, "compute")["id"], res
    need = over[0]["fix"]["set_config"]["max_spend_usd"]
    assert res["estimate"]["usd_high"] <= need <= 5 and need % 0.5 == 0
    node(g, "compute")["config"]["max_spend_usd"] = need
    assert check(client, wf["id"], g).json()["can_start"] is True


def test_check_without_vast_says_not_ready(client):
    setup_admin(client)
    connect_hf(client)
    ds = dataset(client)
    wf = ready_project(client, ds)
    res = check(client, wf["id"]).json()
    assert [(p["code"], p["message"]) for p in res["problems"]] == [
        ("not_ready", "Connect Vast.ai in Settings to see prices.")]
    assert res["estimate"] is None and res["can_start"] is False


# --- untrusted input (Review Focus 3) --------------------------------------------------------------------


def test_graph_validation_rejects_untrusted_input(client, vast, enqueued):
    setup_admin(client)
    connect_vast(client)
    ds = dataset(client)
    wf = new_project(client)
    base = ready_graph(wf["graph"], ds)

    def variant(change) -> dict:
        g = json.loads(json.dumps(base))
        change(g)
        return g

    refused = {
        "unknown type": variant(lambda g: g["nodes"][0].update(type="shell")),
        "extra key": variant(lambda g: node(g, "teach")["config"].update(cmd="x")),
        "number as text": variant(lambda g: node(g, "teach")["config"].update(epochs="lots")),
        "text as toggle": variant(lambda g: node(g, "check")["config"].update(compare="yes")),
        "object value": variant(lambda g: node(g, "brain")["config"].update(model_id={"a": 1})),
        "1,000 nodes": variant(lambda g: g["nodes"].extend(
            {"id": f"x{i}", "type": "check", "position": {"x": 0, "y": 0}, "config": {}} for i in range(1000))),
        "edge to nowhere": variant(lambda g: g["edges"].append({"id": "e", "source": "n1", "target": "ghost"})),
    }
    for name, g in refused.items():
        for r in (save(client, wf["id"], g), check(client, wf["id"], g)):
            assert r.status_code == 422, (name, r.status_code, r.text)
            assert isinstance(r.json()["detail"], str) and r.json()["detail"].endswith("."), name
    nan = json.dumps({"graph": base}).replace('"x": 0.0', '"x": NaN', 1)
    assert "NaN" in nan
    r = client.put(f"/api/workflows/{wf['id']}", content=nan, headers={"content-type": "application/json"})
    assert r.status_code == 422, r.text

    # Values the canvas can show on the step: a plain problem, never a 500, and Start refuses.
    problems = {
        "hf without token": (variant(lambda g: None), "not_ready", "hf"),
        "over team limit": (variant(lambda g: node(g, "compute")["config"].update(max_spend_usd=500)),
                            "bad_value", node(base, "compute")["id"]),
        "not an option": (variant(lambda g: node(g, "teach")["config"].update(effort="extreme")),
                          "bad_value", node(base, "teach")["id"]),
        "unknown dataset": (variant(lambda g: node(g, "data")["config"].update(dataset_id="ds_nope")),
                            "bad_value", node(base, "data")["id"]),
    }
    for name, (g, code, node_id) in problems.items():
        assert save(client, wf["id"], g).status_code == 200, name
        res = check(client, wf["id"]).json()
        assert (code, node_id) in {(p["code"], p["node_id"]) for p in res["problems"]}, (name, res["problems"])
        assert res["can_start"] is False
        r = start(client, wf["id"], 100)
        assert r.status_code == 409, (name, r.text)
        assert isinstance(r.json()["detail"], str) and r.json()["detail"].endswith(".")
    hf = next(p for p in check(client, wf["id"], base).json()["problems"] if p["code"] == "not_ready")
    assert hf["message"] == "Ask your admin to add a Hugging Face token in Settings."
    assert enqueued == [] and count_runs(client.app) == 0 and vast.created == []


def test_cannot_use_another_members_dataset(client, vast, enqueued):
    admin_ds = admin_ready(client)
    add_member(client)
    login(client, "m@example.com")
    wf = ready_project(client, admin_ds)
    res = check(client, wf["id"]).json()
    p = next(p for p in res["problems"] if p["node_id"] == node(wf["graph"], "data")["id"])
    assert p["code"] == "bad_value" and p["field"] == "dataset_id" and admin_ds not in p["message"]
    assert res["estimate"] is None and res["can_start"] is False
    assert vast.calls == []  # nothing priced for someone else's file
    assert start(client, wf["id"], 100).status_code == 409
    assert enqueued == [] and count_runs(client.app) == 0


def test_preference_style_needs_pairs(client, vast):
    ds = admin_ready(client)
    wf = new_project(client)
    g = ready_graph(wf["graph"], ds)
    node(g, "teach")["config"]["style"] = "preference"
    p = next(p for p in check(client, wf["id"], g).json()["problems"] if p["node_id"] == node(g, "teach")["id"])
    assert p["code"] == "bad_value" and p["fix"]["set_config"] == {"style": "facts"}


# --- start ------------------------------------------------------------------------------------------------


def test_start_creates_a_run_with_a_snapshot(client, vast, enqueued):
    ds = admin_ready(client)
    wf = ready_project(client, ds)
    node_compute = node(wf["graph"], "compute")
    g = json.loads(json.dumps(wf["graph"]))
    node(g, "compute")["config"]["max_spend_usd"] = 3
    assert save(client, wf["id"], g).status_code == 200
    est = check(client, wf["id"]).json()["estimate"]
    r = start(client, wf["id"], est["usd_high"])
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["name"] == "Support bot" and run["status"] == "queued" and run["cost_cap_usd"] == 3
    assert enqueued == [("start_run", run["id"])]
    got = client.get(f"/api/workflows/{wf['id']}").json()
    assert got["n_runs"] == 1 and got["last_run_id"] == run["id"]
    db = client.app.state.session_factory()
    snap = db.get(WorkflowRun, run["id"])
    assert snap.workflow_id == wf["id"] and json.loads(snap.graph_json) == g
    assert db.get(Run, run["id"]).hf_repo == "team/bot"
    db.close()
    assert node_compute["id"] == node(g, "compute")["id"]


def test_start_cap_is_team_limit_when_auto(client, vast, enqueued):
    ds = admin_ready(client)
    wf = ready_project(client, ds)
    est = check(client, wf["id"]).json()["estimate"]
    run = start(client, wf["id"], est["usd_high"]).json()
    assert run["cost_cap_usd"] == client.get("/api/runs/limits").json()["run_max_spend_usd"]


def test_start_refuses_when_price_rose(client, vast, enqueued):
    ds = admin_ready(client)
    wf = ready_project(client, ds)
    seen = check(client, wf["id"]).json()["estimate"]["usd_high"]
    vast.offers = [make_offer(7, "RTX 4090", 24, 0.95)]
    r = start(client, wf["id"], seen)
    assert r.status_code == 409
    msg = r.json()["detail"]
    assert msg.startswith("The price went up to $") and msg.endswith("Check it and press Start again.")
    assert enqueued == [] and count_runs(client.app) == 0
    # A rise within 5% is fine.
    new_high = check(client, wf["id"]).json()["estimate"]["usd_high"]
    assert start(client, wf["id"], round(new_high / 1.04, 2)).status_code == 201


def test_double_start_creates_one_run(client, vast, enqueued):
    ds = admin_ready(client)
    wf = ready_project(client, ds)
    seen = check(client, wf["id"]).json()["estimate"]["usd_high"]
    first = start(client, wf["id"], seen)
    second = start(client, wf["id"], seen)
    assert first.status_code == 201 and second.status_code == 201, second.text
    assert first.json()["id"] == second.json()["id"]
    assert len(enqueued) == 1 and count_runs(client.app) == 1 and vast.created == []


def test_double_start_at_the_same_moment_creates_one_run(client, vast, enqueued):
    """Two tabs pressing Start together: the second waits for the first, then gets the same run."""
    ds = admin_ready(client)
    wf = ready_project(client, ds)
    seen = check(client, wf["id"]).json()["estimate"]["usd_high"]
    search = vast.search_offers

    async def slow_search(query):  # Vast.ai takes a moment to answer: both requests are in flight together
        await asyncio.sleep(0.05)
        return await search(query)

    vast.search_offers = slow_search

    async def both():
        transport = httpx.ASGITransport(app=client.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver",
                                     cookies=dict(client.cookies.items())) as ac:
            return await asyncio.gather(*(ac.post(f"/api/workflows/{wf['id']}/start",
                                                  json={"seen_usd_high": seen}) for _ in range(2)))

    a, b = asyncio.run(both())
    assert a.status_code == 201 and b.status_code == 201, (a.text, b.text)
    assert a.json()["id"] == b.json()["id"] and len(enqueued) == 1 and count_runs(client.app) == 1


def test_start_again_after_editing_is_a_new_run(client, vast, enqueued):
    ds = admin_ready(client)
    wf = ready_project(client, ds)
    seen = check(client, wf["id"]).json()["estimate"]["usd_high"]
    first = start(client, wf["id"], seen).json()
    g = json.loads(json.dumps(wf["graph"]))
    node(g, "teach")["config"]["effort"] = "quick"
    assert save(client, wf["id"], g).status_code == 200
    seen = check(client, wf["id"]).json()["estimate"]["usd_high"]
    second = start(client, wf["id"], seen).json()
    assert second["id"] != first["id"] and len(enqueued) == 2


def test_start_refusal_from_run_rules_is_plain(client, vast, enqueued):
    """create_run_for's own rules still apply (here: the monthly budget is used up)."""
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    add_member(client, budget=0)
    login(client, "m@example.com")
    ds = dataset(client)
    wf = ready_project(client, ds)
    res = check(client, wf["id"]).json()
    assert any(p["code"] == "over_budget" for p in res["problems"]), res["problems"]
    r = start(client, wf["id"], 1)
    assert r.status_code == 409 and r.json()["detail"].endswith(".")
    assert enqueued == []


def test_delete_project_keeps_runs(client, vast, enqueued):
    ds = admin_ready(client)
    wf = ready_project(client, ds)
    seen = check(client, wf["id"]).json()["estimate"]["usd_high"]
    run = start(client, wf["id"], seen).json()
    assert client.delete(f"/api/workflows/{wf['id']}").status_code == 204
    assert client.get(f"/api/workflows/{wf['id']}").status_code == 404
    assert client.get(f"/api/runs/{run['id']}").status_code == 200
    db = client.app.state.session_factory()
    assert db.get(Workflow, wf["id"]) is None and db.get(WorkflowRun, run["id"]) is not None
    db.close()


def test_start_stores_the_decision_the_check_showed(client, vast, enqueued):
    """Start prices with the same offers as the check, so the stored decision is the fitted one the person saw
    (a tight limit makes Autopilot step down; without the offers it would store the un-fitted decision)."""
    from tuneflow_api.autopilot import Decision
    from tuneflow_api.models import RunSettings

    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    lines = [chat_line(f"សំណួរ {i} អំពីផលិតផល", "ចម្លើយដែលវែងបន្តិច " * 20) for i in range(30)]
    ds = upload(client, "\n".join(lines) + "\n").json()["id"]  # Khmer: Autopilot first picks a bigger brain
    wf = ready_project(client, ds, model="auto")
    g = json.loads(json.dumps(wf["graph"]))
    node(g, "compute")["config"]["max_spend_usd"] = 3
    vast.offers = [make_offer(3, "RTX 4090", 24, 2.5)]
    assert save(client, wf["id"], g).status_code == 200
    res = check(client, wf["id"]).json()
    assert res["can_start"] is True, res["problems"]
    shown = Decision.model_validate(res["estimate"]["decision"])
    assert shown.stepped_down and shown.model_id == "llama-3.2-3b"  # the bigger brain did not fit the limit
    r = start(client, wf["id"], res["estimate"]["usd_high"])
    assert r.status_code == 201, r.text
    db = client.app.state.session_factory()
    try:
        stored = Decision.model_validate_json(db.get(RunSettings, r.json()["id"]).decision_json)
    finally:
        db.close()
    assert stored == shown and r.json()["model_id"] == shown.model_id


def test_run_page_knows_its_project_and_decision(client, vast, enqueued):
    ds = admin_ready(client)
    wf = ready_project(client, ds)
    res = check(client, wf["id"]).json()
    run = start(client, wf["id"], res["estimate"]["usd_high"]).json()
    got = client.get(f"/api/runs/{run['id']}").json()
    assert got["project_id"] == wf["id"] and got["project_name"] == "Support bot"
    assert got["decision"] == res["estimate"]["decision"]
    # A deleted project: the training stays, it just no longer links anywhere.
    assert client.delete(f"/api/workflows/{wf['id']}").status_code == 204
    got = client.get(f"/api/runs/{run['id']}").json()
    assert got["project_id"] is None and got["project_name"] is None and got["decision"] is not None
    # A training from the simple form has no project, but still has Autopilot's decision.
    r = client.post("/api/runs", json={"name": "Bot", "dataset_id": ds, "model_id": "auto", "max_spend_usd": 5.0,
                                       "hf_repo": "team/bot2"})
    assert r.status_code == 201, r.text
    assert r.json()["project_id"] is None and r.json()["decision"]["model_id"] != "auto"
