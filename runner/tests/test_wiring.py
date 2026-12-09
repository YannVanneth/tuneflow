"""The real stages are wired into the pipeline, and --local keeps stdout for events only."""

import json
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from tuneflow_runner import pipeline
from tuneflow_runner.cli import app
from tuneflow_runner.events import RunnerEvent
from tuneflow_runner.interfaces import STAGES as STAGE_NAMES
from tuneflow_runner.stages.compare import compare
from tuneflow_runner.stages.evaluate import evaluate
from tuneflow_runner.stages.export_gguf import export_gguf
from tuneflow_runner.stages.merge import merge
from tuneflow_runner.stages.prepare_data import prepare_data
from tuneflow_runner.stages.train import load_and_train
from tuneflow_runner.stages.upload import upload

EXAMPLE = Path(__file__).resolve().parents[2] / "packages/jobspec/examples/qlora-sft.json"


def test_pipeline_runs_the_real_stages_in_contract_order():
    assert pipeline.STAGES == [
        ("prepare_data", prepare_data),
        ("load_and_train", load_and_train),
        ("evaluate", evaluate),
        ("compare", compare),
        ("merge", merge),
        ("export_gguf", export_gguf),
        ("upload", upload),
    ]
    assert [name for name, _ in pipeline.STAGES] == list(STAGE_NAMES)


def test_local_run_keeps_library_output_off_stdout(tmp_path, monkeypatch):
    """Progress bars, warnings and stray prints must never corrupt the JSONL on stdout."""

    def noisy(ctx):
        print("a stray print from some library")
        sys.stdout.write("a progress bar\r")
        sys.stdout.flush()

    monkeypatch.setattr(
        pipeline, "STAGES", [(n, noisy if n == "prepare_data" else pipeline._placeholder)
                             for n in STAGE_NAMES]
    )
    data = json.loads(EXAMPLE.read_text())
    data["engine"] = "trl"
    spec = tmp_path / "job.json"
    spec.write_text(json.dumps(data))

    result = CliRunner().invoke(
        app, ["run", "--spec", str(spec), "--local", "--workdir", str(tmp_path / "w")]
    )

    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert lines
    for line in lines:
        RunnerEvent.model_validate_json(line)
    assert "a stray print" in result.stderr
    assert "a progress bar" in result.stderr


def test_events_stream_survives_native_writes_to_fd1():
    """Native code writing straight to file descriptor 1 also lands on stderr."""
    script = (
        "import os, sys\n"
        "from tuneflow_runner.cli import stdout_reserved_for_events\n"
        "with stdout_reserved_for_events() as events:\n"
        "    print('python print')\n"
        "    sys.stdout.flush()\n"
        "    os.write(1, b'native write\\n')\n"
        "    events.write('{\"event\": 1}\\n')\n"
        "print('after')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True
    )
    assert proc.stdout == '{"event": 1}\nafter\n'
    assert "python print" in proc.stderr and "native write" in proc.stderr
