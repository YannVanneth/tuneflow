"""The cheap, local quality checks that mark examples in the review table."""

from tuneflow_api.builds.quality import DuplicateIndex, check_example

SOURCE = ("Our shop opens at nine in the morning and closes at six in the evening on weekdays. Customers can "
          "return any item within thirty days if they keep the receipt.")


def qa(q: str, a: str) -> list[dict]:
    return [{"role": "user", "content": q}, {"role": "assistant", "content": a}]


def test_quality_flags():
    ok = qa("When does the shop open on weekdays?", "The shop opens at nine in the morning on weekdays.")
    assert check_example(ok, SOURCE, "answer_questions", DuplicateIndex()) == []

    short = qa("When do you open?", "At nine.")
    assert "too_short" in check_example(short, SOURCE, "answer_questions", DuplicateIndex())
    long = qa("Tell me everything.", "The shop opens at nine. " * 200)
    assert "too_long" in check_example(long, SOURCE, "answer_questions", DuplicateIndex())

    made_up = qa("Do you sell bicycles?", "Yes, we sell mountain bicycles, scooters and electric skateboards daily.")
    assert "not_in_source" in check_example(made_up, SOURCE, "answer_questions", DuplicateIndex())
    # Brand voice rewrites are not expected to repeat the source's words.
    assert "not_in_source" not in check_example(made_up, SOURCE, "brand_voice", DuplicateIndex())
    # Without a source (an example someone typed) there is nothing to compare with.
    assert "not_in_source" not in check_example(made_up, None, "answer_questions", DuplicateIndex())

    for pii in ("Write to jane.doe@example.com for refunds of any item.",
                "Call us on +855 12 345 678 to return any item within thirty days.",
                "Pay with card 4111 1111 1111 1111 to keep the receipt in the shop."):
        assert "personal_info" in check_example(qa("How do I get a refund?", pii), SOURCE, "answer_questions",
                                                DuplicateIndex())
    # Ordinary numbers are not personal information.
    assert "personal_info" not in check_example(
        qa("When?", "The shop opens at 9:00 and closes at 18:00, 2024-2025 prices."), SOURCE,
        "answer_questions", DuplicateIndex())

    seen = DuplicateIndex()
    first = qa("When does the shop open on weekdays?", "The shop opens at nine in the morning on weekdays.")
    near = qa("When does the shop open on weekdays?", "The shop opens at nine in the morning on weekdays!")
    other = qa("Can I return an item?", "Customers can return any item within thirty days with the receipt.")
    assert "duplicate" not in check_example(first, SOURCE, "answer_questions", seen)
    seen.add(1, first)
    assert "duplicate" in check_example(near, SOURCE, "answer_questions", seen)
    assert "duplicate" not in check_example(other, SOURCE, "answer_questions", seen)
    # An example is never a duplicate of itself (re-checking after an edit).
    assert "duplicate" not in check_example(first, SOURCE, "answer_questions", seen, self_id=1)


def test_khmer_answers_are_checked_against_the_source():
    source = "ហាងបើកម៉ោងប្រាំបួនព្រឹក ហើយបិទម៉ោងប្រាំមួយល្ងាច។"
    good = qa("ហាងបើកម៉ោងប៉ុន្មាន?", "ហាងបើកម៉ោងប្រាំបួនព្រឹក ហើយបិទម៉ោងប្រាំមួយល្ងាច។")
    assert check_example(good, source, "answer_questions", DuplicateIndex()) == []


def test_duplicate_index_scales():
    seen = DuplicateIndex()
    for i in range(3000):
        msgs = qa(f"Question {i} about item {i * 13}?", f"Item {i * 13} costs {i} dollars and ships in {i % 7} days.")
        assert "duplicate" not in check_example(msgs, None, "answer_questions", seen)
        seen.add(i, msgs)
