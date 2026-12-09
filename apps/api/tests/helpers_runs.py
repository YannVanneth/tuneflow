"""Shared setup for the run lifecycle tests (datasets, runs API, runner callbacks, worker jobs)."""

import json
from datetime import UTC, datetime
from pathlib import Path

from tuneflow_api.auth import hash_password
from tuneflow_api.models import Dataset, Instance, Run, User

ADMIN = {"email": "admin@example.com", "name": "Admin", "password": "correct horse 1"}
MEMBER_PW = "member pass 1"


def setup_admin(client) -> None:
    r = client.post("/api/setup/admin", json=ADMIN)
    assert r.status_code == 201, r.text


def connect_vast(client) -> None:
    assert client.put("/api/settings/vast", json={"api_key": "vast-test-key"}).status_code == 200


def login(client, email: str, password: str = MEMBER_PW) -> None:
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


def login_admin(client) -> None:
    login(client, ADMIN["email"], ADMIN["password"])


def add_member(client, email: str = "m@example.com", budget: float | None = None) -> int:
    """Create a member while signed in as admin; returns the user id."""
    r = client.post("/api/users", json={"email": email, "name": email.split("@")[0], "password": MEMBER_PW})
    assert r.status_code == 201, r.text
    uid = r.json()["id"]
    if budget is not None:
        assert client.patch(f"/api/users/{uid}", json={"monthly_budget_usd": budget}).status_code == 200
    return uid


def chat_line(q: str = "Hi", a: str = "Hello there") -> str:
    return json.dumps({"messages": [{"role": "user", "content": q}, {"role": "assistant", "content": a}]})


def upload(client, text: str, filename: str = "data.jsonl"):
    return client.post("/api/datasets", files={"file": (filename, text.encode(), "application/jsonl")})


# --- direct database setup (for worker-side tests) -------------------------------------------------


def make_user(db, *, role: str = "member", budget: float = 20.0, email: str = "u@example.com") -> User:
    user = User(email=email, name=email.split("@")[0], password_hash=hash_password("x" * 10), role=role,
                monthly_budget_usd=budget)
    db.add(user)
    db.commit()
    return user


def make_dataset(db, user: User, data_dir: Path, *, n: int = 10, ds_id: str = "ds_test") -> Dataset:
    path = Path(data_dir) / "datasets" / f"{ds_id}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(chat_line(f"q{i}", f"a{i}") for i in range(n)) + "\n")
    ds = Dataset(id=ds_id, user_id=user.id, filename="faq.jsonl", path=str(path), format="chat",
                 n_examples=n, n_tokens=n * 20)
    db.add(ds)
    db.commit()
    return ds


def make_run(db, user: User, dataset: Dataset, *, run_id: str = "run_test", status: str = "queued",
             cap: float = 5.0, **kw) -> Run:
    run = Run(id=run_id, user_id=user.id, name="Support bot", dataset_id=dataset.id, model_id="llama-3.2-3b",
              effort="standard", status=status, cost_cap_usd=cap, **kw)
    db.add(run)
    db.commit()
    return run


def make_booted_run(db, user, dataset, vast, *, run_id: str = "run_test", dph: float = 0.4,
                    started_at: datetime | None = None, status: str = "training", cap: float = 5.0,
                    last_heartbeat_at: datetime | None = None) -> tuple[Run, int]:
    """A run whose GPU is rented and recorded, as start_run leaves it. Returns (run, vast instance id)."""
    started_at = started_at or datetime.now(UTC)
    iid = vast.add_stray(f"tuneflow-{run_id}", dph_usd=dph)
    run = make_run(db, user, dataset, run_id=run_id, status=status, cap=cap, started_at=started_at, dph_usd=dph,
                   gpu_name="RTX 4090", last_heartbeat_at=last_heartbeat_at or started_at)
    db.add(Instance(run_id=run.id, vast_id=iid, offer_id=1, label=f"tuneflow-{run_id}", status="running",
                    dph_usd=dph, created_at=started_at))
    db.commit()
    return run, iid


def connect_hf(client) -> None:
    """Save a Hugging Face token, so runs can save their result there (signed in as admin)."""
    r = client.put("/api/settings/huggingface", json={"fallback_token": "hf_test_token"})
    assert r.status_code == 200, r.text
