"""Cost and settings decisions for a run. The signatures here are the contract the run lifecycle uses;
the bodies are first versions that the estimator task refines (same names, same types).
"""

from dataclasses import dataclass

from tuneflow_api.providers.vast.types import Offer
from tuneflow_api.runs.schemas import Effort, ModelCard


@dataclass(frozen=True)
class TrainPlan:
    epochs: float
    max_seq_len: int
    lora_r: int
    lr: float
    batch_size: int
    grad_accum: int


def training_plan(model: ModelCard, n_examples: int, n_tokens: int, effort: Effort) -> TrainPlan:
    """Hyperparameters for this model, data size and effort (Autopilot's job in M5; simple rules for now)."""
    epochs = {"quick": 1.0, "standard": 3.0 if n_examples < 2000 else 1.0, "thorough": 3.0}[effort]
    return TrainPlan(epochs=epochs, max_seq_len=2048, lora_r=16, lr=2e-4, batch_size=2, grad_accum=4)


def required_vram_gb(model: ModelCard, effort: Effort) -> float:
    """GPU memory needed per GPU for QLoRA training at the plan's sequence length."""
    return model.min_vram_gb


def rank_offers(offers: list[Offer], model: ModelCard, n_tokens: int, effort: Effort) -> list[Offer]:
    """Offers that fit, cheapest expected *total* cost first."""
    need = required_vram_gb(model, effort)
    return sorted((o for o in offers if o.gpu_ram_gb >= need), key=lambda o: o.dph_usd)
