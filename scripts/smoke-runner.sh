#!/usr/bin/env bash
# End-to-end smoke test of the CPU runner image: one tiny real fine-tune, start to finish.
#
#   bash scripts/smoke-runner.sh
#
# Builds docker/runner-cpu.Dockerfile, runs packages/jobspec/examples/smoke-cpu.json
# (SmolLM2-135M-Instruct, 5 LoRA steps, merge, GGUF q8_0, local output) with --local, and
# checks the JSONL events and the files it leaves behind. The host Hugging Face cache is
# mounted so the model downloads only once. Prints SMOKE OK on success.
#
# Optional overrides: SMOKE_IMAGE (image tag), SMOKE_SKIP_BUILD=1, HF_CACHE (host cache dir).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${SMOKE_IMAGE:-tuneflow-runner:cpu}"
HF_CACHE="${HF_CACHE:-$HOME/.cache/huggingface}"
RUN_ID="run_smoke_cpu"
# A fake secret: it must never show up in the events.
FAKE_TOKEN="hf_smoke$(date +%s%N)secret"

fail() {
  echo "SMOKE FAILED: $*" >&2
  exit 1
}

if [[ "${SMOKE_SKIP_BUILD:-0}" != "1" ]]; then
  echo "==> building $IMAGE" >&2
  docker build -f "$ROOT/docker/runner-cpu.Dockerfile" -t "$IMAGE" "$ROOT" >&2
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp "$ROOT/packages/jobspec/examples/smoke-cpu.json" "$WORK/smoke-cpu.json"
cp "$ROOT/runner/tests/fixtures/smoke/data.jsonl" "$WORK/data.jsonl"
cp "$ROOT/runner/tests/fixtures/smoke/compare.jsonl" "$WORK/compare.jsonl"
mkdir -p "$HF_CACHE"

echo "==> running the smoke job (events -> $WORK/events.jsonl)" >&2
set +e
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -e HOME=/tmp \
  -e HF_HOME=/hf \
  -e TF_SMOKE_MAX_STEPS=5 \
  -e TF_CALLBACK_TOKEN="$FAKE_TOKEN" \
  -v "$WORK:/work" \
  -v "$HF_CACHE:/hf" \
  "$IMAGE" run --spec /work/smoke-cpu.json --local --workdir /work/run \
  > "$WORK/events.jsonl" 2> "$WORK/stderr.log"
code=$?
set -e

if [[ $code -ne 0 ]]; then
  echo "--- last events ---" >&2
  tail -n 5 "$WORK/events.jsonl" >&2 || true
  echo "--- stderr tail ---" >&2
  tail -n 40 "$WORK/stderr.log" >&2 || true
  fail "runner exited with $code"
fi

# Every stdout line is an event, the stages ran in order and the run succeeded, a loss was
# reported, and the fake token never appears.
python3 - "$WORK/events.jsonl" "$FAKE_TOKEN" <<'PY' || fail "event checks"
import json, sys

path, token = sys.argv[1], sys.argv[2]
raw = open(path, encoding="utf-8").read()
events = []
for n, line in enumerate(raw.splitlines(), 1):
    try:
        events.append(json.loads(line))
    except json.JSONDecodeError:
        sys.exit(f"stdout line {n} is not a JSON event: {line[:120]!r}")

statuses = [e["status"] for e in events if e["kind"] == "status"]
stages = ["prepare_data", "load_and_train", "evaluate", "compare", "merge", "export_gguf", "upload"]
expected = ["starting", *stages, "succeeded"]
if statuses != expected:
    sys.exit(f"status events {statuses} != {expected}")
if not any("loss" in e.get("values", {}) for e in events if e["kind"] == "metric"):
    sys.exit("no metric event carries a loss")
if [e["seq"] for e in events] != list(range(len(events))):
    sys.exit("event seq numbers are not 0..n-1")
if token in raw:
    sys.exit("the secret token value leaked into the events")
print(f"events OK: {len(events)} events, statuses in order", file=sys.stderr)
PY

grep -q "$FAKE_TOKEN" "$WORK/events.jsonl" && fail "token value found in events.jsonl"

OUT="$WORK/out/$RUN_ID"
[[ -d "$OUT" ]] || fail "no output folder $OUT"
for name in adapter_config.json model-q8_0.gguf Modelfile compare.json; do
  found="$(find "$OUT" -name "$name" -type f -size +0 | head -n 1)"
  [[ -n "$found" ]] || fail "missing $name under out/$RUN_ID"
done

python3 - "$(find "$OUT" -name compare.json -type f | head -n 1)" <<'PY' || fail "compare.json"
import json, sys

rows = json.load(open(sys.argv[1], encoding="utf-8"))
if len(rows) != 3:
    sys.exit(f"compare.json has {len(rows)} rows, expected 3")
for row in rows:
    if set(row) != {"question", "before", "after"} or not all(isinstance(v, str) for v in row.values()):
        sys.exit(f"bad compare row {row!r}")
PY

grep -q '^FROM ./model-q8_0.gguf' "$(find "$OUT" -name Modelfile -type f | head -n 1)" \
  || fail "Modelfile does not point at model-q8_0.gguf"

echo "SMOKE OK"
