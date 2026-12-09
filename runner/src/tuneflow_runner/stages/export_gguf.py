"""export_gguf: convert the merged model to GGUF with llama.cpp and write an Ollama Modelfile."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.modelfile import read_chat_template, write_modelfile
from tuneflow_runner.redact import Redactor

DEFAULT_LLAMA_CPP_DIR = Path("/opt/llama.cpp")
STDERR_TAIL_CHARS = 2000
# A hung llama.cpp step would keep a paid GPU running: cap each one.
CONVERT_TIMEOUT_S = 2 * 3600.0
QUANTIZE_TIMEOUT_S = 3600.0


def llama_cpp_dir() -> Path:
    """Fixed install location in the runner image; TUNEFLOW_LLAMA_CPP_DIR overrides it for dev."""
    return Path(os.environ.get("TUNEFLOW_LLAMA_CPP_DIR") or DEFAULT_LLAMA_CPP_DIR)


def convert_python(llama: Path) -> str:
    """The Python that runs convert_hf_to_gguf.py.

    llama.cpp pins its own transformers and torch, which clash with the runner's, so the image
    installs its convert requirements into `<llama.cpp>/venv`. Without that venv (local dev),
    the runner's own interpreter is used.
    """
    venv_python = llama / "venv" / "bin" / "python"
    return str(venv_python) if venv_python.exists() else sys.executable


def _run(cmd: list[str], timeout: float, redact: Callable[[str], str] = str) -> None:
    script = len(cmd) > 1 and cmd[1].endswith(".py")
    name = Path(cmd[1] if script else cmd[0]).name
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RunnerError("unknown", f"{name} timed out after {timeout:g} s") from None
    except OSError as exc:
        raise RunnerError("unknown", f"could not start {Path(cmd[0]).name}: {exc}") from exc
    if proc.returncode != 0:
        # Redact before cutting: a cut could split a secret so it no longer matches.
        tail = redact((proc.stderr or proc.stdout or "").strip())[-STDERR_TAIL_CHARS:]
        raise RunnerError("unknown", f"{name} exited with {proc.returncode}: {tail}")


@contextmanager
def convert_source(merged_dir: Path, scratch: Path) -> Iterator[Path]:
    """The folder convert_hf_to_gguf.py should read: merged_dir, or a patched stand-in.

    transformers 5 saves `extra_special_tokens` as a list; the transformers 4.x that llama.cpp
    pins expects a dict and fails to load the tokenizer. Then the convert script reads a
    temporary folder of links to merged_dir's files with that list moved into
    `additional_special_tokens`. merged_dir itself (which is uploaded) is left as saved.
    """
    config_path = merged_dir / "tokenizer_config.json"
    config = json.loads(config_path.read_text("utf-8")) if config_path.exists() else {}
    extra = config.get("extra_special_tokens")
    if not isinstance(extra, list):
        yield merged_dir
        return

    config.pop("extra_special_tokens")
    additional = list(config.get("additional_special_tokens") or [])
    config["additional_special_tokens"] = additional + [t for t in extra if t not in additional]
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    try:
        for item in merged_dir.iterdir():
            if item.name != config_path.name:
                (scratch / item.name).symlink_to(item.resolve())
        (scratch / config_path.name).write_text(json.dumps(config, indent=2), "utf-8")
        yield scratch
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def export_gguf(ctx: RunContext) -> None:
    quants = list(ctx.spec.post.gguf)
    if not quants:
        return
    if ctx.merged_dir is None:
        ctx.reporter.log("Skipping GGUF export: there is no merged model to convert.", "warning")
        return

    llama = llama_cpp_dir()
    redact = Redactor.from_spec(ctx.spec)
    out = ctx.workdir / "gguf"
    out.mkdir(parents=True, exist_ok=True)
    f16 = out / "model-f16.gguf"

    ctx.reporter.log("Converting the model to GGUF (f16)")
    with convert_source(ctx.merged_dir, out / "convert-src") as source:
        _run(
            [
                convert_python(llama),
                str(llama / "convert_hf_to_gguf.py"),
                str(source),
                "--outtype",
                "f16",
                "--outfile",
                str(f16),
            ],
            CONVERT_TIMEOUT_S,
            redact,
        )

    files: list[Path] = []
    for quant in quants:
        if quant == "f16":
            files.append(f16)
            continue
        target = out / f"model-{quant}.gguf"
        ctx.reporter.log(f"Quantizing to {quant}")
        _run(
            [str(llama / "build" / "bin" / "llama-quantize"), str(f16), str(target), quant.upper()],
            QUANTIZE_TIMEOUT_S,
            redact,
        )
        files.append(target)

    if "f16" not in quants:
        f16.unlink(missing_ok=True)

    ctx.gguf_files = files
    for quant, path in zip(quants, files, strict=True):
        ctx.reporter.artifact(
            "gguf", str(path), size_bytes=path.stat().st_size, meta={"quant": quant}
        )

    ctx.modelfile = write_modelfile(out / "Modelfile", files, read_chat_template(ctx.merged_dir))
    ctx.reporter.artifact("modelfile", str(ctx.modelfile), size_bytes=ctx.modelfile.stat().st_size)
