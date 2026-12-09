"""Every way a run can fail, in plain words. The run page shows `title` and `message` verbatim (translated
in apps/web/lib/i18n/km-runs.ts); `detail` stays technical and is shown to admins only.

Codes come from the runner (FailureCode in events.schema.json) or from the control plane (renting,
budgets, watchdog). Unknown codes fall back to "unknown".
"""

from tuneflow_api.runs.schemas import RunFailure

ERRORS: dict[str, tuple[str, str]] = {
    # From the runner.
    "out_of_memory": (
        "The GPU ran out of memory",
        ("This model and data needed more GPU memory than the rented machine had. Try again with a smaller "
        "model or the Quick effort, or raise the spending limit so a bigger GPU can be chosen."),
    ),
    "model_access_denied": (
        "The model needs access approval",
        ("This model's owner must approve access on Hugging Face first. Ask your admin to request access, "
        "or pick another model."),
    ),
    "model_not_found": (
        "The model could not be found",
        "The chosen model no longer exists on Hugging Face. Pick another model and try again.",
    ),
    "download_failed": (
        "Your data could not be downloaded",
        ("The rented GPU could not fetch your training file from this app. Check that the public address in "
        "Settings works (press Test), then try again."),
    ),
    "bad_data": (
        "There is a problem in your training file",
        "Some lines in the file are not in the expected format. Fix the file and upload it again.",
    ),
    "unsupported_config": (
        "These settings can't be used together",
        "The chosen model and options don't work together. Try the default settings.",
    ),
    "upload_failed": (
        "The model was trained but could not be saved",
        "Saving to one of your destinations failed. Check the connection in Settings, then try again.",
    ),
    "cancelled": ("Stopped", "This training was stopped. Nothing more will be charged."),
    "unknown": (
        "Something went wrong",
        ("The training stopped unexpectedly. The GPU was shut down, so nothing more will be charged. "
        "Try again; if it keeps happening, ask your admin to look at the technical details."),
    ),
    # From the control plane.
    "vast_not_connected": (
        "Vast.ai is not connected",
        "Training needs a Vast.ai account. Ask your admin to connect it in Settings.",
    ),
    "vast_key_invalid": (
        "The Vast.ai key was not accepted",
        "Vast.ai rejected the saved key. Ask your admin to paste a new key in Settings.",
    ),
    "vast_low_credit": (
        "Not enough Vast.ai credit",
        "The Vast.ai account does not have enough credit for this training. Ask your admin to add credit.",
    ),
    "no_gpu_available": (
        "No suitable GPU is free right now",
        ("No machine within your spending limit is available at the moment. Try again in a few minutes, "
        "or raise the spending limit."),
    ),
    "over_run_cap": (
        "This training reached its spending limit",
        "The training was stopped and the GPU shut down when it reached the limit you set.",
    ),
    "over_monthly_budget": (
        "Your monthly budget is used up",
        "This training would go over your monthly budget. Ask your admin to raise it.",
    ),
    "gpu_lost": (
        "The rented GPU stopped",
        "The machine shut down while training. You were only charged for the time it ran. Try again.",
    ),
    "preempt_limit": (
        "The rented computer was taken back too many times",
        ("This training used cheaper interruptible computers, and they were taken back 3 times. "
        "Try again with regular computers, or try again later."),
    ),
    "heartbeat_timeout": (
        "The GPU stopped responding",
        "We lost contact with the rented machine, so we shut it down to stop charges. Try again.",
    ),
    "boot_timeout": (
        "The GPU took too long to start",
        ("The rented machine did not start in time, so we shut it down. Try again; another machine will "
        "be chosen."),
    ),
}


def describe(code: str, detail: str | None = None, *, is_admin: bool = False) -> RunFailure:
    title, message = ERRORS.get(code, ERRORS["unknown"])
    return RunFailure(
        code=code if code in ERRORS else "unknown",
        title=title,
        message=message,
        detail=detail if is_admin else None,
    )
