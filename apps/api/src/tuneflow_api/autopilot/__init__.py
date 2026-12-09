"""Autopilot: a deterministic rules engine that picks the model, method and training settings from the goal, the
data and the budget, and explains every choice in one plain sentence (M5).

`decide()` is used by the estimate, by run creation and by the project canvas check, so the price people see is
the price of what runs. Its rules are in rules.py.
"""

from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, Field

Effort = Literal["quick", "standard", "thorough"]  # the "Teach" effort slider
TeachStyle = Literal["facts", "preference"]  # "Learn facts & answers" (SFT) / "Prefer better answers" (DPO)
Speed = Literal["cheapest", "balanced", "fastest"]
Method = Literal["qlora", "lora"]
GgufQuant = Literal["q4_k_m", "q5_k_m", "q8_0"]
AUTO = "auto"


class AdvancedSettings(BaseModel):
    """Technical overrides from "Advanced settings". None means Auto."""

    method: Method | None = None
    epochs: float | None = Field(default=None, ge=0.5, le=10)
    learning_rate: float | None = Field(default=None, ge=1e-6, le=1e-3)
    lora_rank: int | None = Field(default=None, ge=4, le=128)
    max_seq_len: int | None = Field(default=None, ge=512, le=8192)
    allow_interruptible: bool = False


class DataStats(BaseModel):
    n_examples: int
    n_tokens: int
    p95_example_tokens: int | None = None  # length of a long example; None = unknown
    non_latin_share: float = 0.0  # 0..1 share of characters outside Latin scripts (e.g. Khmer)
    format: Literal["chat", "instruction", "preference"] = "chat"


class AutopilotInput(BaseModel):
    goal: str | None = None  # a GoalId or "custom"; None when unknown
    model_id: str = AUTO  # "auto" or a catalog id
    effort: Effort = "standard"
    style: TeachStyle = "facts"
    speed: Speed = "cheapest"
    budget_usd: float  # the most this run may spend: min(the run's cap, the monthly budget left)
    data: DataStats
    advanced: AdvancedSettings = AdvancedSettings()


class Decision(BaseModel):
    model_id: str  # a catalog id, never "auto"
    method: Method
    objective: Literal["sft", "dpo"]
    engine: Literal["unsloth"] = "unsloth"
    epochs: float
    max_seq_len: int
    lora_r: int
    learning_rate: float
    batch_size: int
    grad_accum: int
    explanations: list[str]  # one plain sentence per Auto choice, e.g. "Using a small model because ..."
    stepped_down: list[str] = []  # plain sentences for what was reduced to fit the budget


# fits(decision) -> True when the decision's pessimistic cost fits the budget (the caller prices it with GPU offers).
Fits = Callable[[Decision], bool]


def decide(inp: AutopilotInput, fits: Fits | None = None) -> Decision:
    """The model, method and settings for this input. Same input (and same `fits` answers) -> same decision.
    The rules live in autopilot/rules.py; tests/test_autopilot_rules.py holds their golden cases."""
    from tuneflow_api.autopilot import rules

    return rules.decide(inp, fits)
