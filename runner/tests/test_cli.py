import json
from pathlib import Path

import httpx
import pytest
import respx
from typer.testing import CliRunner

from tuneflow_runner import pipeline
from tuneflow_runner.cli import app
from tuneflow_runner.events import RunnerEvent
from tuneflow_runner.interfaces import STAGES as STAGE_NAMES

EXAMPLE = Path(__file__).resolve().parents[2] / "packages/jobspec/examples/qlora-sft.json"
runner = CliRunner()


@pytest.fixture
def stages(monkeypatch):
    monkeypatch.setattr(pipeline, "STAGES", [(n, pipeline._placeholder) for n in STAGE_NAMES])
    return pipeline


@pytest.fixture
def spec_file(tmp_path) -> Path:
    data = json.loads(EXAMPLE.read_text())
    data["engine"] = "trl"
    path = tmp_path / "job.json"
    path.write_text(json.dumps(data))
    return path


def test_cli_validate_ok(spec_file):
    result = runner.invoke(app, ["validate", "--spec", str(spec_file)])
    assert result.exit_code == 0
    assert "OK" in result.output


def test_cli_validate_reports_bad_spec(tmp_path):
    data = json.loads(EXAMPLE.read_text())
    data["engine"] = "magic"
    del data["train"]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(data))
    result = runner.invoke(app, ["validate", "--spec", str(bad)])
    assert result.exit_code == 2
    assert "engine" in result.output and "train" in result.output


def test_cli_validate_missing_file(tmp_path):
    result = runner.invoke(app, ["validate", "--spec", str(tmp_path / "nope.json")])
    assert result.exit_code == 2
    assert "nope.json" in result.output


@respx.mock
def test_cli_fetches_spec_from_https_url(spec_file):
    url = "https://tf.example.com/api/runs/run_example_001/spec.json?sig=abc"
    respx.get(url).mock(return_value=httpx.Response(200, content=spec_file.read_bytes()))
    result = runner.invoke(app, ["validate", "--spec", url])
    assert result.exit_code == 0, result.output


def test_local_mode_writes_jsonl_to_stdout(stages, spec_file, tmp_path, monkeypatch):
    monkeypatch.delenv("TF_CALLBACK_TOKEN", raising=False)  # --local needs no callback
    stages.register_stage("load_and_train", lambda ctx: ctx.reporter.metric(1, loss=0.5))
    result = runner.invoke(
        app, ["run", "--spec", str(spec_file), "--local", "--workdir", str(tmp_path / "w")]
    )
    assert result.exit_code == 0, result.output
    events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    for e in events:
        RunnerEvent.model_validate(e)
    statuses = [e["status"] for e in events if e["kind"] == "status"]
    assert statuses[0] == "starting" and statuses[-1] == "succeeded"
    assert any(e["kind"] == "metric" for e in events)
    assert (tmp_path / "w").is_dir()


def test_cli_run_exit_code_follows_failure(stages, spec_file, tmp_path):
    def boom(ctx):
        raise RuntimeError("CUDA out of memory")

    stages.register_stage("load_and_train", boom)
    result = runner.invoke(
        app, ["run", "--spec", str(spec_file), "--local", "--workdir", str(tmp_path / "w")]
    )
    assert result.exit_code == 3
    assert '"out_of_memory"' in result.stdout


def test_cli_run_without_callback_token_fails_plainly(stages, spec_file, tmp_path, monkeypatch):
    monkeypatch.delenv("TF_CALLBACK_TOKEN", raising=False)
    result = runner.invoke(app, ["run", "--spec", str(spec_file), "--workdir", str(tmp_path)])
    assert result.exit_code == 2
    assert "TF_CALLBACK_TOKEN" in result.output


def test_cli_run_resolves_a_relative_workdir(stages, spec_file, tmp_path, monkeypatch):
    seen = []
    stages.register_stage("prepare_data", lambda ctx: seen.append(ctx.workdir))
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["run", "--spec", str(spec_file), "--local", "--workdir", "w"])
    assert result.exit_code == 0, result.output
    assert seen == [tmp_path / "w"]
    assert seen[0].is_absolute()


def test_cli_never_prints_local_variables_on_a_crash():
    # Rich tracebacks print every local, which can include tokens read from the environment.
    assert app.pretty_exceptions_enable is False
