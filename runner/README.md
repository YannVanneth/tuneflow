# tuneflow-runner

Runs one TuneFlow JobSpec on a GPU (or CPU for small tests): prepare data, train, evaluate,
compare, merge, export GGUF and upload. See `docs/superpowers/plans/2026-12-10-m2-runner.md`.

```bash
uv sync --all-extras
uv run tuneflow-runner run --spec job.json --local
```
