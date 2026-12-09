"""export_gguf: convert the merged model to GGUF with llama.cpp and write an Ollama Modelfile."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.modelfile import read_chat_template, write_modelfile

DEFAULT_LLAMA_CPP_DIR = Path("/opt/llama.cpp")
STDERR_TAIL_CHARS = 2000


def llama_cpp_dir() -> Path:
    """Fixed install location in the runner image; TUNEFLOW_LLAMA_CPP_DIR overrides it for dev."""
    return Path(os.environ.get("TUNEFLOW_LLAMA_CPP_DIR") or DEFAULT_LLAMA_CPP_DIR)


def _run(cmd: list[str]) -> None:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except OSError as exc:
        raise RunnerError("unknown", f"could not start {Path(cmd[0]).name}: {exc}") from exc
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip()[-STDERR_TAIL_CHARS:]
        name = Path(cmd[1] if cmd[0] == sys.executable else cmd[0]).name
        raise RunnerError("unknown", f"{name} exited with {proc.returncode}: {tail}")


def export_gguf(ctx: RunContext) -> None:
    quants = list(ctx.spec.post.gguf)
    if not quants:
        return
    if ctx.merged_dir is None:
        ctx.reporter.log("Skipping GGUF export: there is no merged model to convert.", "warning")
        return

    llama = llama_cpp_dir()
    out = ctx.workdir / "gguf"
    out.mkdir(parents=True, exist_ok=True)
    f16 = out / "model-f16.gguf"

    ctx.reporter.log("Converting the model to GGUF (f16)")
    _run(
        [
            sys.executable,
            str(llama / "convert_hf_to_gguf.py"),
            str(ctx.merged_dir),
            "--outtype",
            "f16",
            "--outfile",
            str(f16),
        ]
    )

    files: list[Path] = []
    for quant in quants:
        if quant == "f16":
            files.append(f16)
            continue
        target = out / f"model-{quant}.gguf"
        ctx.reporter.log(f"Quantizing to {quant}")
        _run(
            [str(llama / "build" / "bin" / "llama-quantize"), str(f16), str(target), quant.upper()]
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
