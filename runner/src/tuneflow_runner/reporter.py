"""Reporters: turn Reporter calls into RunnerEvents and deliver them.

- JsonlReporter writes one event per line (stdout for `--local`, or a file).
- HttpReporter POSTs batches to the run's callback URL from a background thread. The
  callback being down or slow never blocks or fails training: events wait in a bounded
  in-memory queue (oldest `log` events are dropped first when it is full) and are retried
  with exponential backoff.

Both scrub secret values with a Redactor before an event leaves the process.
"""

from __future__ import annotations

import json
import math
import os
import sys
import threading
import time
from collections import deque
from datetime import UTC, datetime
from typing import IO, Any, Literal

import httpx

from tuneflow_runner.events import RunnerEvent
from tuneflow_runner.interfaces import ArtifactKind, FailureCode, RunnerError, RunStatus
from tuneflow_runner.jobspec import JobSpec
from tuneflow_runner.redact import Redactor

MAX_QUEUE = 10_000
BATCH_SIZE = 200


class BaseReporter:
    """Builds validated, redacted events with increasing `seq`; subclasses deliver them."""

    def __init__(self, run_id: str, redactor: Redactor | None = None):
        self.run_id = run_id
        self.redactor = redactor or Redactor([])
        self._seq = 0
        self._seq_lock = threading.Lock()

    # Reporter protocol -------------------------------------------------------------------

    def status(self, status: RunStatus, message: str = "") -> None:
        self._emit("status", status=status, message=message)

    def log(self, line: str, level: Literal["info", "warning", "error"] = "info") -> None:
        self._emit("log", level=level, line=line)

    def metric(self, step: int, **values: float) -> None:
        # NaN/inf (e.g. a diverged loss) is not valid JSON; send the finite values only.
        finite = {k: float(v) for k, v in values.items() if math.isfinite(float(v))}
        if len(finite) < len(values):
            bad = ", ".join(sorted(set(values) - set(finite)))
            self.log(f"step {step}: {bad} is not a finite number", level="warning")
        self._emit("metric", step=step, values=finite)

    def artifact(
        self,
        kind: ArtifactKind,
        uri: str,
        size_bytes: int | None = None,
        meta: dict | None = None,
    ) -> None:
        self._emit("artifact", artifact_kind=kind, uri=uri, size_bytes=size_bytes, meta=meta or {})

    def failure(self, code: FailureCode, detail: str) -> None:
        self._emit("failure", code=code, detail=detail)

    # Extras ------------------------------------------------------------------------------

    def heartbeat(
        self,
        gpu_util: float | None = None,
        gpu_mem_used_mb: float | None = None,
        gpu_mem_total_mb: float | None = None,
    ) -> None:
        self._emit(
            "heartbeat",
            gpu_util=gpu_util,
            gpu_mem_used_mb=gpu_mem_used_mb,
            gpu_mem_total_mb=gpu_mem_total_mb,
        )

    def close(self, timeout: float = 30.0) -> bool:
        """Deliver what is pending (best effort within `timeout`). True if nothing was lost."""
        return True

    # Internals ---------------------------------------------------------------------------

    def _emit(self, kind: str, **fields: Any) -> None:
        fields = self.redactor.scrub(fields)
        with self._seq_lock:
            event = {
                "run_id": self.run_id,
                "seq": self._seq,
                "ts": datetime.now(UTC).isoformat(),
                "kind": kind,
                **fields,
            }
            # Validate against the shared contract, so the API never receives a bad event.
            RunnerEvent.model_validate(event)
            self._seq += 1
            self._deliver(event)  # under the lock: delivery order == seq order

    def _deliver(self, event: dict) -> None:  # pragma: no cover - abstract
        raise NotImplementedError


class JsonlReporter(BaseReporter):
    """One JSON event per line, to a path or an open text stream (default stdout)."""

    def __init__(
        self,
        path_or_stdout: str | os.PathLike | IO[str] | None = None,
        run_id: str = "local",
        redactor: Redactor | None = None,
    ):
        super().__init__(run_id, redactor)
        if path_or_stdout is None or path_or_stdout == "-":
            self._stream: IO[str] = sys.stdout
            self._owned = False
        elif isinstance(path_or_stdout, str | os.PathLike):
            self._stream = open(path_or_stdout, "a", encoding="utf-8")  # noqa: SIM115
            self._owned = True
        else:
            self._stream = path_or_stdout
            self._owned = False

    def _deliver(self, event: dict) -> None:
        self._stream.write(json.dumps(event) + "\n")
        self._stream.flush()

    def close(self, timeout: float = 30.0) -> bool:
        if self._owned:
            self._stream.close()
        else:
            self._stream.flush()
        return True


class HttpReporter(BaseReporter):
    """POSTs `{"events": [...]}` batches to the callback URL with a bearer token."""

    def __init__(
        self,
        url: str,
        token: str,
        run_id: str,
        redactor: Redactor | None = None,
        *,
        max_queue: int = MAX_QUEUE,
        batch_size: int = BATCH_SIZE,
        backoff_initial: float = 1.0,
        backoff_max: float = 60.0,
        request_timeout: float = 15.0,
        start: bool = True,
    ):
        super().__init__(run_id, redactor)
        self.url = url
        self._max_queue = max_queue
        self._batch_size = batch_size
        self._backoff_initial = backoff_initial
        self._backoff_max = backoff_max
        self._queue: deque[dict] = deque()
        self._inflight: list[dict] = []
        self._cond = threading.Condition()  # guards the queue; notified when events arrive
        self._backoff = threading.Condition()  # notified only by close(), to cut a wait short
        self._closing = False
        self._deadline: float | None = None
        self.dropped = 0
        self._client = httpx.Client(
            timeout=request_timeout, headers={"Authorization": f"Bearer {token}"}
        )
        self._thread = threading.Thread(target=self._run, name="tuneflow-reporter", daemon=True)
        if start:
            self._thread.start()

    def pending(self) -> list[dict]:
        with self._cond:
            return [*self._inflight, *self._queue]

    def _deliver(self, event: dict) -> None:
        with self._cond:
            if len(self._queue) + len(self._inflight) >= self._max_queue:
                self._drop_one()
            self._queue.append(event)
            self._cond.notify()

    def _drop_one(self) -> None:
        """Make room: drop the oldest log line, or the oldest event if there are no logs."""
        for i, ev in enumerate(self._queue):
            if ev["kind"] == "log":
                del self._queue[i]
                break
        else:
            if self._queue:
                self._queue.popleft()
        self.dropped += 1

    def _run(self) -> None:
        delay = self._backoff_initial
        while True:
            with self._cond:
                while not self._inflight and not self._queue and not self._closing:
                    self._cond.wait()
                if not self._inflight:
                    if not self._queue:  # closing and fully drained
                        return
                    n = min(self._batch_size, len(self._queue))
                    self._inflight = [self._queue.popleft() for _ in range(n)]
                batch = list(self._inflight)
            if self._past_deadline():
                return
            result = self._post(batch)
            if result in ("ok", "rejected"):
                if result == "rejected":
                    self.dropped += len(batch)
                with self._cond:
                    self._inflight = []
                delay = self._backoff_initial
                continue
            # Callback down or slow: wait and retry the same batch, keeping seq order.
            # (New events must not wake this wait, or a busy run would hammer a dead callback.)
            with self._backoff:
                wait = delay
                if self._deadline is not None:
                    wait = min(wait, max(0.0, self._deadline - time.monotonic()))
                if wait > 0:
                    self._backoff.wait(timeout=wait)
            delay = min(delay * 2, self._backoff_max)

    def _past_deadline(self) -> bool:
        return self._deadline is not None and time.monotonic() >= self._deadline

    def _post(self, batch: list[dict]) -> Literal["ok", "retry", "rejected"]:
        try:
            resp = self._client.post(self.url, json={"events": batch})
        except httpx.HTTPError as exc:
            print(f"tuneflow-runner: callback unreachable ({type(exc).__name__})", file=sys.stderr)
            return "retry"
        if resp.is_success:
            return "ok"
        if resp.status_code in (408, 425, 429) or resp.status_code >= 500:
            print(f"tuneflow-runner: callback returned {resp.status_code}", file=sys.stderr)
            return "retry"
        # Other 4xx: the API refused this batch for good; retrying would block every later event.
        print(f"tuneflow-runner: callback rejected a batch ({resp.status_code})", file=sys.stderr)
        return "rejected"

    def close(self, timeout: float = 30.0) -> bool:
        with self._cond:
            self._closing = True
            self._deadline = time.monotonic() + timeout
            self._cond.notify_all()
        with self._backoff:
            self._backoff.notify_all()
        if self._thread.is_alive():
            self._thread.join(timeout + 1.0)
        self._client.close()
        with self._cond:
            return not self._queue and not self._inflight and self.dropped == 0


def make_reporter(spec: JobSpec, local: bool, stream: IO[str] | None = None) -> BaseReporter:
    """JSONL on `stream` (default stdout) for `--local`, else the JobSpec's callback."""
    redactor = Redactor.from_spec(spec)
    if local:
        return JsonlReporter(stream or sys.stdout, run_id=spec.run_id, redactor=redactor)
    token = os.environ.get(spec.callback.token_env, "")
    if not token:
        raise RunnerError(
            "unsupported_config",
            f"callback token env var {spec.callback.token_env} is not set",
        )
    return HttpReporter(spec.callback.url, token, spec.run_id, redactor=redactor)
