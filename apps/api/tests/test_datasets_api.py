import json
from pathlib import Path

from tests.helpers_runs import chat_line, setup_admin, upload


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
