"""Ollama Modelfile for the exported GGUF.

Ollama templates are Go templates while Hugging Face chat templates are Jinja, so the two cannot
be translated in general. Instead we recognise the common chat formats by their special tokens
and emit the matching Ollama template; for anything else the Modelfile has no TEMPLATE and Ollama
falls back to the template embedded in the GGUF metadata.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class _Format:
    markers: tuple[str, ...]
    template: str
    stops: tuple[str, ...]


_FORMATS: tuple[_Format, ...] = (
    _Format(
        markers=("<|start_header_id|>", "<|eot_id|>"),
        template=(
            "{{ if .System }}<|start_header_id|>system<|end_header_id|>\n\n"
            "{{ .System }}<|eot_id|>{{ end }}"
            "{{ if .Prompt }}<|start_header_id|>user<|end_header_id|>\n\n"
            "{{ .Prompt }}<|eot_id|>{{ end }}"
            "<|start_header_id|>assistant<|end_header_id|>\n\n"
            "{{ .Response }}<|eot_id|>"
        ),
        stops=("<|eot_id|>", "<|start_header_id|>"),
    ),
    _Format(
        markers=("<|im_start|>", "<|im_end|>"),
        template=(
            "{{ if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{ end }}"
            "{{ if .Prompt }}<|im_start|>user\n{{ .Prompt }}<|im_end|>\n{{ end }}"
            "<|im_start|>assistant\n{{ .Response }}<|im_end|>\n"
        ),
        stops=("<|im_end|>", "<|im_start|>"),
    ),
    _Format(
        markers=("<start_of_turn>", "<end_of_turn>"),
        template=(
            "<start_of_turn>user\n{{ if .System }}{{ .System }}\n\n{{ end }}"
            "{{ .Prompt }}<end_of_turn>\n<start_of_turn>model\n{{ .Response }}<end_of_turn>\n"
        ),
        stops=("<end_of_turn>",),
    ),
    _Format(
        markers=("<|user|>", "<|assistant|>", "<|end|>"),
        template=(
            "{{ if .System }}<|system|>\n{{ .System }}<|end|>\n{{ end }}"
            "{{ if .Prompt }}<|user|>\n{{ .Prompt }}<|end|>\n{{ end }}"
            "<|assistant|>\n{{ .Response }}<|end|>\n"
        ),
        stops=("<|end|>", "<|user|>", "<|assistant|>"),
    ),
    _Format(
        markers=("[INST]", "[/INST]"),
        template="[INST] {{ if .System }}{{ .System }}\n\n{{ end }}{{ .Prompt }} [/INST]{{ .Response }}",
        stops=("[INST]", "[/INST]"),
    ),
)


def _detect(chat_template: str | None) -> _Format | None:
    if not chat_template:
        return None
    for fmt in _FORMATS:
        if all(m in chat_template for m in fmt.markers):
            return fmt
    return None


def build_modelfile(gguf_name: str, chat_template: str | None) -> str:
    lines = [f"FROM ./{gguf_name}"]
    fmt = _detect(chat_template)
    if fmt is not None:
        lines += ["", f'TEMPLATE """{fmt.template}"""', ""]
        lines += [f'PARAMETER stop "{stop}"' for stop in fmt.stops]
    return "\n".join(lines) + "\n"


def write_modelfile(path: Path, gguf_files: list[Path], chat_template: str | None) -> Path:
    """Write a Modelfile next to the GGUF files, pointing at the first (preferred) quant."""
    if not gguf_files:
        raise ValueError("write_modelfile needs at least one GGUF file")
    path.write_text(build_modelfile(gguf_files[0].name, chat_template))
    return path


def read_chat_template(model_dir: Path) -> str | None:
    """The chat template a saved model ships: chat_template.jinja (newer) or tokenizer_config."""
    jinja = model_dir / "chat_template.jinja"
    if jinja.is_file():
        return jinja.read_text()
    config = model_dir / "tokenizer_config.json"
    if config.is_file():
        try:
            template = json.loads(config.read_text()).get("chat_template")
        except (json.JSONDecodeError, AttributeError):
            return None
        if isinstance(template, list):  # [{"name": "default", "template": ...}, ...]
            named = {t.get("name"): t.get("template") for t in template if isinstance(t, dict)}
            template = named.get("default")
        return template if isinstance(template, str) else None
    return None
