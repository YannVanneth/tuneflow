"""Cost and settings decisions for a run. The signatures here are the contract the run lifecycle uses.

Rough rules, good enough to pick a GPU and show a price before anything is spent:
- GPU memory = parameters x bytes per parameter for the training method, plus room for the
  working memory of the sequence length, with a 1.2x safety margin (never below the model card's minimum).
- Speed = a table of training speeds by GPU name, falling back to Vast's `dlperf` score.
- Text size = tokens counted by kind of character: Latin text ~4 characters per token, Khmer and other
  scripts ~1.5 (a chars/4 count undercounted Khmer 2-4x).
- Time = every phase the machine is rented for (run_phases): pulling the runner image, downloading and
  loading the model, training (text x passes / speed), checking, merging + GGUF, and uploading the results.
- Money = price per hour x hours, plus Vast's per-GB internet charges for the downloads and uploads.
"""

import re
from dataclasses import dataclass

from tuneflow_api.autopilot import Decision, Speed
from tuneflow_api.providers.vast.types import Offer
from tuneflow_api.runs.schemas import Effort, ModelCard

# What a price is worked out for: Autopilot's decision (M5), or only an effort (M3 callers and runs created before
# M5, which train with QLoRA at a 2,048 length).
Plan = Effort | Decision

# --- time on the rented machine, by phase ---
IMAGE_PULL_HOURS = 10 / 60  # pulling the runner image onto a fresh machine
RUNNER_IMAGE_GB = 8.0  # its size, for the internet charge
MODEL_LOAD_MINUTES = (3.0, 0.3)  # loading the model: fixed + per billion parameters
DOWNLOAD_EFFICIENCY = 0.5  # real downloads reach about half of a machine's advertised speed
MIN_DOWNLOAD_MBPS = 100.0
EVAL_SPLIT = 0.05  # share of the examples held out for checking (JobSpec data.eval_split)
EVAL_SPEED_FACTOR = 3.0  # scoring runs ~3x faster than training on the same text
COMPARE_QUESTIONS = 10  # before/after answers, planned for even when the run has none
COMPARE_ANSWER_TOKENS = 256
GENERATE_TOKENS_PER_S_7B = 30.0  # writing answers, one at a time, 7B model
MERGE_GGUF_MINUTES = (3.0, 1.2)  # merge + GGUF conversion: fixed + per billion parameters
UPLOAD_GB_PER_HOUR = 0.05 * 3600  # an assumed 50 MB/s to the saving destination
# Sizes of what is downloaded and saved, in GB per billion parameters.
MODEL_GB_PER_B = 2.0  # 16-bit weights: the base model download and the merged copy
GGUF_GB_PER_B = 1.07  # the largest offered quantisation (q8_0), to stay on the safe side
ADAPTER_GB = 0.3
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
# Interruptible machines can be taken back mid-run; add 15% expected cost/time overhead for checkpoint restarts.
INTERRUPTIBLE_RESTART_OVERHEAD = 1.15


@dataclass(frozen=True)
class TrainPlan:
    epochs: float
    max_seq_len: int
    lora_r: int
    lr: float
    batch_size: int
    grad_accum: int
    method: str = "qlora"
    objective: str | None = None  # None = from the data format (preference data -> dpo)


def training_method(plan: Plan) -> str:
    """QLoRA, unless Autopilot decided otherwise."""
    return plan.method if isinstance(plan, Decision) else "qlora"


def training_plan(model: ModelCard, n_examples: int, n_tokens: int, plan: Plan) -> TrainPlan:
    """Hyperparameters: Autopilot's decision as it is, or the M3 rules for a bare effort."""
    if isinstance(plan, Decision):
        return TrainPlan(epochs=plan.epochs, max_seq_len=plan.max_seq_len, lora_r=plan.lora_r,
                         lr=plan.learning_rate, batch_size=plan.batch_size, grad_accum=plan.grad_accum,
                         method=plan.method, objective=plan.objective)
    epochs = {"quick": 1.0, "standard": 3.0 if n_examples < 2000 else 1.0, "thorough": 3.0}[plan]
    return TrainPlan(epochs=epochs, max_seq_len=2048, lora_r=16, lr=2e-4, batch_size=2, grad_accum=4)


def required_vram_gb(model: ModelCard, plan: Plan) -> float:
    """GPU memory needed per GPU for training with the plan's method at its sequence length."""
    seq_k = (plan.max_seq_len if isinstance(plan, Decision) else 2048) / 1024
    weights = model.size_b * BYTES_PER_PARAM[training_method(plan)]
    activations = model.size_b * ACTIVATION_GB_PER_B_PER_1K * seq_k
    need = (weights + activations + CUDA_CONTEXT_GB) * VRAM_MARGIN
    return round(max(model.min_vram_gb, need), 1)


def gpu_tokens_per_second(offer: Offer, model: ModelCard) -> float:
    """Expected training speed of this machine for this model."""
    base = TOKENS_PER_S_7B.get(offer.gpu_name)
    if base is None:
        base = offer.dlperf * TOKENS_PER_S_PER_DLPERF_7B if offer.dlperf else FALLBACK_TOKENS_PER_S_7B
    return max(base, 1.0) * 7.0 / max(model.size_b, 0.5)


_NON_LATIN = re.compile(r"[^\u0000-\u024f]")
LATIN_CHARS_PER_TOKEN = 4.0
OTHER_CHARS_PER_TOKEN = 1.5


def count_tokens(text: str) -> float:
    """Rough tokens in this text: Latin characters (ASCII, accents, punctuation, digits) at ~4 per token,
    every other script (Khmer, Thai, Chinese, ...) at ~1.5. Mixed text is summed per kind of character."""
    other = len(_NON_LATIN.findall(text))
    return (len(text) - other) / LATIN_CHARS_PER_TOKEN + other / OTHER_CHARS_PER_TOKEN


def model_download_gb(model: ModelCard) -> float:
    return model.size_b * MODEL_GB_PER_B


def result_gb(model: ModelCard) -> float:
    """What is uploaded at the end: the merged model, the GGUF file and the adapter."""
    return model.size_b * (MODEL_GB_PER_B + GGUF_GB_PER_B) + ADAPTER_GB


def download_gb(model: ModelCard) -> float:
    """What the machine downloads: the runner image and the base model."""
    return RUNNER_IMAGE_GB + model_download_gb(model)


def transfer_usd(offer: Offer, model: ModelCard) -> float:
    """Vast's internet charges for this run on this machine (some hosts bill per GB in and out)."""
    return (download_gb(model) * offer.inet_down_cost_per_gb
            + result_gb(model) * offer.inet_up_cost_per_gb)


@dataclass(frozen=True)
class RunPhases:
    """Hours the machine is rented for, by phase."""

    boot_hours: float  # pulling the image, downloading and loading the model
    train_hours: float
    check_hours: float  # evaluate + before/after compare
    export_hours: float  # merge + GGUF
    save_hours: float  # uploading the results

    @property
    def total_hours(self) -> float:
        return self.boot_hours + self.train_hours + self.check_hours + self.export_hours + self.save_hours


def run_phases(offer: Offer, model: ModelCard, *, n_tokens: int, epochs: float) -> RunPhases:
    tps = gpu_tokens_per_second(offer, model)
    mbps = max(offer.inet_down_mbps * DOWNLOAD_EFFICIENCY, MIN_DOWNLOAD_MBPS)
    download_h = model_download_gb(model) * 8000 / mbps / 3600
    load_h = (MODEL_LOAD_MINUTES[0] + MODEL_LOAD_MINUTES[1] * model.size_b) / 60
    eval_h = n_tokens * EVAL_SPLIT / (tps * EVAL_SPEED_FACTOR) / 3600
    generate_tps = GENERATE_TOKENS_PER_S_7B * 7.0 / max(model.size_b, 0.5)
    compare_h = COMPARE_QUESTIONS * 2 * COMPARE_ANSWER_TOKENS / generate_tps / 3600
    return RunPhases(
        boot_hours=IMAGE_PULL_HOURS + download_h + load_h,
        train_hours=n_tokens * epochs / tps / 3600,
        check_hours=eval_h + compare_h,
        export_hours=(MERGE_GGUF_MINUTES[0] + MERGE_GGUF_MINUTES[1] * model.size_b) / 60,
        save_hours=result_gb(model) / UPLOAD_GB_PER_HOUR,
    )


def expected_hours(offer: Offer, model: ModelCard, n_tokens: int, epochs: float) -> float:
    """Wall-clock hours rented, every phase included (plus expected restart overhead for interruptible offers)."""
    factor = INTERRUPTIBLE_RESTART_OVERHEAD if offer.interruptible else 1.0
    return run_phases(offer, model, n_tokens=n_tokens, epochs=epochs).total_hours * factor


def expected_usd(offer: Offer, model: ModelCard, n_tokens: int, epochs: float) -> float:
    """Expected total: the hourly price for every phase, plus internet charges (with restart overhead if interruptible)."""
    factor = INTERRUPTIBLE_RESTART_OVERHEAD if offer.interruptible else 1.0
    base = offer.dph_usd * run_phases(offer, model, n_tokens=n_tokens, epochs=epochs).total_hours + transfer_usd(offer, model)
    return base * factor


def rank_offers(
    offers: list[Offer], model: ModelCard, n_tokens: int, plan: Plan, *, epochs: float | None = None,
    speed: Speed = "cheapest",
) -> list[Offer]:
    """Offers that fit, best first for the person's speed choice: the lowest expected *total* cost ("cheapest"),
    the fewest hours ("fastest"), or the lowest cost x hours^0.5 ("balanced").

    `epochs` defaults to the plan's number of passes (for a bare effort, its largest; the exact one depends on
    the number of examples, which the caller may pass).
    """
    need = required_vram_gb(model, plan)
    if epochs is None:
        epochs = training_plan(model, 0, n_tokens, plan).epochs

    def key(o: Offer) -> tuple[float, float]:
        usd = expected_usd(o, model, n_tokens, epochs)
        if speed == "cheapest":
            return (usd, o.dph_usd)
        hours = expected_hours(o, model, n_tokens, epochs)
        return (hours, usd) if speed == "fastest" else (usd * hours**0.5, usd)

    return sorted((o for o in offers if o.gpu_ram_gb >= need), key=key)
