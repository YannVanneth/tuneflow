import json
from pathlib import Path

from tests.helpers_runs import add_member, chat_line, login, login_admin, setup_admin, upload


def test_upload_detects_chat_format_and_counts(client, data_dir):
    setup_admin(client)
    text = "\n".join([chat_line("What are your hours?", "9 to 5."), chat_line(), "", chat_line("Bye", "Bye!")])
    r = upload(client, text + "\n", "faq.jsonl")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["format"] == "chat"
    assert body["filename"] == "faq.jsonl"
    assert body["n_examples"] == 3  # the blank line is skipped
    assert 0 < body["n_tokens"] <= len(text) // 4 + 1
    stored = Path(data_dir) / "datasets" / f"{body['id']}.jsonl"
    assert stored.read_text() == text + "\n"


def test_upload_detects_other_formats(client):
    setup_admin(client)
    cases = {
        "instruction": {"instruction": "Translate", "input": "hi", "output": "សួស្តី"},
        "preference": {"prompt": "p", "chosen": "good", "rejected": "bad"},
        "text": {"text": "Plain text for continued learning."},
    }
    for fmt, row in cases.items():
        r = upload(client, json.dumps(row) + "\n")
        assert r.status_code == 201, r.text
        assert r.json()["format"] == fmt


def test_upload_accepts_sharegpt_conversations(client):
    setup_admin(client)
    row = {"conversations": [{"from": "human", "value": "Hi"}, {"from": "gpt", "value": "Hello"}]}
    r = upload(client, json.dumps(row) + "\n")
    assert r.status_code == 201 and r.json()["format"] == "chat"


def test_upload_bad_line_names_line_number(client, data_dir):
    setup_admin(client)
    good = json.dumps({"instruction": "a", "output": "b"})
    bad = json.dumps({"instruction": "a"})  # no output
    r = upload(client, f"{good}\n{good}\n{bad}\n{good}\n")
    assert r.status_code == 400
    detail = r.json()["detail"]
    assert "line 3" in detail.lower()
    assert "output" in detail
    assert not list((Path(data_dir) / "datasets").glob("*.jsonl"))  # nothing kept


def test_upload_rejects_broken_json_and_empty_files(client):
    setup_admin(client)
    r = upload(client, chat_line() + "\n{not json\n")
    assert r.status_code == 400 and "line 2" in r.json()["detail"].lower()
    r = upload(client, "\n\n")
    assert r.status_code == 400 and "empty" in r.json()["detail"].lower()
    r = upload(client, json.dumps({"colour": "blue"}) + "\n")
    assert r.status_code == 400 and "line 1" in r.json()["detail"].lower()


def test_upload_needs_sign_in(client):
    assert upload(client, chat_line()).status_code == 401


def test_get_dataset_for_the_new_training_form(client):
    """/runs/new?dataset=<id> shows a file made from documents as already chosen."""
    from tests.helpers_runs import add_member, login, login_admin

    setup_admin(client)
    add_member(client, "m@example.com")
    add_member(client, "other@example.com")
    login(client, "m@example.com")
    ds = upload(client, chat_line() + "\n", filename="faq.jsonl").json()
    r = client.get(f"/api/datasets/{ds['id']}")
    assert r.status_code == 200 and r.json() == ds
    assert client.get("/api/datasets/ds_nope").status_code == 404
    login(client, "other@example.com")
    r = client.get(f"/api/datasets/{ds['id']}")
    assert r.status_code == 404 and "could not be found" in r.json()["detail"]
    login_admin(client)
    assert client.get(f"/api/datasets/{ds['id']}").status_code == 200
    client.post("/api/auth/logout")
    assert client.get(f"/api/datasets/{ds['id']}").status_code == 401


def test_list_shows_only_my_own_training_files_newest_first(client):
    assert client.get("/api/datasets").status_code == 401
    setup_admin(client)
    add_member(client, "m@example.com")
    add_member(client, "n@example.com")
    admin_file = upload(client, chat_line() + "\n", "admin.jsonl").json()["id"]
    login(client, "m@example.com")
    assert client.get("/api/datasets").json() == []
    first = upload(client, chat_line() + "\n", "first.jsonl").json()
    second = upload(client, chat_line() + "\n", "second.jsonl").json()
    r = client.get("/api/datasets")
    assert r.status_code == 200
    assert r.json() == [second, first]  # newest first, the same shape as an upload
    login(client, "n@example.com")
    assert client.get("/api/datasets").json() == []  # nobody else's files
    login_admin(client)
    assert [d["id"] for d in client.get("/api/datasets").json()] == [admin_file]  # admins: their own too
