import itertools

from tuneflow_api.ingest.chunk import chunk, count_tokens


def test_khmer_counts_more_tokens():
    latin = "a" * 300
    khmer = "ក" * 300
    assert count_tokens(latin) == 75
    assert count_tokens(khmer) == 200
    assert count_tokens(khmer) > count_tokens(latin)
    assert isinstance(count_tokens("ab"), int) and count_tokens("ab") == 1 and count_tokens("") == 0


def test_chunks_respect_size_and_overlap():
    words = [f"word{i:04d}" for i in range(2000)]  # 9 chars + space each = 2.5 tokens
    text = " ".join(words)
    chunks = chunk([("Guide", text)], target_tokens=200, overlap_tokens=20)
    assert len(chunks) > 1
    for c in chunks:
        assert c.heading == "Guide"
        assert c.n_tokens <= 200
        assert c.n_tokens == count_tokens(c.text)
    # Each chunk starts with the last ~20 tokens of the one before.
    for a, b in itertools.pairwise(chunks):
        tail = a.text.split()[-8:]
        assert b.text.split()[:8] == tail
    # Nothing is lost: every word appears in some chunk, in order.
    seen = []
    for c in chunks:
        for w in c.text.split():
            if not seen or w > seen[-1]:
                seen.append(w)
    assert seen == words


def test_small_sections_are_kept_together_and_long_khmer_runs_are_split():
    small = chunk([("A", "short one."), ("B", "short two.")], target_tokens=100, overlap_tokens=10)
    assert len(small) == 1 and small[0].heading == "A" and "short two." in small[0].text and "B" in small[0].text
    khmer = "ក" * 3000  # no spaces at all
    parts = chunk([(None, khmer)], target_tokens=300, overlap_tokens=30)
    assert len(parts) > 1 and all(p.n_tokens <= 300 for p in parts)
    assert chunk([(None, "   ")]) == []
