"""The compose files keep the zero-env-config rule, and GPU demo mode is only ever on through the demo override."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_compose_files_use_no_env_file_or_interpolation():
    for name in ("docker-compose.yml", "docker-compose.demo.yml"):
        text = (ROOT / name).read_text()
        assert "env_file" not in text and "${" not in text, name


def test_demo_mode_only_in_the_demo_override():
    assert "TUNEFLOW_DEMO_GPU" not in (ROOT / "docker-compose.yml").read_text()
    lines = [ln for ln in (ROOT / "docker-compose.demo.yml").read_text().splitlines()
             if ln.strip() and not ln.lstrip().startswith("#")]
    assert lines == ["services:", "  api:", "    environment:", '      TUNEFLOW_DEMO_GPU: "1"',
                     "  worker:", "    environment:", '      TUNEFLOW_DEMO_GPU: "1"']
