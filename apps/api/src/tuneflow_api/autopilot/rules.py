"""Autopilot's rules. tests/test_autopilot_rules.py holds the golden cases: they are the spec of these rules.

Every sentence the rules can say is in SENTENCES (plain words, no ML jargon). The web shows them as they are and
translates them by template (apps/web/lib/i18n/km-autopilot.ts; tests/test_server_strings.py keeps the list).
"""

from tuneflow_api.autopilot import AUTO, AutopilotInput, Decision, Fits

SMALL, BALANCED, SMART = "llama-3.2-3b", "qwen-2.5-7b", "qwen-2.5-14b"
STEP_DOWN_MODEL = {SMART: BALANCED, BALANCED: SMALL}  # the next smaller model, for Auto only
SMALL_MODELS = {SMALL}  # 3B or smaller: may learn at full quality ("lora") when the person chose Thorough

SMALL_DATA = 2000  # fewer examples than this -> the small model, and 3 passes on Standard
SMART_DATA = 5000  # Thorough with at least this many examples -> the smart model
LOW_BUDGET_USD = 3.0
NON_LATIN = 0.2  # this share of non-Latin text or more -> the multilingual model
LENGTHS = (512, 1024, 2048, 4096, 8192)
MIN_LENGTH, UNKNOWN_LENGTH = 1024, 2048
RANK = {"quick": 8, "standard": 16, "thorough": 32}
RATE = {"qlora": 2e-4, "lora": 1e-4}
EFFECTIVE_BATCH = 8
LONG_LENGTH = 4096  # from this length on, one example at a time

SENTENCES: dict[str, str] = {
    # Which model ("brain")
    "model_small_budget": "Using the Small & cheap model because your budget is under $3.",
    "model_small_data": "Using the Small & cheap model because a small model learns well from fewer than 2,000 "
                        "examples.",
    "model_multilingual": "Using the Balanced model because much of your text is in a language like Khmer, and this "
                          "model knows many languages.",
    "model_smart": "Using the Smart model because you chose Thorough and have 5,000 or more examples.",
    "model_balanced": "Using the Balanced model, a good mix of quality and cost for your examples.",
    "model_fit_balanced": "Using the Balanced model, the biggest one that fits your budget.",
    "model_fit_small": "Using the Small & cheap model, the biggest one that fits your budget.",
    # How it learns
    "method_light": "Using the memory-saving way of learning, which keeps the cost low.",
    "method_full": "Using the full-quality way of learning, because the model is small and you chose Thorough.",
    "method_light_budget": "Using the memory-saving way of learning, because the full-quality way would go over "
                           "your budget.",
    "pace": "Learning at the usual pace for this way of learning.",
    # How many times it reads the examples
    "passes_quick": "Going over your examples once, because you chose Quick.",
    "passes_standard_small": "Going over your examples 3 times, because you have fewer than 2,000 of them.",
    "passes_standard_large": "Going over your examples once, because 2,000 or more are enough to learn from.",
    "passes_thorough": "Going over your examples 3 times, because you chose Thorough.",
    "passes_fit": "Going over your examples {n} times, the most that fits your budget.",
    "passes_fit_once": "Going over your examples once, the most that fits your budget.",
    # How long an example may be
    "length_known": "Making room for examples up to {n} text pieces long, enough for almost all of yours.",
    "length_capped": "Making room for examples up to 8,192 text pieces long, the most we allow, so longer examples "
                     "are cut short.",
    "length_unknown": "Making room for examples up to 2,048 text pieces long, a safe size when we can't measure "
                      "yours.",
    "length_fit": "Making room for examples up to {n} text pieces long, the most that fits your budget.",
    # How much it can change
    "capacity_quick": "Giving the AI a little room to learn new things, because you chose Quick.",
    "capacity_standard": "Giving the AI a medium amount of room to learn new things, because you chose Standard.",
    "capacity_thorough": "Giving the AI plenty of room to learn new things, because you chose Thorough.",
    # Teach style
    "preference_without_pairs": "You chose to prefer better answers, but your file has no pairs of better and worse "
                                "answers, so your AI will learn the answers as they are.",
    # What was reduced to fit the budget (Decision.stepped_down)
    "down_model_balanced": "Switched from the Smart model to the Balanced model so the training fits your budget.",
    "down_model_small": "Switched from the Balanced model to the Small & cheap model so the training fits your "
                        "budget.",
    "down_length": "Made room for examples up to {to} text pieces long instead of {from} so the training fits your "
                   "budget.",
    "down_passes": "Going over your examples {to} times instead of {from} so the training fits your budget.",
    "down_passes_once": "Going over your examples once instead of {from} times so the training fits your budget.",
    # Which GPU, by the speed the person chose (estimator/estimate.py)
    "gpu_cheapest": "It has the lowest expected total cost of the {n} suitable machines available right now.",
    "gpu_fastest": "It should finish soonest of the {n} suitable machines available right now.",
    "gpu_balanced": "It has the best mix of price and speed of the {n} suitable machines available right now.",
    "gpu_only": "It is the only suitable machine available right now.",
}


def say(key: str, **values: object) -> str:
    return SENTENCES[key].format(**values)


def _num(n: float) -> str:
    return f"{n:,.0f}" if float(n).is_integer() else f"{n:g}"


# --- the first decision --------------------------------------------------------------------------------------------


def _model(inp: AutopilotInput) -> tuple[str, str | None]:
    """(model id, explanation key); no explanation for a model the person picked."""
    if inp.model_id != AUTO:
        return inp.model_id, None
    data = inp.data
    if inp.budget_usd < LOW_BUDGET_USD:
        return SMALL, "model_small_budget"
    if inp.effort == "thorough" and data.n_examples >= SMART_DATA:
        return SMART, "model_smart"
    if data.non_latin_share >= NON_LATIN:
        return BALANCED, "model_multilingual"
    if data.n_examples < SMALL_DATA:
        return SMALL, "model_small_data"
    return BALANCED, "model_balanced"


def _epochs(inp: AutopilotInput) -> tuple[float, str]:
    if inp.effort == "quick":
        return 1.0, "passes_quick"
    if inp.effort == "thorough":
        return 3.0, "passes_thorough"
    if inp.data.n_examples < SMALL_DATA:
        return 3.0, "passes_standard_small"
    return 1.0, "passes_standard_large"


def _length_floor(inp: AutopilotInput) -> int:
    """The shortest length examples may be cut to: room for 95% of them (MIN_LENGTH when unknown)."""
    p95 = inp.data.p95_example_tokens
    if p95 is None:
        return MIN_LENGTH
    return next((n for n in LENGTHS if n >= p95), LENGTHS[-1])


def _length(inp: AutopilotInput) -> tuple[int, str, dict]:
    p95 = inp.data.p95_example_tokens
    if p95 is None:
        return UNKNOWN_LENGTH, "length_unknown", {}
    if p95 > LENGTHS[-1]:
        return LENGTHS[-1], "length_capped", {}
    n = max(MIN_LENGTH, _length_floor(inp))
    return n, "length_known", {"n": _num(n)}


def _batch(max_seq_len: int) -> tuple[int, int]:
    size = 1 if max_seq_len >= LONG_LENGTH else 2
    return size, EFFECTIVE_BATCH // size


class _Draft:
    """A decision being worked out: the values, and one explanation per Auto choice, by field."""

    FIELDS = ("model", "method", "pace", "passes", "length", "capacity", "style")

    def __init__(self, inp: AutopilotInput):
        a = inp.advanced
        self.inp = inp
        self.why: dict[str, str] = {}
        self.stepped: list[str] = []

        self.model_id, key = _model(inp)
        if key:
            self.why["model"] = say(key)
        epochs, key = _epochs(inp)
        self.epochs = a.epochs if a.epochs is not None else epochs
        if a.epochs is None:
            self.why["passes"] = say(key)
        length, key, values = _length(inp)
        self.max_seq_len = a.max_seq_len if a.max_seq_len is not None else length
        if a.max_seq_len is None:
            self.why["length"] = say(key, **values)
        self.lora_r = a.lora_rank if a.lora_rank is not None else RANK[inp.effort]
        if a.lora_rank is None:
            self.why["capacity"] = say(f"capacity_{inp.effort}")
        self.set_method(a.method or "qlora", None if a.method else "method_light")
        if inp.style == "preference" and inp.data.format != "preference":
            self.why["style"] = say("preference_without_pairs")

    def set_method(self, method: str, key: str | None) -> None:
        a = self.inp.advanced
        self.method = method
        if key:
            self.why["method"] = say(key)
        self.learning_rate = a.learning_rate if a.learning_rate is not None else RATE[method]
        if a.learning_rate is None:
            self.why["pace"] = say("pace")

    def decision(self) -> Decision:
        batch_size, grad_accum = _batch(self.max_seq_len)
        return Decision(
            model_id=self.model_id,
            method=self.method,
            objective="dpo" if self.inp.data.format == "preference" else "sft",
            epochs=self.epochs,
            max_seq_len=self.max_seq_len,
            lora_r=self.lora_r,
            learning_rate=self.learning_rate,
            batch_size=batch_size,
            grad_accum=grad_accum,
            explanations=[self.why[f] for f in self.FIELDS if f in self.why],
            stepped_down=list(self.stepped),
        )


# --- fitting the budget --------------------------------------------------------------------------------------------


def _try_full_quality(draft: _Draft, fits: Fits | None) -> None:
    """3B (or smaller) + Thorough, with the method on Auto: learn at full quality when the budget allows."""
    inp = draft.inp
    if inp.advanced.method is not None or draft.model_id not in SMALL_MODELS or inp.effort != "thorough":
        return
    draft.set_method("lora", "method_full")
    if fits is not None and not fits(draft.decision()):
        draft.set_method("qlora", "method_light_budget")


def _step_down(draft: _Draft, fits: Fits) -> None:
    """Smaller model (Auto only) -> shorter examples (not below the 95% length) -> fewer passes (not below 1).
    Stops at the first decision that fits; when none does, what is left is the cheapest one."""
    inp, a = draft.inp, draft.inp.advanced

    while inp.model_id == AUTO and draft.model_id in STEP_DOWN_MODEL:
        draft.model_id = STEP_DOWN_MODEL[draft.model_id]
        label = "balanced" if draft.model_id == BALANCED else "small"
        draft.stepped.append(say(f"down_model_{label}"))
        draft.why["model"] = say(f"model_fit_{label}")
        if fits(draft.decision()):
            return

    floor = _length_floor(inp)
    while a.max_seq_len is None:
        shorter = [n for n in LENGTHS if floor <= n < draft.max_seq_len]
        if not shorter:
            break
        old, draft.max_seq_len = draft.max_seq_len, shorter[-1]
        draft.stepped.append(say("down_length", to=_num(draft.max_seq_len), **{"from": _num(old)}))
        draft.why["length"] = say("length_fit", n=_num(draft.max_seq_len))
        if fits(draft.decision()):
            return

    while a.epochs is None and draft.epochs > 1:
        old, draft.epochs = draft.epochs, max(1.0, draft.epochs - 1)
        if draft.epochs == 1:
            draft.stepped.append(say("down_passes_once", **{"from": _num(old)}))
            draft.why["passes"] = say("passes_fit_once")
        else:
            draft.stepped.append(say("down_passes", to=_num(draft.epochs), **{"from": _num(old)}))
            draft.why["passes"] = say("passes_fit", n=_num(draft.epochs))
        if fits(draft.decision()):
            return


def decide(inp: AutopilotInput, fits: Fits | None = None) -> Decision:
    draft = _Draft(inp)
    _try_full_quality(draft, fits)
    if fits is not None and not fits(draft.decision()):
        _step_down(draft, fits)
    return draft.decision()
