import json
import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from tuneflow_api.jobspec import JobSpec

ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = ROOT / "packages/jobspec/examples"


def test_example_validates():
    spec = JobSpec.model_validate_json((EXAMPLES / "qlora-sft.json").read_text())
    assert spec.method.type == "qlora" and spec.method.objective == "sft"


def test_rejects_unknown_method():
    data = json.loads((EXAMPLES / "qlora-sft.json").read_text())
    data["method"]["type"] = "magic"
    with pytest.raises(ValidationError):
        JobSpec.model_validate(data)


def test_rejects_unknown_field():
    data = json.loads((EXAMPLES / "qlora-sft.json").read_text())
    data["train"]["surprise"] = 1
    with pytest.raises(ValidationError):
        JobSpec.model_validate(data)


def test_generated_code_is_fresh():
    assert subprocess.run(["bash", str(ROOT / "scripts/gen-jobspec.sh"), "--check"], check=False).returncode == 0
