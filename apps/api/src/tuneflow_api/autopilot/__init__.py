"""Autopilot: a deterministic rules engine that picks the model, method and training settings from the goal, the
data and the budget, and explains every choice in one plain sentence (M5).

`decide()` below is the REFERENCE version (the same simple rules M3 used), kept so other code can be written against
the contract. Task 2 of the M5 plan replaces its body with the real rules and golden tests; the signature, the input
and the output shapes stay as they are.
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
    """The model, method and settings for this input. Same input (and same `fits` answers) -> same decision."""
    a = inp.advanced
    model_id = inp.model_id if inp.model_id != AUTO else "llama-3.2-3b"
    epochs = {"quick": 1.0, "standard": 3.0 if inp.data.n_examples < 2000 else 1.0, "thorough": 3.0}[inp.effort]
    return Decision(
        model_id=model_id,
        method=a.method or "qlora",
        objective="dpo" if inp.style == "preference" or inp.data.format == "preference" else "sft",
        epochs=a.epochs or epochs,
        max_seq_len=a.max_seq_len or 2048,
        lora_r=a.lora_rank or 16,
        learning_rate=a.learning_rate or 2e-4,
        batch_size=2,
        grad_accum=4,
        explanations=[],
    )
