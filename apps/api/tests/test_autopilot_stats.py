import json

import pytest

from tuneflow_api.autopilot.stats import dataset_stats


def chat(q: str, a: str) -> str:
    return json.dumps({"messages": [{"role": "user", "content": q}, {"role": "assistant", "content": a}]})


def test_p95_length_and_non_latin_share(tmp_path):
    lines = [chat("Hi", "x" * 400) for _ in range(19)] + [chat("Hi", "x" * 40_000)]
    p = tmp_path / "a.jsonl"
    p.write_text("\n".join(lines) + "\n\n")
    s = dataset_stats(p, "chat")
    assert s.n_examples == 20 and s.format == "chat"
    assert 100 <= s.p95_example_tokens <= 110  # the one very long example is the top 5%
    assert s.non_latin_share == 0

    k = tmp_path / "k.jsonl"
    k.write_text("\n".join([chat("សួស្តី", "ខ្ញុំសុខសប្បាយ")] * 3 + [chat("Hello", "Fine thanks")]) + "\n")
    s = dataset_stats(k, "chat")
    assert 0.4 < s.non_latin_share < 0.9


def test_preference_and_text_formats(tmp_path):
    p = tmp_path / "p.jsonl"
    p.write_text(json.dumps({"prompt": "Q", "chosen": "good", "rejected": "bad"}) + "\n")
    assert dataset_stats(p, "preference").format == "preference"
    t = tmp_path / "t.jsonl"
    t.write_text(json.dumps({"text": "plain text"}) + "\n")
    assert dataset_stats(t, "text").format == "chat"  # Autopilot only tells preference data apart


def test_missing_file_raises(tmp_path):
    with pytest.raises(OSError):
        dataset_stats(tmp_path / "nope.jsonl", "chat")
