import json
import subprocess
from pathlib import Path

import pytest

from tuneflow_runner.events import RunnerEvent
from tuneflow_runner.jobspec import JobSpec

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "packages/jobspec/examples"


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.json")), ids=lambda p: p.name)
def test_jobspec_examples_validate(path):
    JobSpec.model_validate_json(path.read_text())


@pytest.mark.parametrize("path", sorted((EXAMPLES / "events").glob("*.json")), ids=lambda p: p.name)
def test_event_examples_validate(path):
    RunnerEvent.model_validate_json(path.read_text())


def test_trl_engine_and_local_output_validate():
    data = json.loads((EXAMPLES / "qlora-sft.json").read_text())
    data["engine"] = "trl"
    data["outputs"] = [{"type": "local", "path": "/work/out"}]
    spec = JobSpec.model_validate(data)
    assert spec.engine == "trl"


def test_unknown_failure_code_rejected():
    bad = json.loads((EXAMPLES / "events/failure.json").read_text())
    bad["code"] = "gremlins"
    with pytest.raises(ValueError):
        RunnerEvent.model_validate(bad)


def test_generated_code_is_fresh():
    assert subprocess.run(["bash", str(ROOT / "scripts/gen-jobspec.sh"), "--check"], check=False).returncode == 0


def test_interfaces_import():
    from tuneflow_runner import interfaces

    for name in ("Reporter", "RunContext", "PreparedData", "Engine", "Uploader", "RunnerError"):
        assert hasattr(interfaces, name)


def test_interface_literals_match_schema():
    import typing

    from tuneflow_runner import events, interfaces

    def args(root_model):
        return set(typing.get_args(root_model.model_fields["root"].annotation))

    assert set(typing.get_args(interfaces.RunStatus)) == args(events.RunStatus)
    assert set(typing.get_args(interfaces.FailureCode)) == args(events.FailureCode)
    assert set(typing.get_args(interfaces.ArtifactKind)) == args(events.ArtifactKind)
    assert set(interfaces.STAGES) <= set(typing.get_args(interfaces.RunStatus))
