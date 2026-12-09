"""The base models people can pick ("Choose a brain"). Curated: chat-tuned, Unsloth-supported, license-checked."""

from tuneflow_api.runs.schemas import ModelCard

MODELS: list[ModelCard] = [
    ModelCard(
        id="llama-3.2-3b",
        label="Small & cheap",
        hint="Fast and low-cost. Good for focused tasks and small data.",
        hf_id="unsloth/Llama-3.2-3B-Instruct",
        size_b=3.2,
        min_vram_gb=12,
        license="Llama 3.2 Community License",
    ),
    ModelCard(
        id="qwen-2.5-7b",
        label="Balanced",
        hint="A good mix of quality and cost for most projects. Handles many languages.",
        hf_id="unsloth/Qwen2.5-7B-Instruct",
        size_b=7.6,
        min_vram_gb=16,
        license="Apache-2.0",
    ),
    ModelCard(
        id="qwen-2.5-14b",
        label="Smart",
        hint="The best answers. Costs more and takes longer.",
        hf_id="unsloth/Qwen2.5-14B-Instruct",
        size_b=14.8,
        min_vram_gb=24,
        license="Apache-2.0",
    ),
]


def get_model(model_id: str) -> ModelCard | None:
    return next((m for m in MODELS if m.id == model_id), None)
