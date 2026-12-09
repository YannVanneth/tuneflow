"""Map exceptions to the FailureCode the API turns into plain language."""

from __future__ import annotations

from tuneflow_runner.interfaces import FailureCode, RunnerError

# Exit codes: 2 = the job itself is wrong (fix the data or settings), 3 = out of GPU memory.
EXIT_CODES: dict[str, int] = {"bad_data": 2, "unsupported_config": 2, "out_of_memory": 3}

# Matched by class name so neither torch nor huggingface_hub has to be importable here.
# Order matters: GatedRepoError subclasses RepositoryNotFoundError.
_BY_CLASS_NAME: tuple[tuple[str, FailureCode], ...] = (
    ("OutOfMemoryError", "out_of_memory"),  # torch.cuda.OutOfMemoryError
    ("GatedRepoError", "model_access_denied"),
    ("RepositoryNotFoundError", "model_not_found"),
    ("RevisionNotFoundError", "model_not_found"),
)


def exit_code(code: FailureCode) -> int:
    return EXIT_CODES.get(code, 1)


def _chain(exc: BaseException):
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        yield exc
        exc = exc.__cause__ or exc.__context__


def _classify_one(exc: BaseException) -> FailureCode | None:
    if isinstance(exc, RunnerError):
        return exc.code
    if isinstance(exc, KeyboardInterrupt):
        return "cancelled"
    if isinstance(exc, MemoryError):
        # Host RAM, not GPU memory: "use a bigger GPU" would be the wrong advice.
        return "unknown"
    if "out of memory" in str(exc).lower():
        return "out_of_memory"
    names = {cls.__name__ for cls in type(exc).__mro__}
    for name, code in _BY_CLASS_NAME:
        if name in names:
            return code
    return None


def is_host_memory_error(exc: BaseException) -> bool:
    return any(isinstance(link, MemoryError) for link in _chain(exc))


def classify(exc: BaseException) -> FailureCode:
    """The FailureCode for an exception, looking through its cause chain."""
    for link in _chain(exc):
        code = _classify_one(link)
        if code is not None:
            return code
    return "unknown"
