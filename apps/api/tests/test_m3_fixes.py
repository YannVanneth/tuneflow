"""M3 review fix pass: money and safety around rented GPUs (one section per finding)."""

import pytest

from tests.helpers_runs import chat_line, connect_hf, connect_vast, setup_admin, upload
from tuneflow_api.routers.runs import get_enqueue


@pytest.fixture()
def enqueued(app):
    jobs: list[tuple[str, str]] = []

    async def fake_enqueue(function: str, run_id: str) -> None:
        jobs.append((function, run_id))

    app.dependency_overrides[get_enqueue] = lambda: fake_enqueue
    yield jobs
    app.dependency_overrides.clear()


def new_run(client, **kw):
    ds = upload(client, chat_line() + "\n").json()["id"]
    body = {"name": "Bot", "dataset_id": ds, "model_id": "llama-3.2-3b", "effort": "quick", "max_spend_usd": 2.0}
    body.update(kw)
    return client.post("/api/runs", json=body)


# --- #1 a run with nowhere to save is refused ------------------------------------------------------


def test_run_without_a_destination_is_refused(client, enqueued):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    r = new_run(client)
    assert r.status_code == 400
    assert r.json()["detail"] == "Choose where to save your trained AI before starting."
    assert enqueued == []


def test_hugging_face_destination_without_token_is_refused(client, enqueued):
    setup_admin(client)
    connect_vast(client)
    r = new_run(client, hf_repo="team/bot")
    assert r.status_code == 400
    assert r.json()["detail"] == ("Saving to Hugging Face is not set up yet. Ask your admin to connect it in "
                                  "Settings.")
    assert enqueued == []


# --- #14 machine labels carry this install's id; the sweep touches only its own ---------------------


def _lc_env(app, data_dir):
    from tests.helpers_runs import make_dataset, make_user

    db = app.state.session_factory()
    user = make_user(db)
    ds = make_dataset(db, user, data_dir)
    return db, user, ds


def test_install_id_is_short_stable_and_secret_derived():
    from tuneflow_api.core.instance_key import install_id

    a = install_id("key-one")
    assert len(a) == 8 and int(a, 16) >= 0
    assert a == install_id("key-one") and a != install_id("key-two")


def test_rented_machine_label_names_the_install(app, data_dir):
    import asyncio

    from fastapi.testclient import TestClient

    from tests.fakes.vast import FakeVast, make_offer
    from tests.helpers_runs import make_run
    from tuneflow_api.core.instance_key import install_id
    from tuneflow_api.runs import lifecycle

    with TestClient(app):
        db, user, ds = _lc_env(app, data_dir)
        make_run(db, user, ds, hf_repo="team/bot")
        vast = FakeVast(offers=[make_offer(1)])
        asyncio.run(lifecycle.start_run(db, vast, "run_test", public_url="https://tf.example.com", image="img",
                                        hmac_key="k", team_cap_usd=5.0, hf_token="hf"))
        assert vast.created[0]["label"] == f"tuneflow-{install_id('k')}-run_test"
        db.close()


def test_orphan_sweep_only_touches_this_installs_machines(app, data_dir):
    import asyncio
    from datetime import UTC, datetime

    from fastapi.testclient import TestClient

    from tests.fakes.vast import FakeVast
    from tests.helpers_runs import make_booted_run
    from tuneflow_api.runs import lifecycle

    with TestClient(app):
        db, user, ds = _lc_env(app, data_dir)
        vast = FakeVast()
        done, done_iid = make_booted_run(db, user, ds, vast, run_id="run_done", status="failed")  # old label form
        done.finished_at = datetime.now(UTC)
        db.commit()
        mine = vast.add_stray("tuneflow-aaaa1111-run_unknown")
        other_install = vast.add_stray("tuneflow-bbbb2222-run_theirs")
        other_old_form = vast.add_stray("tuneflow-run_theirs")  # old form, but no such run here
        asyncio.run(lifecycle.orphan_sweep(db, vast, install_id="aaaa1111"))
        assert {done_iid, mine} <= set(vast.destroyed)
        assert set(vast.live_ids) == {other_install, other_old_form}
        db.close()


# --- #2 a lost reply to "rent this machine" never leads to a second machine ------------------------


@pytest.fixture()
def lc(app, data_dir):
    from fastapi.testclient import TestClient

    with TestClient(app):
        db, user, ds = _lc_env(app, data_dir)
        yield db, user, ds
        db.close()


def _start(db, vast, run_id="run_test"):
    import asyncio

    from tuneflow_api.models import Run
    from tuneflow_api.runs import lifecycle

    asyncio.run(lifecycle.start_run(db, vast, run_id, public_url="https://tf.example.com", image="img",
                                    hmac_key="k", team_cap_usd=5.0, hf_token="hf"))
    db.expire_all()
    return db.get(Run, run_id)


def _instances(db, run_id="run_test"):
    from tuneflow_api.models import Instance

    db.expire_all()
    return db.query(Instance).filter_by(run_id=run_id).all()


@pytest.mark.parametrize("code", ["unavailable", "unknown"])
def test_lost_create_reply_adopts_the_machine_instead_of_renting_another(lc, code):
    from tests.fakes.vast import FakeVast, make_offer
    from tests.helpers_runs import make_run
    from tuneflow_api.providers.vast.types import VastError

    db, user, ds = lc
    make_run(db, user, ds, hf_repo="team/bot")
    vast = FakeVast(offers=[make_offer(1, dph_usd=0.3), make_offer(2, dph_usd=0.4)])
    vast.lose_next_create_reply(VastError(code, "PUT /asks/1/: ReadTimeout"))
    run = _start(db, vast)
    [made] = vast.created
    assert len(vast.created) == 1  # no second machine rented
    assert run.status == "booting" and run.dph_usd == 0.3
    [inst] = _instances(db)
    assert inst.vast_id == made["id"] and inst.status == "running"
    assert vast.live_ids == [made["id"]]


def test_lost_create_reply_destroys_extra_machines_with_the_runs_label(lc):
    from tests.fakes.vast import FakeVast, make_offer
    from tests.helpers_runs import make_run
    from tuneflow_api.core.instance_key import install_id
    from tuneflow_api.providers.vast.types import VastError

    db, user, ds = lc
    make_run(db, user, ds, hf_repo="team/bot")
    vast = FakeVast(offers=[make_offer(1)])
    early = vast.add_stray(f"tuneflow-{install_id('k')}-run_test")  # from an earlier lost reply
    vast.lose_next_create_reply(VastError("unavailable", "502"))
    run = _start(db, vast)
    assert run.status == "booting"
    assert len(vast.live_ids) == 1 and len(vast.destroyed) == 1
    [inst] = _instances(db)
    assert inst.vast_id == vast.live_ids[0] and early in vast.live_ids + vast.destroyed


def test_orphan_sweep_does_not_fail_a_run_that_still_has_its_machine(lc):
    import asyncio

    from tests.fakes.vast import FakeVast
    from tests.helpers_runs import make_booted_run
    from tuneflow_api.models import Run
    from tuneflow_api.runs import lifecycle

    db, user, ds = lc
    vast = FakeVast()
    _, iid = make_booted_run(db, user, ds, vast)
    stray = vast.add_stray("tuneflow-aaaa1111-run_test")  # a late copy from a lost create reply
    asyncio.run(lifecycle.orphan_sweep(db, vast, install_id="aaaa1111"))
    db.expire_all()
    assert stray in vast.destroyed and vast.live_ids == [iid]
    assert db.get(Run, "run_test").status == "training"


def test_lost_create_reply_and_vast_unreachable_stops_instead_of_renting_again(lc):
    from tests.fakes.vast import FakeVast, make_offer
    from tests.helpers_runs import make_run
    from tuneflow_api.providers.vast.types import VastError

    db, user, ds = lc
    make_run(db, user, ds, hf_repo="team/bot")
    vast = FakeVast(offers=[make_offer(1), make_offer(2)])
    vast.lose_next_create_reply(VastError("unavailable", "timeout"))
    vast.fail_next("list_instances", VastError("unavailable", "timeout"))
    run = _start(db, vast)
    assert len(vast.created) == 1
    assert run.status == "failed"


# --- #3 the Vast.ai key cannot go away under a rented GPU; without it the watchdog still acts ------


GPU_STILL_RENTED = "Stop the running trainings first: a GPU is still rented."


def _rent_one(app, data_dir, *, status="training", **kw):
    from tests.fakes.vast import FakeVast
    from tests.helpers_runs import make_booted_run, make_dataset
    from tuneflow_api.models import User

    db = app.state.session_factory()
    user = db.query(User).first()
    ds = make_dataset(db, user, data_dir)
    vast = FakeVast()
    _, iid = make_booted_run(db, user, ds, vast, status=status, **kw)
    db.close()
    return vast, iid


def test_vast_key_cannot_be_replaced_while_a_gpu_is_rented(client, app, data_dir):
    setup_admin(client)
    connect_vast(client)
    _rent_one(app, data_dir)
    r = client.put("/api/settings/vast", json={"api_key": "another-key"})
    assert r.status_code == 400 and r.json()["detail"] == GPU_STILL_RENTED
    # Saving with the key left blank keeps it, so that is fine.
    assert client.put("/api/settings/vast", json={"api_key": ""}).status_code == 200
    assert client.put("/api/settings/vast", json={}).status_code == 200


def test_vast_key_can_be_replaced_once_every_gpu_is_destroyed(client, app, data_dir):
    from tuneflow_api.models import Instance

    setup_admin(client)
    connect_vast(client)
    _rent_one(app, data_dir, status="ready")
    db = app.state.session_factory()
    for inst in db.query(Instance).all():
        inst.status = "destroyed"
    db.commit()
    db.close()
    assert client.put("/api/settings/vast", json={"api_key": "another-key"}).status_code == 200


def _worker_ctx(app):
    made: list[str] = []
    return {"session_factory": app.state.session_factory, "keys": app.state.keys,
            "vast_factory": lambda key: made.append(key)}, made


def test_watchdog_without_vast_key_still_stops_runs_and_keeps_trying(app, data_dir, caplog):
    import asyncio
    import logging
    from datetime import UTC, datetime, timedelta

    from fastapi.testclient import TestClient

    from tests.helpers_runs import make_user
    from tuneflow_api import worker
    from tuneflow_api.models import Instance, Run

    with TestClient(app):
        db = app.state.session_factory()
        make_user(db)
        db.close()
        now = datetime.now(UTC)
        # Over its cap: $1.20/h for 65 minutes against a $1.00 cap.
        _rent_one(app, data_dir, dph=1.2, cap=1.0, started_at=now - timedelta(minutes=65), last_heartbeat_at=now)
        ctx, made = _worker_ctx(app)
        with caplog.at_level(logging.ERROR, logger="tuneflow_api.runs.lifecycle"):
            asyncio.run(worker.watchdog(ctx))
            asyncio.run(worker.watchdog(ctx))  # every tick tries again
        db = app.state.session_factory()
        run = db.get(Run, "run_test")
        assert run.status == "failed" and run.failure_code == "over_run_cap"
        # The machine could not be destroyed without a key: it stays on the books so teardown is retried.
        assert db.query(Instance).one().status == "running"
        db.close()
        assert made == []
        assert sum("STILL RENTED" in r.getMessage() for r in caplog.records) >= 2


def test_cancel_without_vast_key_still_stops_the_run(app, data_dir):
    import asyncio

    from fastapi.testclient import TestClient

    from tests.helpers_runs import make_user
    from tuneflow_api import worker
    from tuneflow_api.models import Run

    with TestClient(app):
        db = app.state.session_factory()
        make_user(db)
        db.close()
        _rent_one(app, data_dir)
        db = app.state.session_factory()
        db.get(Run, "run_test").cancel_requested = True
        db.commit()
        db.close()
        ctx, _ = _worker_ctx(app)
        asyncio.run(worker.cancel_run(ctx, "run_test"))
        db = app.state.session_factory()
        assert db.get(Run, "run_test").status == "cancelled"
        db.close()


# --- #8 members never see raw tracebacks in the technical log -------------------------------------


def _member_run_with_events(client, app, data_dir, events):
    """A run owned by a member, with these (kind, data) events stored. Leaves the member signed in."""
    import json
    from datetime import UTC, datetime

    from tests.helpers_runs import add_member, login, make_dataset, make_run
    from tuneflow_api.models import RunEvent, User

    setup_admin(client)
    add_member(client)
    login(client, "m@example.com")
    db = app.state.session_factory()
    member = db.query(User).filter_by(email="m@example.com").one()
    ds = make_dataset(db, member, data_dir)
    make_run(db, member, ds, status="training")
    for seq, (kind, data) in enumerate(events):
        db.add(RunEvent(run_id="run_test", seq=seq, kind=kind, ts=datetime.now(UTC), data_json=json.dumps(data)))
    db.commit()
    db.close()


TRACEBACK_EVENTS = [
    ("log", {"level": "info", "line": "Loaded the model."}),
    ("log", {"level": "error", "line": "load_and_train failed: CUDA error"}),
    ("log", {"level": "warning", "line": "Traceback (most recent call last):\n  File \"/app/x.py\", line 3"}),
    ("log", {"level": "info", "line": "  File \"/app/train.py\", line 88, in train"}),
    ("failure", {"code": "out_of_memory", "detail": "CUDA OOM"}),
]


def test_members_do_not_see_error_logs_or_tracebacks(client, app, data_dir):
    _member_run_with_events(client, app, data_dir, TRACEBACK_EVENTS)
    events = client.get("/api/runs/run_test/events").json()
    assert [e["seq"] for e in events] == [0, 4]
    assert events[1]["data"] == {"code": "out_of_memory"}


def test_admins_still_see_the_whole_technical_log(client, app, data_dir):
    from tests.helpers_runs import login_admin

    _member_run_with_events(client, app, data_dir, TRACEBACK_EVENTS)
    login_admin(client)
    assert [e["seq"] for e in client.get("/api/runs/run_test/events").json()] == [0, 1, 2, 3, 4]


def test_hidden_events_never_leave_a_member_with_an_empty_page(client, app, data_dir):
    events = [("log", {"level": "error", "line": f"boom {i}"}) for i in range(5)]
    events.append(("log", {"level": "info", "line": "Still going."}))
    _member_run_with_events(client, app, data_dir, events)
    page = client.get("/api/runs/run_test/events", params={"limit": 2}).json()
    assert [e["seq"] for e in page] == [5]


# --- #9 a run never stays "queued" forever --------------------------------------------------------


def test_watchdog_fails_runs_queued_too_long_without_charging(lc):
    import asyncio
    from datetime import UTC, datetime, timedelta

    from tests.fakes.vast import FakeVast
    from tests.helpers_runs import make_run
    from tuneflow_api.models import Run
    from tuneflow_api.runs import lifecycle

    db, user, ds = lc
    now = datetime.now(UTC)
    make_run(db, user, ds, run_id="run_lost", created_at=now - timedelta(minutes=11))
    make_run(db, user, ds, run_id="run_new", created_at=now - timedelta(minutes=5))
    asyncio.run(lifecycle.watchdog(db, FakeVast(), now=now))
    db.expire_all()
    lost = db.get(Run, "run_lost")
    assert lost.status == "failed" and lost.failure_code == "unknown" and lost.finished_at is not None
    assert lost.spent_usd == 0
    assert db.get(Run, "run_new").status == "queued"


def test_start_job_that_crashes_before_renting_fails_the_run(app, data_dir, monkeypatch):
    import asyncio

    from fastapi.testclient import TestClient

    from tests.helpers_runs import make_dataset, make_run, make_user
    from tuneflow_api import worker
    from tuneflow_api.models import Run
    from tuneflow_api.settings_service import SettingsService

    with TestClient(app):
        db = app.state.session_factory()
        user = make_user(db)
        make_run(db, user, make_dataset(db, user, data_dir), hf_repo="team/bot")
        SettingsService(db, app.state.keys).set_group("vast", {"api_key": "vk"})
        db.close()

        def boom(_):
            raise RuntimeError("tunnel metrics unreachable")

        monkeypatch.setattr(worker, "resolve_public_url", boom)
        from tests.fakes.vast import FakeVast

        ctx, _ = _worker_ctx(app)
        ctx["vast_factory"] = lambda key: FakeVast()
        asyncio.run(worker.start_run(ctx, "run_test"))
        db = app.state.session_factory()
        run = db.get(Run, "run_test")
        assert run.status == "failed" and run.failure_code == "unknown" and run.spent_usd == 0
        db.close()


# --- (extra) Hugging Face counts as set up only once a saving token is saved -----------------------


def test_huggingface_status_needs_a_saved_token(client):
    setup_admin(client)
    assert client.get("/api/settings/status").json()["huggingface"] is False
    assert client.get("/api/setup/status").json()["status"]["huggingface"] is False
    assert client.put("/api/settings/huggingface", json={"client_id": "abc"}).status_code == 200
    assert client.get("/api/settings/status").json()["huggingface"] is False
    connect_hf(client)
    assert client.get("/api/settings/status").json()["huggingface"] is True


# --- #11 parts the runner skipped reach the run page -----------------------------------------------


def test_run_detail_lists_skipped_parts(client, app, data_dir):
    _member_run_with_events(client, app, data_dir, [
        ("status", {"status": "upload", "message": ""}),
        ("status", {"status": "succeeded", "message": "skipped: merge, export_gguf"}),
    ])
    assert client.get("/api/runs/run_test").json()["skipped"] == ["merge", "export_gguf"]


def test_run_detail_skips_nothing_by_default(client, app, data_dir):
    _member_run_with_events(client, app, data_dir, [("status", {"status": "succeeded", "message": ""})])
    assert client.get("/api/runs/run_test").json()["skipped"] == []


# --- #12 the estimate counts the same free budget as /limits and starting a run --------------------


def test_estimate_holds_back_other_active_runs_like_limits(client, app, data_dir):
    from tests.fakes.vast import FakeVast, make_offer
    from tests.helpers_runs import add_member, login, make_dataset, make_run
    from tuneflow_api.models import User
    from tuneflow_api.routers import estimates

    fake = FakeVast(offers=[make_offer(1, "RTX 4090", 24, 0.40)])
    app.dependency_overrides[estimates.get_vast] = lambda: fake
    try:
        setup_admin(client)
        add_member(client, budget=10.0)
        login(client, "m@example.com")
        db = app.state.session_factory()
        member = db.query(User).filter_by(email="m@example.com").one()
        ds = make_dataset(db, member, data_dir)
        make_run(db, member, ds, run_id="run_active", status="training", cap=3.0)
        db.close()
        free = client.get("/api/runs/limits").json()["remaining_budget_usd"]
        est = client.post("/api/runs/estimate", json={"dataset_id": "ds_test",
                                                      "model_id": "llama-3.2-3b"}).json()
        assert free == 7.0
        assert est["remaining_budget_usd"] == free
        assert est["fits_monthly_budget"] == (est["usd_high"] <= free)
    finally:
        app.dependency_overrides.clear()


# --- #10 uploading a training file never blocks the server, and stops at the size limit ------------


TOO_BIG = "The file is bigger than 200 MB. Upload a smaller file."


def test_upload_over_the_size_limit_is_413_and_leaves_nothing(client, data_dir, monkeypatch):
    from tuneflow_api.routers import datasets

    monkeypatch.setattr(datasets, "MAX_BYTES", 1000)
    monkeypatch.setattr(datasets, "CHUNK", 100)
    setup_admin(client)
    r = upload(client, "\n".join(chat_line(f"q{i}", f"a{i}") for i in range(50)) + "\n")
    assert r.status_code == 413 and r.json()["detail"] == TOO_BIG
    assert list((data_dir / "datasets").glob("*")) == []


def test_upload_parses_the_file_off_the_event_loop(client, monkeypatch):
    import asyncio

    from tuneflow_api.routers import datasets

    seen: list[bool] = []
    real = datasets.check_lines

    def spy(path):
        try:
            asyncio.get_running_loop()
            seen.append(True)  # on the event loop: every other request would wait
        except RuntimeError:
            seen.append(False)
        return real(path)

    monkeypatch.setattr(datasets, "check_lines", spy)
    setup_admin(client)
    assert upload(client, chat_line() + "\n").status_code == 201
    assert seen == [False]


def test_upload_declared_too_big_is_refused_before_reading_it(client, monkeypatch):
    from tuneflow_api.routers import datasets

    monkeypatch.setattr(datasets, "MAX_BYTES", 10)
    monkeypatch.setattr(datasets, "MULTIPART_SLACK", 0)
    setup_admin(client)
    r = client.post("/api/datasets", content=b"x" * 50,
                    headers={"content-type": "multipart/form-data; boundary=zz"})
    assert r.status_code == 413 and r.json()["detail"] == TOO_BIG


# --- #4 the estimate covers the whole run, and counts Khmer text fairly ----------------------------


def test_khmer_text_counts_more_than_english_of_the_same_length():
    from tuneflow_api.estimator import count_tokens

    english = "Hello, how can I help you today? " * 30
    khmer = ("សួស្តី តើខ្ញុំអាចជួយអ្វីបាន? " * 40)[: len(english)]
    assert len(khmer) == len(english)
    assert count_tokens(khmer) > 2 * count_tokens(english)
    assert count_tokens("abcd") == pytest.approx(1.0)
    # Mixed text is counted per kind of character.
    assert count_tokens("abcd" + "កខគ") == pytest.approx(1.0 + 3 / 1.5)


def test_uploaded_khmer_file_counts_more_than_english(client):
    setup_admin(client)
    en_q, en_a = "Hello there, my friend!", "Good morning to you, too."
    km_q = ("សួស្តីមិត្តភក្តិខ្ញុំ" * 3)[: len(en_q)]
    km_a = ("អរុណសួស្តីដល់អ្នកដែរ" * 3)[: len(en_a)]
    english = upload(client, chat_line(en_q, en_a) + "\n").json()
    khmer = upload(client, chat_line(km_q, km_a) + "\n").json()
    assert khmer["n_tokens"] > english["n_tokens"]


def _estimate(db_session, model_id, n_examples=200, n_tokens=100_000, offers=None):
    from tests.fakes.vast import make_offer
    from tests.helpers_runs import make_user
    from tuneflow_api.estimator.catalog import get_model
    from tuneflow_api.estimator.estimate import estimate_run
    from tuneflow_api.models import Dataset

    user = make_user(db_session, budget=100.0)
    ds = Dataset(id="ds_e", user_id=user.id, filename="f.jsonl", path="/x", format="chat",
                 n_examples=n_examples, n_tokens=n_tokens)
    db_session.add(ds)
    db_session.commit()
    offers = offers or [make_offer(1, "A100 SXM4", 80, 1.0, inet_down_mbps=800)]
    return estimate_run(db_session, user, ds, get_model(model_id), "quick", offers, run_cap_usd=50.0)


def test_big_model_estimate_includes_saving_time(db):
    from tests.fakes.vast import make_offer
    from tuneflow_api.estimator import UPLOAD_GB_PER_HOUR, result_gb, run_phases
    from tuneflow_api.estimator.catalog import get_model

    big = get_model("qwen-2.5-14b")
    phases = run_phases(make_offer(1, "A100 SXM4", 80, 1.0), big, n_tokens=100_000, epochs=1.0)
    assert result_gb(big) > 30  # merged copy + GGUF file + adapter
    assert phases.save_hours >= result_gb(big) / UPLOAD_GB_PER_HOUR
    assert phases.boot_hours >= 10 / 60  # pulling the runner image alone
    assert phases.total_hours == pytest.approx(phases.boot_hours + phases.train_hours + phases.check_hours
                                               + phases.export_hours + phases.save_hours)
    est = _estimate(db, "qwen-2.5-14b")
    assert est.hours == pytest.approx(phases.total_hours, abs=0.01)
    assert est.hours > 1.0  # far more than the old "training + 15 minutes"
    saving = [s for s in est.explanations if s.startswith("Saving")]
    assert saving and "GB" in saving[0]


def test_usd_high_has_a_real_margin(db):
    est = _estimate(db, "llama-3.2-3b")
    assert est.usd_high >= est.usd * 1.3


# --- #5 Vast's internet charges are part of the price ----------------------------------------------


def test_vast_client_reads_internet_prices():
    import asyncio

    import httpx
    import respx

    from tuneflow_api.providers.vast.client import VastHttpClient
    from tuneflow_api.providers.vast.types import OfferQuery

    raw = {"id": 7, "gpu_name": "RTX 4090", "num_gpus": 1, "gpu_ram": 24564, "dph_total": 0.4,
           "reliability": 0.99, "inet_down": 800, "cuda_max_good": 12.4, "disk_space": 120, "dlperf": 70,
           "inet_up_cost": 0.02, "inet_down_cost": 0.005}
    with respx.mock:
        respx.post("https://console.vast.ai/api/v0/bundles/").mock(
            return_value=httpx.Response(200, json={"offers": [raw, {**raw, "id": 8, "inet_up_cost": None}]}))
        offers = asyncio.run(VastHttpClient("k").search_offers(OfferQuery(min_gpu_ram_gb=16, max_dph_usd=2)))
    assert offers[0].inet_up_cost_per_gb == pytest.approx(0.02)
    assert offers[0].inet_down_cost_per_gb == pytest.approx(0.005)
    assert offers[1].inet_up_cost_per_gb == 0.0


def test_internet_charges_raise_the_estimate_and_change_the_pick(db):
    from tests.fakes.vast import make_offer
    from tuneflow_api.estimator import rank_offers, transfer_usd
    from tuneflow_api.estimator.catalog import get_model

    mid = get_model("qwen-2.5-7b")
    free_net = make_offer(1, "RTX 4090", 24, 0.40)
    pricey_net = make_offer(2, "RTX 4090", 24, 0.39, inet_up_cost_per_gb=0.10, inet_down_cost_per_gb=0.05)
    assert transfer_usd(free_net, mid) == 0
    assert transfer_usd(pricey_net, mid) > 1.0
    assert [o.id for o in rank_offers([pricey_net, free_net], mid, 100_000, "quick")] == [1, 2]
    est = _estimate(db, "qwen-2.5-7b", offers=[pricey_net])
    assert est.usd == pytest.approx(est.dph_usd * est.hours + transfer_usd(pricey_net, mid), abs=0.02)
    assert any("internet" in s for s in est.explanations)


def test_internet_charges_count_as_spent_once_the_machine_is_rented(lc):
    from tests.fakes.vast import FakeVast, make_offer
    from tests.helpers_runs import make_run
    from tuneflow_api.estimator import transfer_usd
    from tuneflow_api.estimator.catalog import get_model

    db, user, ds = lc
    make_run(db, user, ds, hf_repo="team/bot")
    offer = make_offer(1, dph_usd=0.3, inet_up_cost_per_gb=0.02, inet_down_cost_per_gb=0.01)
    run = _start(db, FakeVast(offers=[offer]))
    assert run.status == "booting"
    assert run.spent_usd == pytest.approx(transfer_usd(offer, get_model("llama-3.2-3b")), abs=0.01)
    assert run.spent_usd > 0


# --- #6 a Hugging Face repo can only be written by the person this app made it for -----------------


HF_MODEL = "https://huggingface.co/api/models/"
NOT_MADE_HERE = "That Hugging Face repository already exists and was not made here. Pick a new name."


@pytest.fixture()
def hf(enqueued):
    import respx

    with respx.mock(assert_all_called=False) as router:
        yield router


def _hf_says(hf, repo, status):
    import httpx

    return hf.get(HF_MODEL + repo).mock(return_value=httpx.Response(status, json={"id": repo}))


def _ready(client):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)


def test_new_hf_repo_is_allowed_and_checked_with_the_saved_token(client, hf):
    route = _hf_says(hf, "team/new-bot", 404)
    _ready(client)
    r = new_run(client, hf_repo="team/new-bot")
    assert r.status_code == 201, r.text
    assert route.calls.last.request.headers["authorization"] == "Bearer hf_test_token"


def test_existing_hf_repo_not_made_here_is_refused(client, hf, enqueued):
    _hf_says(hf, "someone/famous-model", 200)
    _ready(client)
    r = new_run(client, hf_repo="someone/famous-model")
    assert r.status_code == 400 and r.json()["detail"] == NOT_MADE_HERE
    assert enqueued == []


def test_same_person_can_save_to_their_repo_again_but_others_cannot(client, hf):
    from tests.helpers_runs import add_member, login, login_admin

    _ready(client)
    add_member(client, "a@example.com", budget=20.0)
    add_member(client, "b@example.com", budget=20.0)
    login(client, "a@example.com")
    _hf_says(hf, "team/a-bot", 404)
    assert new_run(client, hf_repo="team/a-bot").status_code == 201
    hf.routes.clear()
    _hf_says(hf, "team/a-bot", 200)  # the first run created it
    assert new_run(client, hf_repo="team/a-bot").status_code == 201
    login(client, "b@example.com")
    r = new_run(client, hf_repo="team/a-bot")
    assert r.status_code == 400
    assert r.json()["detail"] == "Someone else here already saves to that Hugging Face repository. Pick a new name."
    login_admin(client)
    assert new_run(client, hf_repo="team/a-bot").status_code == 400


def test_a_name_another_person_claimed_is_refused_even_before_it_exists(client, hf):
    from tests.helpers_runs import add_member, login

    _hf_says(hf, "team/shared", 404)
    _ready(client)
    add_member(client, "a@example.com", budget=20.0)
    assert new_run(client, hf_repo="team/shared").status_code == 201  # admin claims it
    login(client, "a@example.com")
    r = new_run(client, hf_repo="team/shared")
    assert r.status_code == 400 and "Pick a new name" in r.json()["detail"]


def test_hugging_face_unreachable_or_bad_name_is_plain(client, hf):
    import httpx

    hf.get(HF_MODEL + "team/bot").mock(side_effect=httpx.ConnectError("down"))
    _ready(client)
    r = new_run(client, hf_repo="team/bot")
    assert r.status_code == 400 and "Hugging Face could not be reached" in r.json()["detail"]
    r = new_run(client, hf_repo="not a repo name")
    assert r.status_code == 400 and "owner/name" in r.json()["detail"]
