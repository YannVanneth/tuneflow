import pytest

from tests.fakes.vast import make_offer
from tuneflow_api.estimator import (
    expected_hours,
    gpu_tokens_per_second,
    rank_offers,
    required_vram_gb,
    training_plan,
)
from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.estimator.estimate import NoOfferFits, estimate_run
from tuneflow_api.models import Dataset, User

SMALL, MID, BIG = get_model("llama-3.2-3b"), get_model("qwen-2.5-7b"), get_model("qwen-2.5-14b")
JARGON = ("vram", "epoch", "lora", "token", "dlperf", "learning rate", "throughput")


def make_user(db, budget=20.0) -> User:
    u = User(email="m@example.com", name="M", password_hash="x", role="member", monthly_budget_usd=budget)
    db.add(u)
    db.commit()
    return u


def make_dataset(db, user, n_examples=1000, n_tokens=500_000) -> Dataset:
    d = Dataset(id="ds_1", user_id=user.id, filename="faq.jsonl", path="/x", format="chat",
                n_examples=n_examples, n_tokens=n_tokens)
    db.add(d)
    db.commit()
    return d


def test_bigger_model_needs_more_vram():
    for effort in ("quick", "standard", "thorough"):
        small, mid, big = (required_vram_gb(m, effort) for m in (SMALL, MID, BIG))
        assert small < mid < big
        assert small >= SMALL.min_vram_gb and big >= BIG.min_vram_gb


def test_vram_filter_drops_small_gpus():
    offers = [make_offer(1, "RTX 3060", 12, 0.08), make_offer(2, "RTX 4090", 24, 0.40)]
    assert [o.id for o in rank_offers(offers, BIG, 100_000, "standard")] == [2]


def test_known_gpu_beats_dlperf_and_dlperf_is_the_fallback():
    assert gpu_tokens_per_second(make_offer(1, "H100 SXM", 80, dlperf=1.0), MID) > gpu_tokens_per_second(
        make_offer(2, "RTX 3090", 24, dlperf=500.0), MID
    )
    slow = make_offer(3, "Mystery GPU", 24, dlperf=20.0)
    fast = make_offer(4, "Mystery GPU", 24, dlperf=80.0)
    assert gpu_tokens_per_second(fast, MID) > gpu_tokens_per_second(slow, MID)
    assert gpu_tokens_per_second(make_offer(5, "Mystery GPU", 24, dlperf=None), MID) > 0
    # Bigger models train slower on the same GPU.
    assert gpu_tokens_per_second(fast, BIG) < gpu_tokens_per_second(fast, SMALL)


def test_hours_include_starting_and_saving_even_with_nothing_to_learn():
    o = make_offer(1, "RTX 4090", 24)
    assert expected_hours(o, MID, 0, 1.0) > 0.5  # image, model download and load, merge, GGUF, upload
    assert expected_hours(o, MID, 1_000_000, 2.0) > expected_hours(o, MID, 1_000_000, 1.0)


def test_faster_gpu_can_win_on_total_cost():
    slow_cheap = make_offer(1, "RTX 3090", 24, 0.30)
    fast_pricier = make_offer(2, "RTX 4090", 24, 0.40)
    # Lots of data: the faster GPU finishes sooner and costs less in total.
    assert rank_offers([slow_cheap, fast_pricier], MID, 20_000_000, "thorough")[0].id == 2
    # Tiny data: start-up time dominates, so the cheaper hourly price wins.
    assert rank_offers([slow_cheap, fast_pricier], MID, 1_000, "quick")[0].id == 1


def test_training_plan_effort_changes_passes():
    assert training_plan(MID, 500, 100_000, "quick").epochs < training_plan(MID, 500, 100_000, "thorough").epochs


def test_estimate_math_and_plain_explanations(db):
    user = make_user(db)
    ds = make_dataset(db, user)
    offers = [make_offer(1, "RTX 3090", 24, 0.30), make_offer(2, "RTX 4090", 24, 0.40)]
    est = estimate_run(db, user, ds, MID, "standard", offers, run_cap_usd=5.0)

    assert est.gpu_name in {"RTX 3090", "RTX 4090"}
    assert est.hours > 0.25
    assert est.usd == pytest.approx(est.dph_usd * est.hours, abs=0.01)
    assert est.usd_high == pytest.approx(1.5 * est.usd + est.dph_usd * 0.25, abs=0.011)
    assert est.fits_run_cap and est.fits_monthly_budget
    assert est.remaining_budget_usd == 20.0
    assert est.explanations
    for sentence in est.explanations:
        assert sentence.endswith(".") and sentence.count(". ") == 0, sentence
        assert not any(j in sentence.lower() for j in JARGON), sentence
        assert "$" in "".join(est.explanations)


def test_estimate_flags_over_cap_and_over_budget(db):
    user = make_user(db, budget=0.10)
    ds = make_dataset(db, user, n_tokens=50_000_000)
    est = estimate_run(db, user, ds, BIG, "thorough", [make_offer(1, "RTX 4090", 24, 0.60)], run_cap_usd=1.0)
    assert est.usd_high > 1.0
    assert est.fits_run_cap is False
    assert est.remaining_budget_usd == pytest.approx(0.10)
    assert est.fits_monthly_budget is False
    text = " ".join(est.explanations)
    assert "$1.00" in text and "$0.10" in text


def test_estimate_without_a_fitting_offer_raises(db):
    user = make_user(db)
    ds = make_dataset(db, user)
    with pytest.raises(NoOfferFits):
        estimate_run(db, user, ds, BIG, "standard", [make_offer(1, "RTX 3060", 12, 0.08)], run_cap_usd=5.0)
