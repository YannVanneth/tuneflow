"""`tuneflow-runner`: run or validate one JobSpec.

    tuneflow-runner run --spec <path|https-url> [--workdir DIR] [--local]
    tuneflow-runner validate --spec <path|https-url>

With --local, events go to stdout as JSONL and no callback is used; otherwise they are
POSTed to the JobSpec's callback URL. In --local mode stdout carries nothing else: anything
libraries print (progress bars, warnings, native code) is sent to stderr. Exit codes: 0 succeeded, 2 bad data or settings,
3 out of GPU memory, 1 anything else.
"""

from __future__ import annotations

import os
import signal
import sys
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import IO, Annotated

import httpx
import typer
from pydantic import ValidationError

from tuneflow_runner.heartbeat import Heartbeat
from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec
from tuneflow_runner.pipeline import run_pipeline
from tuneflow_runner.reporter import make_reporter

# No rich tracebacks: they print local variables, which can hold tokens from the environment.
app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="TuneFlow GPU runner.",
    pretty_exceptions_enable=False,
)

SpecOpt = Annotated[str, typer.Option("--spec", help="JobSpec JSON: a file path or https URL.")]
FLUSH_TIMEOUT_S = 60.0
HEARTBEAT_S = 30.0


class SpecError(Exception):
    pass


def load_spec(source: str) -> JobSpec:
    """Read and validate a JobSpec from a path or an http(s) URL."""
    if source.startswith(("https://", "http://")):
        try:
            resp = httpx.get(source, timeout=30, follow_redirects=True)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            # Never echo the URL: it may carry a signature.
            raise SpecError(f"could not download the job spec ({type(exc).__name__})") from exc
        text = resp.text
    else:
        path = Path(source)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SpecError(f"could not read the job spec {path}: {exc.strerror}") from exc
    try:
        return JobSpec.model_validate_json(text)
    except ValidationError as exc:
        raise SpecError(f"invalid job spec:\n{exc}") from exc


def _err(message: str) -> None:
    typer.echo(message, err=True)


@app.command()
def validate(spec: SpecOpt) -> None:
    """Only check the JobSpec, then print OK or what is wrong."""
    try:
        load_spec(spec)
    except SpecError as exc:
        _err(str(exc))
        raise typer.Exit(2) from None
    typer.echo("OK")


@app.command()
def run(
    spec: SpecOpt,
    workdir: Annotated[
        Path, typer.Option("--workdir", help="Scratch folder for data, checkpoints, exports.")
    ] = Path("tuneflow-work"),
    local: Annotated[
        bool, typer.Option("--local", help="Write events to stdout as JSONL; no callback.")
    ] = False,
) -> None:
    """Run the whole job and report every step."""
    try:
        job = load_spec(spec)
    except SpecError as exc:
        _err(str(exc))
        raise typer.Exit(2) from None
    with ExitStack() as stack:
        events = stack.enter_context(stdout_reserved_for_events()) if local else None
        try:
            reporter = make_reporter(job, local=local, stream=events)
        except RunnerError as exc:
            _err(f"{exc.code}: {exc.detail}")
            raise typer.Exit(2) from None

        # Absolute, so stages can turn paths into file:// URIs (as_uri() needs that).
        workdir = workdir.resolve()
        workdir.mkdir(parents=True, exist_ok=True)
        ctx = RunContext(spec=job, workdir=workdir, reporter=reporter)
        previous = _cancel_on_sigterm()
        heartbeat = Heartbeat(reporter, interval=HEARTBEAT_S).start()
        try:
            code = run_pipeline(ctx)
        finally:
            heartbeat.stop()
            _restore_sigterm(previous)
            if not reporter.close(timeout=FLUSH_TIMEOUT_S):
                print("tuneflow-runner: some events could not be delivered", file=sys.stderr)
    raise typer.Exit(code)


@contextmanager
def stdout_reserved_for_events() -> Iterator[IO[str]]:
    """Yield a stream on the real stdout and send everything else written to stdout to stderr.

    When stdout is file descriptor 1 (a normal process), fd 1 itself is pointed at stderr, so
    output from native code and subprocesses is diverted too. Otherwise (e.g. a test runner
    that swapped sys.stdout) only Python's sys.stdout is swapped.
    """
    original = sys.stdout
    original.flush()
    try:
        on_fd1 = original.fileno() == 1
    except (AttributeError, OSError, ValueError):
        on_fd1 = False
    if not on_fd1:
        sys.stdout = sys.stderr
        try:
            yield original
        finally:
            sys.stdout = original
        return

    events = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    sys.stderr.flush()
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    try:
        yield events
    finally:
        sys.stdout.flush()
        events.flush()
        os.dup2(events.fileno(), 1)
        events.close()
        sys.stdout = original


def _raise_interrupt(signum, frame):
    raise KeyboardInterrupt  # the pipeline reports it as `cancelled`


def _cancel_on_sigterm():
    try:
        return signal.signal(signal.SIGTERM, _raise_interrupt)
    except ValueError:  # not the main thread (e.g. some test runners)
        return None


def _restore_sigterm(previous) -> None:
    if previous is not None:
        signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":  # pragma: no cover
    app()
