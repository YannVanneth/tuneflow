"""Test questions made with the examples turn on the before/after compare, served to the runner with the run's
data token."""

import base64
import json
from pathlib import Path

from tests.test_runner_callbacks import boot, data_token, enqueued, queued_run, token  # noqa: F401 (fixtures)
from tuneflow_api.models import Dataset, Run
from tuneflow_api.runs import lifecycle


def _questions_path(app, run_id) -> Path:
    db = app.state.session_factory()
    run = db.get(Run, run_id)
    ds = db.get(Dataset, run.dataset_id)
    db.close()
    return Path(ds.path).parent / f"{ds.id}.questions.jsonl"


def _spec(vast) -> dict:
    [created] = vast.created
    return json.loads(base64.b64decode(created["env"]["TF_JOBSPEC_B64"]))


def test_no_questions_file_means_no_compare(client, app, queued_run):  # noqa: F811
    spec = _spec(boot(app, queued_run))
    assert spec["post"]["compare_questions_url"] is None


def test_questions_file_turns_on_compare(client, app, queued_run):  # noqa: F811
    rid = queued_run
    path = _questions_path(app, rid)
    path.write_text(json.dumps({"question": "When does the shop open?"}) + "\n")
    spec = _spec(boot(app, rid))
    url = spec["post"]["compare_questions_url"]
    assert url == f"https://tf.example.com/api/runner/runs/{rid}/data/questions?token={data_token(app, rid)}"

    r = client.get(f"/api/runner/runs/{rid}/data/questions", params={"token": data_token(app, rid)})
    assert r.status_code == 200 and json.loads(r.text.splitlines()[0]) == {"question": "When does the shop open?"}
    # Only the data token works, and only while the run is active.
    assert client.get(f"/api/runner/runs/{rid}/data/questions", params={"token": token(app, rid)}).status_code == 401
    assert client.get(f"/api/runner/runs/{rid}/data/questions").status_code == 401
    db = app.state.session_factory()
    lifecycle.finalize(db, db.get(Run, rid), "ready")
    db.close()
    assert client.get(f"/api/runner/runs/{rid}/data/questions",
                      params={"token": data_token(app, rid)}).status_code == 404


def test_questions_route_404_without_a_questions_file(client, app, queued_run):  # noqa: F811
    rid = queued_run
    assert client.get(f"/api/runner/runs/{rid}/data/questions",
                      params={"token": data_token(app, rid)}).status_code == 404


