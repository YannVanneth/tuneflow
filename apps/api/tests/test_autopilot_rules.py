"""Golden tests for Autopilot's rules (M5). These ARE the spec: change a rule only by changing a case here."""

from typing import ClassVar

import pytest

from tuneflow_api.autopilot import AdvancedSettings, AutopilotInput, DataStats, Decision, decide
from tuneflow_api.autopilot.rules import SENTENCES, say
from tuneflow_api.estimator.catalog import MODELS

SMALL, BALANCED, SMART = "llama-3.2-3b", "qwen-2.5-7b", "qwen-2.5-14b"


def inp(n=3000, *, budget=20.0, effort="standard", p95=900, non_latin=0.0, fmt="chat", style="facts", model="auto",
        goal=None, **adv) -> AutopilotInput:
    return AutopilotInput(
        goal=goal, model_id=model, effort=effort, style=style, budget_usd=budget,
        data=DataStats(n_examples=n, n_tokens=n * 300, p95_example_tokens=p95, non_latin_share=non_latin, format=fmt),
        advanced=AdvancedSettings(**adv),
    )


# (case id, input, expected settings, expected explanation keys in order)
GOLDEN = [
    ("small data -> small model, 3 passes",
     inp(600, p95=300),
     {"model_id": SMALL, "method": "qlora", "objective": "sft", "epochs": 3, "max_seq_len": 1024, "lora_r": 16,
          "learning_rate": 2e-4, "batch_size": 2, "grad_accum": 4},
     ["model_small_data", "method_light", "pace", "passes_standard_small", ("length_known", 1024),
      "capacity_standard"]),
    ("low budget -> small model even with lots of data; small + thorough learns at full quality",
     inp(6000, budget=2.5, effort="thorough", p95=1500),
     {"model_id": SMALL, "method": "lora", "objective": "sft", "epochs": 3, "max_seq_len": 2048, "lora_r": 32,
          "learning_rate": 1e-4, "batch_size": 2, "grad_accum": 4},
     ["model_small_budget", "method_full", "pace", "passes_thorough", ("length_known", 2048), "capacity_thorough"]),
    ("non-Latin text -> multilingual model, large data -> 1 pass",
     inp(3000, non_latin=0.6, p95=2100),
     {"model_id": BALANCED, "method": "qlora", "objective": "sft", "epochs": 1, "max_seq_len": 4096, "lora_r": 16,
          "learning_rate": 2e-4, "batch_size": 1, "grad_accum": 8},
     ["model_multilingual", "method_light", "pace", "passes_standard_large", ("length_known", 4096),
      "capacity_standard"]),
    ("non-Latin beats small data (a small model is weak in Khmer)",
     inp(800, non_latin=0.2, p95=700),
     {"model_id": BALANCED, "method": "qlora", "epochs": 3, "max_seq_len": 1024},
     ["model_multilingual", "method_light", "pace", "passes_standard_small", ("length_known", 1024),
      "capacity_standard"]),
    ("thorough with 5,000+ examples -> smart model",
     inp(6000, effort="thorough", p95=3000),
     {"model_id": SMART, "method": "qlora", "objective": "sft", "epochs": 3, "max_seq_len": 4096, "lora_r": 32,
          "learning_rate": 2e-4, "batch_size": 1, "grad_accum": 8},
     ["model_smart", "method_light", "pace", "passes_thorough", ("length_known", 4096), "capacity_thorough"]),
    ("thorough with fewer than 5,000 -> balanced; 3B rule does not apply",
     inp(4000, effort="thorough", p95=None),
     {"model_id": BALANCED, "method": "qlora", "epochs": 3, "max_seq_len": 2048, "lora_r": 32},
     ["model_balanced", "method_light", "pace", "passes_thorough", "length_unknown", "capacity_thorough"]),
    ("quick with unknown lengths",
     inp(3000, effort="quick", p95=None),
     {"model_id": BALANCED, "method": "qlora", "epochs": 1, "max_seq_len": 2048, "lora_r": 8, "batch_size": 2, "grad_accum": 4},
     ["model_balanced", "method_light", "pace", "passes_quick", "length_unknown", "capacity_quick"]),
    ("very long examples are capped at 8,192",
     inp(3000, p95=12000),
     {"model_id": BALANCED, "max_seq_len": 8192, "batch_size": 1, "grad_accum": 8},
     ["model_balanced", "method_light", "pace", "passes_standard_large", "length_capped", "capacity_standard"]),
    ("preference data -> learn which answer is better",
     inp(3000, fmt="preference", style="preference", p95=400),
     {"model_id": BALANCED, "objective": "dpo", "max_seq_len": 1024},
     ["model_balanced", "method_light", "pace", "passes_standard_large", ("length_known", 1024),
      "capacity_standard"]),
    ("preference data with the facts style still learns from the pairs",
     inp(3000, fmt="preference", p95=400),
     {"objective": "dpo"},
     ["model_balanced", "method_light", "pace", "passes_standard_large", ("length_known", 1024),
      "capacity_standard"]),
    ("a model the person picked gets no model sentence; 3B + thorough -> full quality",
     inp(3000, model=SMALL, effort="thorough", p95=1000),
     {"model_id": SMALL, "method": "lora", "learning_rate": 1e-4, "epochs": 3, "max_seq_len": 1024, "lora_r": 32},
     ["method_full", "pace", "passes_thorough", ("length_known", 1024), "capacity_thorough"]),
]


def sentences(keys) -> list[str]:
    return [say(k[0], n=f"{k[1]:,}") if isinstance(k, tuple) else say(k) for k in keys]


@pytest.mark.parametrize("case", GOLDEN, ids=[g[0] for g in GOLDEN])
def test_golden_decisions(case):
    _, i, expected, keys = case
    d = decide(i)
    assert {k: getattr(d, k) for k in expected} == expected
    assert d.explanations == sentences(keys)
    assert d.stepped_down == []
    assert d.model_id in {m.id for m in MODELS}
    assert d.batch_size * d.grad_accum == 8
    assert decide(i) == d  # deterministic


def test_overrides_are_kept_without_explanation():
    i = inp(600, p95=300, method="lora", epochs=2, learning_rate=5e-5, lora_rank=64, max_seq_len=4096)
    d = decide(i)
    assert (d.method, d.epochs, d.learning_rate, d.lora_r, d.max_seq_len) == ("lora", 2, 5e-5, 64, 4096)
    assert (d.batch_size, d.grad_accum) == (1, 8)
    assert d.explanations == [say("model_small_data")]  # only the model was left on Auto
    # method overridden to lora, rate left Auto -> the pace that suits that method
    d2 = decide(inp(600, p95=300, method="lora"))
    assert d2.learning_rate == 1e-4 and say("method_full") not in d2.explanations
    assert say("method_light") not in d2.explanations and say("pace") in d2.explanations
    # nothing Auto at all -> no sentences
    d3 = decide(inp(600, p95=300, model=BALANCED, method="qlora", epochs=1, learning_rate=2e-4, lora_rank=8,
                    max_seq_len=1024))
    assert d3.explanations == []
    # overrides are never stepped down, even when nothing fits
    d4 = decide(inp(600, p95=300, model=BALANCED, epochs=2, max_seq_len=4096), fits=lambda _d: False)
    assert (d4.model_id, d4.epochs, d4.max_seq_len) == (BALANCED, 2, 4096) and d4.stepped_down == []


class Pricer:
    """A fake `fits`: a made-up cost per decision, and a log of what was asked."""

    COST: ClassVar[dict[str, float]] = {SMART: 9.0, BALANCED: 4.0, SMALL: 2.0}

    def __init__(self, budget: float):
        self.budget = budget
        self.asked: list[tuple] = []

    def cost(self, d: Decision) -> float:
        return self.COST[d.model_id] * d.epochs * (d.max_seq_len / 2048) * (1.5 if d.method == "lora" else 1)

    def __call__(self, d: Decision) -> bool:
        self.asked.append((d.model_id, d.max_seq_len, d.epochs))
        return self.cost(d) <= self.budget


def test_step_down_order_and_respects_user_choice():
    # Smart, 3 passes, unknown lengths (2,048): smart 27 -> balanced 12 -> small 6 -> small at 1,024 3 fits.
    p = Pricer(3.0)
    d = decide(inp(6000, effort="thorough", p95=None), fits=p)
    assert p.asked == [(SMART, 2048, 3), (BALANCED, 2048, 3), (SMALL, 2048, 3), (SMALL, 1024, 3)]
    assert (d.model_id, d.max_seq_len, d.epochs) == (SMALL, 1024, 3)
    assert d.stepped_down == [say("down_model_balanced"), say("down_model_small"),
                              say("down_length", to="1,024", **{"from": "2,048"})]
    # The stepped fields are explained as "the most that fits"; the rest keep their rule sentence.
    assert d.explanations == [say("model_fit_small"), say("method_light"), say("pace"), say("passes_thorough"),
                              say("length_fit", n="1,024"), say("capacity_thorough")]

    # Then fewer passes, never below 1; nothing fits -> the cheapest decision, every step listed.
    p = Pricer(0.1)
    d = decide(inp(6000, effort="thorough", p95=None), fits=p)
    assert p.asked[-3:] == [(SMALL, 1024, 3), (SMALL, 1024, 2), (SMALL, 1024, 1)]
    assert (d.model_id, d.max_seq_len, d.epochs) == (SMALL, 1024, 1)
    assert d.stepped_down[-2:] == [say("down_passes", to="2", **{"from": "3"}),
                                   say("down_passes_once", **{"from": "2"})]
    assert say("passes_fit_once") in d.explanations

    # Length never goes below the 95% example length: p95 1,500 -> 2,048 stays.
    p = Pricer(0.1)
    d = decide(inp(3000, effort="thorough", p95=1500), fits=p)
    assert d.max_seq_len == 2048 and {s for (_m, s, _e) in p.asked} == {2048}

    # A model the person picked is never swapped: only length and passes step down.
    p = Pricer(0.1)
    d = decide(inp(6000, model=SMART, effort="thorough", p95=None), fits=p)
    assert {m for (m, _s, _e) in p.asked} == {SMART}
    assert d.model_id == SMART and (d.max_seq_len, d.epochs) == (1024, 1)

    # Fits at once -> asked once, no change.
    p = Pricer(100)
    d = decide(inp(6000, effort="thorough", p95=None), fits=p)
    assert len(p.asked) == 1 and d.stepped_down == [] and d.model_id == SMART


def test_full_quality_needs_the_budget():
    # 3B + thorough would learn at full quality, but that does not fit: memory-saving way, said plainly.
    p = Pricer(5.0)  # small lora 3 passes at 1,024 = 4.5 fits; at 2,048 = 9 does not
    d = decide(inp(6000, budget=2.5, effort="thorough", p95=1500), fits=p)
    assert d.method == "qlora" and d.learning_rate == 2e-4
    assert say("method_light_budget") in d.explanations and say("method_full") not in d.explanations
    d = decide(inp(6000, budget=2.5, effort="thorough", p95=1000), fits=p)
    assert d.method == "lora"


def test_preference_style_without_pairs_explains():
    d = decide(inp(3000, style="preference", fmt="chat"))
    assert d.objective == "sft"
    assert d.explanations[-1] == say("preference_without_pairs")
    assert say("preference_without_pairs") not in decide(inp(3000, style="facts")).explanations
    assert say("preference_without_pairs") not in decide(inp(3000, style="preference", fmt="preference")).explanations


def test_sentences_are_plain():
    import re

    jargon = re.compile(r"lora|epoch|learning rate|token|quant|sft|dpo", re.IGNORECASE)
    for key, s in SENTENCES.items():
        assert not jargon.search(s), key
        assert s.endswith("."), key
