import json
import subprocess
import sys
from pathlib import Path

import pytest

from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec
from tuneflow_runner.stages import export_gguf as export_mod
from tuneflow_runner.stages import merge as merge_mod

FIXTURES = Path(__file__).parent / "fixtures" / "export"


class FakeReporter:
    def __init__(self):
        self.events = []

    def status(self, status, message=""):
        self.events.append(("status", status, message))

    def log(self, line, level="info"):
        self.events.append(("log", line, level))

    def metric(self, step, **values):
        self.events.append(("metric", step, values))

    def artifact(self, kind, uri, size_bytes=None, meta=None):
        self.events.append(("artifact", kind, uri, size_bytes, meta))

    def failure(self, code, detail):
        self.events.append(("failure", code, detail))

    def artifacts(self, kind=None):
        return [e for e in self.events if e[0] == "artifact" and (kind is None or e[1] == kind)]


def make_ctx(tmp_path, **post):
    data = json.loads((FIXTURES / "spec.json").read_text())
    data["post"].update(post)
    ctx = RunContext(spec=JobSpec.model_validate(data), workdir=tmp_path, reporter=FakeReporter())
    merged = tmp_path / "merged"
    merged.mkdir()
    (merged / "config.json").write_text("{}")
    (merged / "chat_template.jinja").write_text((FIXTURES / "chatml_template.jinja").read_text())
    ctx.merged_dir = merged
    return ctx


class FakeRun:
    """Stands in for subprocess.run: records commands and creates the --outfile/output files."""

    def __init__(self, fail_on=None, stderr="boom"):
        self.calls = []
        self.fail_on = fail_on
        self.stderr = stderr

    def __call__(self, cmd, **kwargs):
        self.calls.append([str(c) for c in cmd])
        if self.fail_on and self.fail_on in " ".join(str(c) for c in cmd):
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr=self.stderr)
        if "--outfile" in cmd:
            Path(cmd[cmd.index("--outfile") + 1]).write_bytes(b"GGUF-f16")
        else:  # llama-quantize <in> <out> <TYPE>
            Path(cmd[2]).write_bytes(b"GGUF-" + str(cmd[3]).encode())
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")


@pytest.fixture
def llama_dir(monkeypatch, tmp_path):
    d = tmp_path / "llama.cpp"
    monkeypatch.setenv("TUNEFLOW_LLAMA_CPP_DIR", str(d))
    return d


def test_llama_cpp_dir_defaults_to_opt(monkeypatch):
    monkeypatch.delenv("TUNEFLOW_LLAMA_CPP_DIR", raising=False)
    assert export_mod.llama_cpp_dir() == Path("/opt/llama.cpp")


def test_gguf_commands_built_for_each_quant(tmp_path, monkeypatch, llama_dir):
    ctx = make_ctx(tmp_path, gguf=["q4_k_m", "q8_0"])
    fake = FakeRun()
    monkeypatch.setattr(export_mod.subprocess, "run", fake)

    export_mod.export_gguf(ctx)

    out = tmp_path / "gguf"
    assert fake.calls[0] == [
        sys.executable,
        str(llama_dir / "convert_hf_to_gguf.py"),
        str(ctx.merged_dir),
        "--outtype",
        "f16",
        "--outfile",
        str(out / "model-f16.gguf"),
    ]
    quantize = str(llama_dir / "build" / "bin" / "llama-quantize")
    assert fake.calls[1] == [
        quantize,
        str(out / "model-f16.gguf"),
        str(out / "model-q4_k_m.gguf"),
        "Q4_K_M",
    ]
    assert fake.calls[2] == [
        quantize,
        str(out / "model-f16.gguf"),
        str(out / "model-q8_0.gguf"),
        "Q8_0",
    ]
    assert ctx.gguf_files == [out / "model-q4_k_m.gguf", out / "model-q8_0.gguf"]
    gguf_events = ctx.reporter.artifacts("gguf")
    assert [e[4]["quant"] for e in gguf_events] == ["q4_k_m", "q8_0"]
    assert ctx.modelfile == out / "Modelfile"
    assert ctx.reporter.artifacts("modelfile")


def test_f16_removed_unless_requested(tmp_path, monkeypatch, llama_dir):
    ctx = make_ctx(tmp_path, gguf=["q4_k_m"])
    monkeypatch.setattr(export_mod.subprocess, "run", FakeRun())
    export_mod.export_gguf(ctx)
    assert not (tmp_path / "gguf" / "model-f16.gguf").exists()
    assert (tmp_path / "gguf" / "model-q4_k_m.gguf").exists()


def test_f16_kept_when_requested_and_not_quantized(tmp_path, monkeypatch, llama_dir):
    ctx = make_ctx(tmp_path, gguf=["f16", "q4_k_m"])
    fake = FakeRun()
    monkeypatch.setattr(export_mod.subprocess, "run", fake)
    export_mod.export_gguf(ctx)
    out = tmp_path / "gguf"
    assert len(fake.calls) == 2  # convert + one quantize, never "quantize to F16"
    assert ctx.gguf_files == [out / "model-f16.gguf", out / "model-q4_k_m.gguf"]
    assert (out / "model-f16.gguf").exists()
    assert "FROM ./model-f16.gguf" in ctx.modelfile.read_text()


def test_nonzero_exit_raises_unknown_with_stderr_tail(tmp_path, monkeypatch, llama_dir):
    ctx = make_ctx(tmp_path, gguf=["q4_k_m"])
    noise = "x" * 5000 + "\nerror: unknown architecture"
    monkeypatch.setattr(
        export_mod.subprocess, "run", FakeRun(fail_on="llama-quantize", stderr=noise)
    )
    with pytest.raises(RunnerError) as exc:
        export_mod.export_gguf(ctx)
    assert exc.value.code == "unknown"
    assert exc.value.detail.endswith("error: unknown architecture")
    assert len(exc.value.detail) < 2500


def test_missing_tool_raises_unknown(tmp_path, monkeypatch, llama_dir):
    ctx = make_ctx(tmp_path, gguf=["q4_k_m"])

    def missing(cmd, **kwargs):
        raise FileNotFoundError(2, "No such file or directory", cmd[0])

    monkeypatch.setattr(export_mod.subprocess, "run", missing)
    with pytest.raises(RunnerError) as exc:
        export_mod.export_gguf(ctx)
    assert exc.value.code == "unknown"


def test_no_quants_requested_skips_export(tmp_path, monkeypatch, llama_dir):
    ctx = make_ctx(tmp_path, gguf=[])
    fake = FakeRun()
    monkeypatch.setattr(export_mod.subprocess, "run", fake)
    export_mod.export_gguf(ctx)
    assert fake.calls == []
    assert ctx.gguf_files == [] and ctx.modelfile is None


def test_without_merged_model_export_is_skipped_with_warning(tmp_path, monkeypatch, llama_dir):
    ctx = make_ctx(tmp_path, gguf=["q4_k_m"])
    ctx.merged_dir = None
    fake = FakeRun()
    monkeypatch.setattr(export_mod.subprocess, "run", fake)
    export_mod.export_gguf(ctx)
    assert fake.calls == []
    assert any(e[0] == "log" and e[2] == "warning" for e in ctx.reporter.events)


# --- merge -------------------------------------------------------------------------------


class FakeEngine:
    name = "fake"

    def __init__(self):
        self.merged_into = None

    def merge(self, ctx, out_dir):
        self.merged_into = out_dir
        out_dir.mkdir(parents=True)
        (out_dir / "model.safetensors").write_bytes(b"x" * 10)
        return out_dir


def test_merge_calls_engine_and_emits_artifact(tmp_path):
    ctx = make_ctx(tmp_path)
    ctx.merged_dir = None
    ctx.adapter_dir = tmp_path / "adapter"
    ctx.engine = FakeEngine()
    merge_mod.merge(ctx)
    assert ctx.engine.merged_into == tmp_path / "merged-model"
    assert ctx.merged_dir == tmp_path / "merged-model"
    [art] = ctx.reporter.artifacts("merged")
    assert art[2] == str(tmp_path / "merged-model") and art[3] == 10


def test_merge_skipped_when_not_requested(tmp_path):
    ctx = make_ctx(tmp_path, merge=False)
    ctx.merged_dir = None
    ctx.engine = FakeEngine()
    merge_mod.merge(ctx)
    assert ctx.engine.merged_into is None and ctx.merged_dir is None


def test_merge_of_full_finetune_reuses_trained_model(tmp_path):
    ctx = make_ctx(tmp_path)
    ctx.spec.method.type = "full"
    ctx.merged_dir = None
    ctx.adapter_dir = tmp_path / "merged"  # the full model the engine saved
    ctx.engine = FakeEngine()
    merge_mod.merge(ctx)
    assert ctx.engine.merged_into is None
    assert ctx.merged_dir == tmp_path / "merged"
    assert ctx.reporter.artifacts("merged")


def test_merge_without_engine_is_unknown_error(tmp_path):
    ctx = make_ctx(tmp_path)
    ctx.merged_dir = None
    with pytest.raises(RunnerError) as exc:
        merge_mod.merge(ctx)
    assert exc.value.code == "unknown"


def test_convert_runs_with_llama_cpp_venv_python_when_present(tmp_path, monkeypatch, llama_dir):
    """Regression (runner image): llama.cpp pins its own transformers/torch, so the image puts
    its convert requirements in /opt/llama.cpp/venv; the runner's env must not be used."""
    venv_python = llama_dir / "venv" / "bin" / "python"
    venv_python.parent.mkdir(parents=True)
    venv_python.write_text("")
    ctx = make_ctx(tmp_path, gguf=["q8_0"])
    fake = FakeRun()
    monkeypatch.setattr(export_mod.subprocess, "run", fake)

    export_mod.export_gguf(ctx)

    assert fake.calls[0][:2] == [str(venv_python), str(llama_dir / "convert_hf_to_gguf.py")]


def test_convert_failure_names_the_script(tmp_path, monkeypatch, llama_dir):
    venv_python = llama_dir / "venv" / "bin" / "python"
    venv_python.parent.mkdir(parents=True)
    venv_python.write_text("")
    ctx = make_ctx(tmp_path, gguf=["q8_0"])
    monkeypatch.setattr(export_mod.subprocess, "run", FakeRun(fail_on="convert_hf_to_gguf"))
    with pytest.raises(RunnerError) as exc:
        export_mod.export_gguf(ctx)
    assert exc.value.detail.startswith("convert_hf_to_gguf.py exited with 1")


def test_convert_reads_a_tokenizer_config_its_transformers_understands(
    tmp_path, monkeypatch, llama_dir
):
    """Regression (smoke test): transformers 5 saves extra_special_tokens as a list, which the
    transformers 4.x that llama.cpp pins rejects. Convert from a patched copy; the merged
    model itself (which is uploaded) stays as saved."""
    ctx = make_ctx(tmp_path, gguf=["q8_0"])
    original = {"tokenizer_class": "GPT2Tokenizer", "extra_special_tokens": ["<a>", "<b>"],
                "additional_special_tokens": ["<a>", "<c>"]}
    (ctx.merged_dir / "tokenizer_config.json").write_text(json.dumps(original))
    (ctx.merged_dir / "model.safetensors").write_bytes(b"weights")
    seen = {}
    fake = FakeRun()

    def run(cmd, **kwargs):
        if "--outfile" in cmd:
            src = Path(cmd[2])
            seen["config"] = json.loads((src / "tokenizer_config.json").read_text())
            seen["weights"] = (src / "model.safetensors").read_bytes()
            seen["src"] = src
        return fake(cmd, **kwargs)

    monkeypatch.setattr(export_mod.subprocess, "run", run)
    export_mod.export_gguf(ctx)

    assert "extra_special_tokens" not in seen["config"]
    assert seen["config"]["additional_special_tokens"] == ["<a>", "<c>", "<b>"]
    assert seen["weights"] == b"weights"
    assert seen["src"] != ctx.merged_dir and not seen["src"].exists()
    assert json.loads((ctx.merged_dir / "tokenizer_config.json").read_text()) == original


def test_convert_uses_merged_dir_directly_when_no_patch_is_needed(tmp_path, monkeypatch, llama_dir):
    ctx = make_ctx(tmp_path, gguf=["q8_0"])
    (ctx.merged_dir / "tokenizer_config.json").write_text('{"extra_special_tokens": {}}')
    fake = FakeRun()
    monkeypatch.setattr(export_mod.subprocess, "run", fake)
    export_mod.export_gguf(ctx)
    assert fake.calls[0][2] == str(ctx.merged_dir)


def test_stderr_is_redacted_before_it_is_cut(tmp_path, monkeypatch, llama_dir, no_secret_part):
    secret = "cb_" + "S3CRETVALUE" * 4
    monkeypatch.setenv("TF_CALLBACK_TOKEN", secret)
    ctx = make_ctx(tmp_path, gguf=["q4_k_m"])
    # The secret straddles the start of the kept stderr tail.
    tail = export_mod.STDERR_TAIL_CHARS
    noise = "x" * 3000 + secret + "y" * (tail - 20)
    monkeypatch.setattr(
        export_mod.subprocess, "run", FakeRun(fail_on="llama-quantize", stderr=noise)
    )
    with pytest.raises(RunnerError) as exc:
        export_mod.export_gguf(ctx)
    no_secret_part(secret, exc.value.detail)


def test_llama_cpp_steps_have_time_limits(tmp_path, monkeypatch, llama_dir):
    ctx = make_ctx(tmp_path, gguf=["q4_k_m"])
    timeouts = []
    fake = FakeRun()

    def run(cmd, **kwargs):
        timeouts.append(kwargs.get("timeout"))
        return fake(cmd, **kwargs)

    monkeypatch.setattr(export_mod.subprocess, "run", run)
    export_mod.export_gguf(ctx)
    assert timeouts == [export_mod.CONVERT_TIMEOUT_S, export_mod.QUANTIZE_TIMEOUT_S]
    assert export_mod.CONVERT_TIMEOUT_S == 2 * 3600
    assert export_mod.QUANTIZE_TIMEOUT_S == 3600


def test_a_hung_llama_cpp_step_times_out(tmp_path, monkeypatch, llama_dir):
    ctx = make_ctx(tmp_path, gguf=["q4_k_m"])
    monkeypatch.setattr(export_mod, "CONVERT_TIMEOUT_S", 0.5)
    hang = tmp_path / "hang.py"
    hang.write_text("import time\ntime.sleep(30)\n")
    monkeypatch.setattr(export_mod, "convert_python", lambda llama: sys.executable)
    monkeypatch.setattr(export_mod, "llama_cpp_dir", lambda: tmp_path)
    (tmp_path / "convert_hf_to_gguf.py").write_text(hang.read_text())
    with pytest.raises(RunnerError) as exc:
        export_mod.export_gguf(ctx)
    assert exc.value.code == "unknown"
    assert "timed out" in exc.value.detail
