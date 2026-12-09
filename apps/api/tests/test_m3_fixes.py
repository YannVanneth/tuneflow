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
