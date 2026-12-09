"""Cost and settings decisions for a run. The signatures here are the contract the run lifecycle uses.

Rough rules, good enough to pick a GPU and show a price before anything is spent:
- GPU memory = parameters x bytes per parameter for the training method, plus room for the
  working memory of the sequence length, with a 1.2x safety margin (never below the model card's minimum).
- Speed = a table of training speeds by GPU name, falling back to Vast's `dlperf` score.
- Time = text to learn (tokens x passes) / speed, plus 15 minutes to start the machine and download.
"""

from dataclasses import dataclass

from tuneflow_api.providers.vast.types import Offer
from tuneflow_api.runs.schemas import Effort, ModelCard

OVERHEAD_HOURS = 0.25  # booting the machine, pulling the image, downloading the model
VRAM_MARGIN = 1.2
# Bytes of GPU memory per model parameter while training. QLoRA: 4-bit weights (~0.55 B with
# quantisation constants) plus adapters, their gradients and optimizer state.
BYTES_PER_PARAM = {"qlora": 0.75, "lora": 2.2}
# Working memory (activations, buffers) per billion parameters per 1k sequence length, with
# gradient checkpointing on.
ACTIVATION_GB_PER_B_PER_1K = 0.12
CUDA_CONTEXT_GB = 1.5

# Measured-ish training speed (tokens/second) for QLoRA on a 7B model with Unsloth, by GPU name.
# Speed scales roughly with 1/parameters for other sizes.
TOKENS_PER_S_7B: dict[str, float] = {
    "RTX 3060": 550,
    "RTX 3070": 700,
    "RTX 3080": 1000,
    "RTX 3080 Ti": 1100,
    "RTX 3090": 1800,
    "RTX 3090 Ti": 1950,
    "RTX 4070 Ti": 1300,
    "RTX 4080": 2100,
    "RTX 4080S": 2200,
    "RTX 4090": 3000,
    "RTX 4090D": 2700,
    "RTX 5080": 2600,
    "RTX 5090": 4300,
    "RTX A4000": 800,
    "RTX A4500": 1000,
    "RTX A5000": 1300,
    "RTX A6000": 1900,
    "RTX 6000Ada": 3100,
    "A10": 1100,
    "A40": 1900,
    "L4": 800,
    "L40": 2900,
    "L40S": 3300,
    "Tesla V100": 1000,
    "A100 PCIE": 3600,
    "A100 SXM4": 4100,
    "A100X": 3800,
    "H100 PCIE": 5600,
    "H100 SXM": 7000,
    "H100 NVL": 6400,
    "H200": 7600,
}
TOKENS_PER_S_PER_DLPERF_7B = 40.0  # RTX 4090 scores ~75 dlperf -> ~3000 tokens/s
FALLBACK_TOKENS_PER_S_7B = 600.0  # unknown GPU with no score: assume a slow one


@dataclass(frozen=True)
class TrainPlan:
    epochs: float
    max_seq_len: int
    lora_r: int
    lr: float
    batch_size: int
    grad_accum: int


def training_method(effort: Effort) -> str:
    """Every effort trains with QLoRA for now; full-precision LoRA arrives with Autopilot (M5)."""
    return "qlora"


def training_plan(model: ModelCard, n_examples: int, n_tokens: int, effort: Effort) -> TrainPlan:
    """Hyperparameters for this model, data size and effort (Autopilot's job in M5; simple rules for now)."""
    epochs = {"quick": 1.0, "standard": 3.0 if n_examples < 2000 else 1.0, "thorough": 3.0}[effort]
    return TrainPlan(epochs=epochs, max_seq_len=2048, lora_r=16, lr=2e-4, batch_size=2, grad_accum=4)


def required_vram_gb(model: ModelCard, effort: Effort) -> float:
    """GPU memory needed per GPU for QLoRA training at the plan's sequence length."""
    seq_k = 2048 / 1024
    weights = model.size_b * BYTES_PER_PARAM[training_method(effort)]
    activations = model.size_b * ACTIVATION_GB_PER_B_PER_1K * seq_k
    need = (weights + activations + CUDA_CONTEXT_GB) * VRAM_MARGIN
    return round(max(model.min_vram_gb, need), 1)


def gpu_tokens_per_second(offer: Offer, model: ModelCard) -> float:
    """Expected training speed of this machine for this model."""
    base = TOKENS_PER_S_7B.get(offer.gpu_name)
    if base is None:
        base = offer.dlperf * TOKENS_PER_S_PER_DLPERF_7B if offer.dlperf else FALLBACK_TOKENS_PER_S_7B
    return max(base, 1.0) * 7.0 / max(model.size_b, 0.5)


def expected_hours(offer: Offer, model: ModelCard, n_tokens: int, epochs: float) -> float:
    """Wall-clock hours rented: training time plus start-up overhead."""
    return n_tokens * epochs / gpu_tokens_per_second(offer, model) / 3600 + OVERHEAD_HOURS


def rank_offers(
    offers: list[Offer], model: ModelCard, n_tokens: int, effort: Effort, *, epochs: float | None = None
) -> list[Offer]:
    """Offers that fit, cheapest expected *total* cost first.

    `epochs` defaults to the effort's largest number of passes (the exact one depends on the number
    of examples, which the caller may pass).
    """
    need = required_vram_gb(model, effort)
    if epochs is None:
        epochs = training_plan(model, 0, n_tokens, effort).epochs

    def total(o: Offer) -> tuple[float, float]:
        return (o.dph_usd * expected_hours(o, model, n_tokens, epochs), o.dph_usd)

    return sorted((o for o in offers if o.gpu_ram_gb >= need), key=total)
