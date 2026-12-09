"""The life of a training run on a rented Vast.ai GPU.

    queued -> provisioning -> booting -> training -> checking -> exporting -> saving -> ready
                                       (any phase) -> failed | cancelled

Cost safety (CLAUDE.md hard rule 6):
- every rented machine is recorded in `instances` right after it is rented, and destroyed when its run
  ends: by start_run's own failure path, by finish_run/cancel_run, by the watchdog (silent machine,
  spend cap, machine gone, finished run still holding a machine) and by the orphan sweep (any
  `tuneflow-<install id>-*` machine no active run owns, plus retries of destroys that failed);
- a run never starts above its own cap, the team's per-run limit or the person's monthly budget left;
- while a run is going, spent_usd = internet charges (counted in full once the machine is rented) + dph x hours
  rented, refreshed every watchdog tick (once a minute).

The functions here take a SQLAlchemy session and a VastClient, so tests drive them with FakeVast.
"""

from __future__ import annotations

import base64
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from tuneflow_api.autopilot import Decision, decide
from tuneflow_api.core.instance_key import install_id as install_id_for
from tuneflow_api.estimator import rank_offers, training_plan, transfer_usd
from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.estimator.estimate import (
    NoOfferFits,
    disk_gb,
    estimate_run,
    offer_query,
    offer_usd_high,
)
from tuneflow_api.estimator.service import autopilot_input
from tuneflow_api.models import (
    Artifact,
    Dataset,
    Instance,
    PlaygroundSession,
    Run,
    RunCharge,
    RunEvent,
    RunPreemption,
    RunSettings,
    User,
)
from tuneflow_api.notify.queue import enqueue_notify
from tuneflow_api.providers.vast.types import Offer, VastClient, VastError
from tuneflow_api.runs.budget import available_budget_usd, reserved_usd  # noqa: F401 (re-exported)
from tuneflow_api.runs.jobspec_compiler import CALLBACK_TOKEN_ENV, HF_TOKEN_ENV, compile_jobspec
from tuneflow_api.runs.schemas import (
    ACTIVE_PHASES,
    FINAL_PHASES,
    STAGE_TO_PHASE,
    RunChoices,
)
from tuneflow_api.runs.tokens import run_token

log = logging.getLogger(__name__)

LABEL_PREFIX = "tuneflow-"
JOBSPEC_ENV = "TF_JOBSPEC_B64"
ONSTART = f'echo "${JOBSPEC_ENV}" | base64 -d > /job.json && tuneflow-runner run --spec /job.json'
MAX_CREATE_TRIES = 3
MAX_PREEMPTIONS = 3
PROVISION_TIMEOUT = timedelta(minutes=10)
QUEUED_TIMEOUT = timedelta(minutes=10)  # the worker never picked the run up (lost job, worker down)
PREEMPTED_TIMEOUT = timedelta(minutes=10)  # the worker never picked up a preempted run to resume
BOOT_TIMEOUT = timedelta(minutes=25)
HEARTBEAT_TIMEOUT = timedelta(minutes=10)
LIVE_INSTANCE = ("creating", "running", "destroy_failed")
LOST_REPLY_CODES = ("unavailable", "unknown")  # create errors after which Vast may have rented the machine
RENTED_PHASES = frozenset(ACTIVE_PHASES - {"queued", "provisioning", "preempted"})
ATTEMPT_SEQ_STRIDE = 1_000_000  # keeps runner seq numbers from colliding across resumed attempts

Enqueue = Callable[[str, str], Awaitable[None]]

VAST_ERROR_TO_CODE = {
    "auth": "vast_key_invalid",
    "insufficient_credit": "vast_low_credit",
    "offer_gone": "no_gpu_available",
    "unavailable": "no_gpu_available",
}


def label_for(install_id: str, run_id: str) -> str:
    """"tuneflow-<install id>-<run id>": the install id keeps two installs on one Vast.ai account apart."""
    return f"{LABEL_PREFIX}{install_id}-{run_id}"


def label_is_for_run(label: str, run_id: str) -> bool:
    """This run's label, from this or the old "tuneflow-<run id>" form. Run ids are 64 random bits, so a
    label ending in this run's id belongs to it."""
    return label == f"{LABEL_PREFIX}{run_id}" or (label.startswith(LABEL_PREFIX) and label.endswith(f"-{run_id}"))


def run_id_in_label(db: Session, label: str, install_id: str) -> str | None:
    """The run id of a machine this install rented, or None when the machine is not ours. Labels of the old
    "tuneflow-<run id>" form (before install ids) count as ours only if that run exists here."""
    own = f"{LABEL_PREFIX}{install_id}-"
    if label.startswith(own):
        return label[len(own):]
    if label.startswith(LABEL_PREFIX):
        legacy = label[len(LABEL_PREFIX):]
        if legacy.startswith("run_") and db.get(Run, legacy) is not None:
            return legacy
    return None


def _now() -> datetime:
    return datetime.now(UTC)


def aware(dt: datetime | None) -> datetime | None:
    """SQLite hands back naive datetimes; every stored time is UTC."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


# --- money -----------------------------------------------------------------------------------------


def limit_problem(db: Session, run: Run, user: User, team_cap_usd: float) -> str | None:
    """The ErrorCode that forbids starting this run, or None."""
    if run.cost_cap_usd > team_cap_usd + 1e-9:
        return "over_run_cap"
    if run.cost_cap_usd > available_budget_usd(db, user, exclude_run_id=run.id) + 1e-9:
        return "over_monthly_budget"
    return None


def fixed_usd(db: Session, run_id: str) -> float:
    """One-off charges (internet use) plus spend already accumulated on earlier preempted attempts."""
    charge = db.get(RunCharge, run_id)
    prep = db.get(RunPreemption, run_id)
    return (charge.transfer_usd if charge is not None else 0.0) + (prep.prior_spent_usd if prep is not None else 0.0)


def spend_at(run: Run, at: datetime, fixed: float = 0.0) -> float:
    """fixed charges + dph x hours rented, never shown above cap + one minute of price."""
    started = aware(run.started_at)
    if started is None or not run.dph_usd:
        return run.spent_usd or 0.0
    hours = max(0.0, (at - started).total_seconds() / 3600.0)
    return round(min(fixed + run.dph_usd * hours, run.cost_cap_usd + run.dph_usd / 60.0), 6)


def gpu_still_rented(db: Session) -> bool:
    """True while any machine this app rented (training run or GPU playground) is not known to be destroyed."""
    if db.scalars(select(Instance.id).where(Instance.status.in_(LIVE_INSTANCE))).first() is not None:
        return True
    return (
        db.scalars(
            select(PlaygroundSession.id).where(
                PlaygroundSession.mode == "gpu",
                PlaygroundSession.status.in_(("starting", "ready", "destroy_failed")),
                PlaygroundSession.vast_instance_id.is_not(None),
            )
        ).first()
        is not None
    )


# --- ending a run ----------------------------------------------------------------------------------


def finalize(db: Session, run: Run, status: str, code: str | None = None, detail: str | None = None,
             *, at: datetime | None = None) -> bool:
    """Move an active run to a final status. False (and no change) when it already ended, so a late
    callback or a second worker can never reopen or overwrite a finished run."""
    at = at or _now()
    values: dict = {"status": status, "finished_at": at, "spent_usd": spend_at(run, at, fixed_usd(db, run.id))}
    if status == "ready":
        values["progress"] = 1.0
        values["eta_seconds"] = 0
    if code is not None:
        values["failure_code"] = code
        values["failure_detail"] = detail
    changed = db.execute(
        update(Run).where(Run.id == run.id, Run.status.in_(ACTIVE_PHASES)).values(**values)
    ).rowcount
    db.commit()
    db.refresh(run)
    if changed:
        log.info("run %s ended: %s %s", run.id, status, code or "")
        if status in ("ready", "failed"):
            try:
                enqueue_notify(run.id)
            except Exception as exc:  # noqa: BLE001 - finalize must never fail because of a notification
                log.warning("could not schedule notification for %s: %s", run.id, exc)
    return bool(changed)


async def teardown(db: Session, vast: VastClient | None, run_id: str) -> bool:
    """Destroy every machine this run rented. True when none is left running.

    With no Vast client (the key is missing or can no longer be read) nothing can be destroyed: each machine
    is logged loudly and stays on the books, so the watchdog tries again every minute."""
    all_gone = True
    rows = db.scalars(select(Instance).where(Instance.run_id == run_id, Instance.status.in_(LIVE_INSTANCE)))
    for inst in rows.all():
        if vast is None:
            log.error("GPU STILL RENTED: cannot shut down instance %s of run %s because Vast.ai is not "
                      "connected. Save the Vast.ai key in Settings, or destroy it in the Vast.ai console.",
                      inst.vast_id, run_id)
            all_gone = False
            continue
        try:
            await vast.destroy_instance(inst.vast_id)
        except Exception as exc:  # noqa: BLE001 - the sweep retries; never stop tearing down the others
            log.warning("destroy of instance %s failed: %s", inst.vast_id, exc)
            inst.status = "destroy_failed"
            all_gone = False
        else:
            inst.status = "destroyed"
            inst.destroyed_at = _now()
        db.commit()
    return all_gone


async def _destroy_by_label(vast: VastClient | None, run_id: str) -> None:
    """Destroy machines Vast has under this run's label that we never recorded (lost create replies)."""
    if vast is None:
        return
    try:
        for info in await vast.list_instances():
            if label_is_for_run(info.label, run_id):
                await vast.destroy_instance(info.id)
    except Exception as exc:  # noqa: BLE001 - the orphan sweep is the backstop
        log.warning("cleanup by label for %s failed: %s", run_id, exc)


async def fail(db: Session, vast: VastClient | None, run: Run, code: str, detail: str | None = None) -> None:
    finalize(db, run, "failed", code, detail)
    await teardown(db, vast, run.id)


async def finish_run(db: Session, vast: VastClient | None, run_id: str) -> None:
    """Worker job after the runner reported succeeded/failed: shut the GPU down."""
    run = db.get(Run, run_id)
    if run is not None and run.status in FINAL_PHASES:
        await teardown(db, vast, run_id)


async def cancel_run(db: Session, vast: VastClient | None, run_id: str) -> None:
    run = db.get(Run, run_id)
    if run is None or run.status in FINAL_PHASES:
        if run is not None:
            await teardown(db, vast, run_id)
        return
    if run.status == "provisioning":
        return  # start_run sees cancel_requested and cleans up itself (the watchdog if it died)
    finalize(db, run, "cancelled")
    await teardown(db, vast, run_id)


# --- starting a run --------------------------------------------------------------------------------


async def start_run(
    db: Session,
    vast: VastClient,
    run_id: str,
    *,
    public_url: str,
    image: str,
    hmac_key: str,
    team_cap_usd: float,
    hf_token: str | None = None,
    gguf_quant: str = "q4_k_m",
) -> None:
    """Rent the cheapest suitable GPU and start the runner on it. Safe to retry: only a queued or preempted
    run is picked up, and any failure leaves no machine behind."""
    existing = db.get(Run, run_id)
    is_resume = existing is not None and existing.status == "preempted"
    claimed = db.execute(
        update(Run).where(Run.id == run_id, Run.status.in_(("queued", "preempted")))
        .values(status="provisioning", last_heartbeat_at=_now())
    ).rowcount
    db.commit()
    if not claimed:
        return
    run = db.get(Run, run_id)
    db.refresh(run)
    try:
        await _provision(db, vast, run, public_url=public_url, image=image, hmac_key=hmac_key,
                         team_cap_usd=team_cap_usd, hf_token=hf_token, gguf_quant=gguf_quant,
                         is_resume=is_resume)
    except BaseException as exc:
        await fail(db, vast, run, "unknown", f"{type(exc).__name__}: {exc}")
        await _destroy_by_label(vast, run.id)
        if not isinstance(exc, Exception):
            raise
        log.exception("start_run %s crashed", run_id)


async def _provision(db: Session, vast: VastClient, run: Run, *, public_url: str, image: str, hmac_key: str,
                     team_cap_usd: float, hf_token: str | None, gguf_quant: str,
                     is_resume: bool = False) -> None:
    if run.cancel_requested:
        finalize(db, run, "cancelled")
        return
    user = db.get(User, run.user_id)
    dataset = db.get(Dataset, run.dataset_id) if run.dataset_id else None
    model = get_model(run.model_id)
    if user is None or dataset is None or model is None:
        await fail(db, vast, run, "unknown", "run is missing its owner, dataset or model")
        return
    if problem := limit_problem(db, run, user, team_cap_usd):
        await fail(db, vast, run, problem)
        return
    if run.hf_repo and not hf_token:
        await fail(db, vast, run, "upload_failed", "no Hugging Face token is saved in Settings")
        return

    # Priced exactly like POST /api/runs/estimate (same estimator, same speed ranking), with the decision
    # Autopilot made when the run was created (stored in run_settings, never made again), so the GPU, the worst
    # case checked against the limits and the stored estimate are the ones the person saw before pressing Start.
    stored = db.get(RunSettings, run.id) or _settings_for_older_run(db, run, dataset, user)
    choices = RunChoices.model_validate_json(stored.choices_json)
    basis = Decision.model_validate_json(stored.decision_json)
    speed = choices.speed
    quant = choices.gguf_quant or gguf_quant
    allow_interruptible = choices.advanced.allow_interruptible
    plan = training_plan(model, dataset.n_examples, dataset.n_tokens, basis)
    disk = disk_gb(model)
    try:
        offers = await vast.search_offers(
            offer_query(model, basis, team_cap_usd, include_interruptible=allow_interruptible)
        )
    except VastError as exc:
        await fail(db, vast, run, VAST_ERROR_TO_CODE.get(exc.code, "unknown"), exc.detail or exc.code)
        return
    try:
        estimate = estimate_run(db, user, dataset, model, basis, offers, team_cap_usd, exclude_run_id=run.id,
                                speed=speed)
    except NoOfferFits as exc:
        await fail(db, vast, run, "no_gpu_available", str(exc))
        return
    estimate = estimate.model_copy(update={"decision": basis})
    run.estimate_json = estimate.model_dump_json()
    db.commit()

    spent = run.spent_usd or 0.0
    available = available_budget_usd(db, user, exclude_run_id=run.id)
    remaining_cap = run.cost_cap_usd - spent
    remaining_monthly = available - spent
    budget = min(remaining_cap, remaining_monthly)
    ranked = rank_offers(offers, model, dataset.n_tokens, basis, epochs=plan.epochs, speed=speed)
    candidates = [
        o for o in ranked
        if offer_usd_high(o, model, dataset.n_tokens, plan.epochs) <= budget + 1e-9
    ]
    if not candidates:
        if is_resume and ranked:
            cheapest_high = offer_usd_high(ranked[0], model, dataset.n_tokens, plan.epochs)
            code = "over_run_cap" if spent + cheapest_high > run.cost_cap_usd + 1e-9 else "over_monthly_budget"
            await fail(
                db, vast, run, code,
                f"spent ${spent:.2f} so far; resuming could cost up to ${cheapest_high:.2f} more "
                f"(cap ${run.cost_cap_usd:.2f}, budget left ${available:.2f})",
            )
            return
        await fail(db, vast, run, "no_gpu_available",
                   f"{len(offers)} offers found; the cheapest could cost up to ${estimate.usd_high:.2f}, "
                   f"more than ${budget:.2f}")
        return

    token = run_token(hmac_key, run.id, "events")
    if is_resume and run.jobspec_json and run.jobspec_json != "{}":
        spec_json = run.jobspec_json
    else:
        spec = compile_jobspec(run=run, dataset=dataset, model=model, plan=plan, public_url=public_url,
                               token=run_token(hmac_key, run.id, "data"),
                               hf_token_env=HF_TOKEN_ENV if run.hf_repo else None, gguf_quant=quant,
                               compare=choices.compare, allow_interruptible=allow_interruptible)
        spec_json = spec.model_dump_json()
        run.jobspec_json = spec_json
        db.commit()
    env = {JOBSPEC_ENV: base64.b64encode(spec_json.encode()).decode(), CALLBACK_TOKEN_ENV: token}
    if run.hf_repo and hf_token:
        env[HF_TOKEN_ENV] = hf_token

    label = label_for(install_id_for(hmac_key), run.id)
    tried: list[str] = []
    for offer in candidates[:MAX_CREATE_TRIES]:
        db.refresh(run)
        if run.cancel_requested:
            finalize(db, run, "cancelled")
            return
        try:
            vast_id = await vast.create_instance(
                offer.id, image=image, env=env, disk_gb=disk, label=label, onstart=ONSTART,
                bid_price_usd=offer.dph_usd if offer.interruptible else None,
            )
        except VastError as exc:
            tried.append(f"offer {offer.id}: {exc.code}")
            if exc.code in LOST_REPLY_CODES:
                # A timeout or a 5xx after Vast may already have rented the machine: look before renting
                # another one, or the run would pay for two and the sweep would later destroy one.
                if await _adopt_lost_rental(db, vast, run, offer, label, exc):
                    return
                if run.status not in ACTIVE_PHASES:
                    return  # could not look, so the run was stopped rather than risk a second machine
            if exc.code in ("offer_gone", "unavailable"):
                continue
            await fail(db, vast, run, VAST_ERROR_TO_CODE.get(exc.code, "unknown"), exc.detail or exc.code)
            await _destroy_by_label(vast, run.id)
            return
        await _record_rental(db, vast, run, offer, vast_id, label)
        return

    await fail(db, vast, run, "no_gpu_available", "; ".join(tried))
    await _destroy_by_label(vast, run.id)


def _settings_for_older_run(db: Session, run: Run, dataset: Dataset, user: User) -> RunSettings:
    """A run queued before Autopilot existed (no run_settings): its choices are its model and effort, decided once
    now (not fitted to offers: the cap check below still refuses anything over the cap) and stored like any other."""
    choices = RunChoices(dataset_id=dataset.id, model_id=run.model_id, effort=run.effort)
    budget = min(run.cost_cap_usd, available_budget_usd(db, user, exclude_run_id=run.id))
    decision = decide(autopilot_input(dataset, choices, budget))
    row = RunSettings(run_id=run.id, choices_json=choices.model_dump_json(), decision_json=decision.model_dump_json())
    db.add(row)
    db.commit()
    return row


async def _adopt_lost_rental(db: Session, vast: VastClient, run: Run, offer: Offer, label: str,
                             exc: VastError) -> bool:
    """After a create whose reply was lost: if Vast has machines under this run's label, keep one (record it
    as this run's machine) and destroy the others. True when a machine was adopted. When Vast cannot even be
    asked, the run fails (and the sweep removes whatever was rented) instead of renting another machine."""
    try:
        found = [i for i in await vast.list_instances() if label_is_for_run(i.label, run.id)]
    except VastError as list_exc:
        await fail(db, vast, run, VAST_ERROR_TO_CODE.get(exc.code, "unknown"),
                   f"renting answered {exc.code} ({exc.detail}); checking for the machine failed: {list_exc}")
        return False
    if not found:
        return False
    keep, *extras = sorted(found, key=lambda i: i.id)
    for extra in extras:
        try:
            await vast.destroy_instance(extra.id)
        except Exception as destroy_exc:  # noqa: BLE001 - the orphan sweep retries machines nobody owns
            log.warning("could not destroy extra instance %s of run %s: %s", extra.id, run.id, destroy_exc)
    log.warning("run %s: renting answered %s, but Vast has instance %s under its label; adopting it",
                run.id, exc.code, keep.id)
    await _record_rental(db, vast, run, offer, keep.id, label, dph_usd=max(offer.dph_usd, keep.dph_usd))
    return True


async def _record_rental(db: Session, vast: VastClient, run: Run, offer: Offer, vast_id: int, label: str,
                         *, dph_usd: float | None = None) -> None:
    now = _now()
    dph = dph_usd if dph_usd is not None else offer.dph_usd
    db.add(Instance(run_id=run.id, vast_id=vast_id, offer_id=offer.id, label=label, status="running",
                    dph_usd=dph, created_at=now))
    run.gpu_name, run.dph_usd = offer.gpu_name, dph
    run.started_at, run.last_heartbeat_at = now, now
    model = get_model(run.model_id)
    transfer = round(transfer_usd(offer, model), 6) if model is not None else 0.0
    if transfer > 0 or db.get(RunCharge, run.id) is not None:
        # Billed by Vast as the machine downloads and uploads: count it from the start.
        db.merge(RunCharge(run_id=run.id, transfer_usd=transfer))
    prep = db.get(RunPreemption, run.id)
    if prep is not None:
        prep.current_interruptible = offer.interruptible
    elif offer.interruptible:
        db.add(RunPreemption(run_id=run.id, preemptions=0, current_interruptible=True, prior_spent_usd=0.0))
    db.flush()
    fixed = fixed_usd(db, run.id)
    if fixed > 0:
        run.spent_usd = fixed
    db.commit()
    moved = db.execute(
        update(Run).where(Run.id == run.id, Run.status == "provisioning").values(status="booting")
    ).rowcount
    db.commit()
    db.refresh(run)
    if not moved or run.cancel_requested:  # cancelled (or ended) while we were renting
        if run.status in ACTIVE_PHASES:
            finalize(db, run, "cancelled")
        await teardown(db, vast, run.id)


# --- watchdog and orphan sweep ---------------------------------------------------------------------


async def watchdog(
    db: Session, vast: VastClient | None, now: datetime | None = None, *, enqueue: Enqueue | None = None
) -> None:
    """Every minute: refresh spend, enforce the cap, catch silent or dead machines, finish cancels, and
    shut down machines still held by runs that already ended.

    Without a Vast client the runs are still stopped (cap, timeouts, cancels); their machines cannot be
    destroyed, so teardown logs them loudly and every tick tries again."""
    now = now or _now()
    # Queued too long: the job was lost or crashed before renting. Nothing was rented, so nothing was
    # charged (spent stays 0), and failing it frees its cap from the person's monthly budget.
    for run in db.scalars(select(Run).where(Run.status == "queued")).all():
        if now - aware(run.created_at) > QUEUED_TIMEOUT:
            finalize(db, run, "failed", "unknown", "the worker never started this run", at=now)
    for run in db.scalars(select(Run).where(Run.status.in_(ACTIVE_PHASES - {"queued"}))).all():
        try:
            await _watch_one(db, vast, run, now, enqueue=enqueue)
        except Exception:
            log.exception("watchdog failed for run %s", run.id)

    held = select(Instance.run_id).join(Run, Run.id == Instance.run_id).where(
        Instance.status.in_(LIVE_INSTANCE if vast is None else ("creating", "running")),
        Run.status.in_(FINAL_PHASES),
    )
    for run_id in set(db.scalars(held).all()):
        await teardown(db, vast, run_id)


async def _handle_preemption(
    db: Session, vast: VastClient | None, run: Run, inst: Instance, *, now: datetime, reason: str,
    enqueue: Enqueue | None = None,
) -> None:
    """An interruptible machine was taken back: destroy it, bank its spend, and either schedule a resume
    (up to MAX_PREEMPTIONS times while budget remains) or fail cleanly."""
    await teardown(db, vast, run.id)

    db.refresh(run)
    if run.status not in RENTED_PHASES or run.cancel_requested:
        return

    spent = spend_at(run, now, fixed_usd(db, run.id))
    prep = db.get(RunPreemption, run.id)
    preemptions = prep.preemptions if prep is not None else 0

    if preemptions >= MAX_PREEMPTIONS:
        if finalize(db, run, "failed", "preempt_limit",
                    f"preempted more than {MAX_PREEMPTIONS} times; instance {inst.vast_id} was {reason}", at=now) and prep is not None:
            prep.prior_spent_usd = spent
            prep.current_interruptible = False
            db.commit()
        return

    user = db.get(User, run.user_id)
    available = available_budget_usd(db, user, exclude_run_id=run.id) if user is not None else 0.0
    if spent >= run.cost_cap_usd - 1e-9:
        if finalize(db, run, "failed", "over_run_cap",
                    f"spent ${spent:.2f} of ${run.cost_cap_usd:.2f} before preemption", at=now) and prep is not None:
            prep.prior_spent_usd = spent
            prep.current_interruptible = False
            db.commit()
        return
    if spent >= available - 1e-9:
        if finalize(db, run, "failed", "over_monthly_budget",
                    f"spent ${spent:.2f} of ${available:.2f} remaining monthly budget before preemption", at=now) and prep is not None:
            prep.prior_spent_usd = spent
            prep.current_interruptible = False
            db.commit()
        return

    moved = db.execute(
        update(Run)
        .where(Run.id == run.id, Run.status.in_(RENTED_PHASES), Run.cancel_requested.is_(False))
        .values(
            status="preempted",
            started_at=None,
            gpu_name=None,
            dph_usd=None,
            spent_usd=spent,
            last_heartbeat_at=now,
        )
    ).rowcount
    if not moved:
        db.rollback()
        return

    if prep is None:
        prep = RunPreemption(run_id=run.id, preemptions=0, current_interruptible=False, prior_spent_usd=0.0)
        db.add(prep)
    prep.prior_spent_usd = spent
    prep.current_interruptible = False
    prep.preemptions += 1
    prep.preempted_at = now
    charge = db.get(RunCharge, run.id)
    if charge is not None:
        charge.transfer_usd = 0.0
    db.commit()
    db.refresh(run)
    log.info("run %s preempted (attempt %d of %d); scheduling resume", run.id, prep.preemptions, MAX_PREEMPTIONS)
    if enqueue is not None:
        try:
            await enqueue("start_run", run.id)
        except Exception as exc:  # noqa: BLE001 - watchdog retries or times out preempted runs
            log.warning("could not enqueue resume for %s: %s", run.id, exc)


async def _watch_one(
    db: Session, vast: VastClient | None, run: Run, now: datetime, *, enqueue: Enqueue | None = None
) -> None:
    last_sign = aware(run.last_heartbeat_at) or aware(run.started_at) or aware(run.created_at)
    if run.status == "preempted":
        if run.cancel_requested:
            finalize(db, run, "cancelled", at=now)
            await teardown(db, vast, run.id)
        elif now - last_sign > PREEMPTED_TIMEOUT:
            finalize(db, run, "failed", "no_gpu_available", "resuming on another GPU did not start in time", at=now)
            await teardown(db, vast, run.id)
        return
    if run.status == "provisioning":
        if now - last_sign > PROVISION_TIMEOUT:  # the worker died while renting
            if run.cancel_requested:
                finalize(db, run, "cancelled", at=now)
            else:
                finalize(db, run, "failed", "unknown", "renting a GPU did not finish in time", at=now)
            await teardown(db, vast, run.id)
            await _destroy_by_label(vast, run.id)
        return

    if run.cancel_requested:
        finalize(db, run, "cancelled", at=now)
        await teardown(db, vast, run.id)
        return

    spent = spend_at(run, now, fixed_usd(db, run.id))
    if spent >= run.cost_cap_usd:
        finalize(db, run, "failed", "over_run_cap", f"spent ${spent:.2f} of ${run.cost_cap_usd:.2f}", at=now)
        await teardown(db, vast, run.id)
        return
    run.spent_usd = spent
    db.commit()

    prep = db.get(RunPreemption, run.id)
    for inst in db.scalars(select(Instance).where(Instance.run_id == run.id,
                                                  Instance.status.in_(("creating", "running")))).all():
        if vast is None:
            break  # cannot ask Vast: rely on the heartbeat timeout instead
        try:
            info = await vast.show_instance(inst.vast_id)
        except VastError:
            continue  # Vast unreachable: rely on the heartbeat timeout instead
        if info is None or info.state == "exited":
            reason = info.state if info else "gone"
            if prep is not None and prep.current_interruptible:
                await _handle_preemption(db, vast, run, inst, now=now, reason=reason, enqueue=enqueue)
                return
            finalize(db, run, "failed", "gpu_lost", f"instance {inst.vast_id} is {reason}", at=now)
            await teardown(db, vast, run.id)
            return

    limit = BOOT_TIMEOUT if run.status == "booting" else HEARTBEAT_TIMEOUT
    if now - last_sign > limit:
        code = "boot_timeout" if run.status == "booting" else "heartbeat_timeout"
        finalize(db, run, "failed", code, f"no word from the runner since {last_sign.isoformat()}", at=now)
        await teardown(db, vast, run.id)


async def orphan_sweep(db: Session, vast: VastClient | None, *, install_id: str) -> None:
    """Every 5 minutes: destroy this install's `tuneflow-<install id>-*` machines that no active run owns,
    fail active runs that lost theirs, and retry destroys that failed earlier. Machines of other installs
    on the same Vast.ai account are never touched."""
    if vast is None:
        if gpu_still_rented(db):
            log.error("GPU STILL RENTED: the orphan sweep cannot run because Vast.ai is not connected. Save "
                      "the Vast.ai key in Settings.")
        return
    for inst in db.scalars(select(Instance).where(Instance.status == "destroy_failed")).all():
        try:
            await vast.destroy_instance(inst.vast_id)
        except Exception as exc:  # noqa: BLE001
            log.warning("retrying destroy of %s failed again: %s", inst.vast_id, exc)
            continue
        inst.status, inst.destroyed_at = "destroyed", _now()
        db.commit()

    for pg in db.scalars(
        select(PlaygroundSession).where(
            PlaygroundSession.mode == "gpu",
            PlaygroundSession.status == "destroy_failed",
            PlaygroundSession.vast_instance_id.is_not(None),
        )
    ).all():
        try:
            await vast.destroy_instance(pg.vast_instance_id)
        except Exception as exc:  # noqa: BLE001
            log.warning("retrying destroy of playground %s (%s) failed again: %s", pg.id, pg.vast_instance_id, exc)
            continue
        pg.status, pg.stopped_at = "stopped", _now()
        db.commit()

    try:
        live = await vast.list_instances()
    except VastError as exc:
        log.warning("orphan sweep could not list instances: %s", exc)
        return
    live_ids = {info.id for info in live}
    for info in live:
        run_id = run_id_in_label(db, info.label, install_id)
        if run_id is None:
            continue  # not ours
        if run_id.startswith("pg_"):
            pg = db.get(PlaygroundSession, run_id)
            owned_pg = (
                pg is not None
                and pg.mode == "gpu"
                and pg.status in ("starting", "ready")
                and pg.vast_instance_id == info.id
            )
            if owned_pg:
                continue
            try:
                await vast.destroy_instance(info.id)
            except Exception as exc:  # noqa: BLE001
                log.warning("orphan sweep could not destroy playground %s: %s", info.id, exc)
                if pg is not None:
                    pg.status = "destroy_failed"
                    db.commit()
                continue
            log.info("orphan sweep destroyed playground instance %s (%s)", info.id, info.label)
            if pg is not None and pg.status in ("starting", "ready", "destroy_failed"):
                pg.status, pg.stopped_at = "stopped", _now()
                db.commit()
            continue
        run = db.get(Run, run_id)
        if run is not None and run.status == "provisioning":
            continue  # start_run may be between renting and recording it
        row = db.scalars(select(Instance).where(Instance.vast_id == info.id)).first()
        owned = (run is not None and run.status in ACTIVE_PHASES and row is not None
                 and row.run_id == run.id and row.status in ("creating", "running"))
        if owned:
            continue
        try:
            await vast.destroy_instance(info.id)
        except Exception as exc:  # noqa: BLE001
            log.warning("orphan sweep could not destroy %s: %s", info.id, exc)
            if row is not None:
                row.status = "destroy_failed"
                db.commit()
            continue
        log.info("orphan sweep destroyed instance %s (%s)", info.id, info.label)
        if row is not None:
            row.status, row.destroyed_at = "destroyed", _now()
            db.commit()
        # A stray copy (e.g. from a lost create reply or an earlier preempted attempt) is not a lost GPU:
        # fail the run only when it should own a live machine and none of the machines it recorded is still alive.
        if run is not None and run.status in RENTED_PHASES and not _owns_live_instance(db, run.id, live_ids):
            await fail(db, vast, run, "gpu_lost", f"instance {info.id} was not the one this run recorded")


def _owns_live_instance(db: Session, run_id: str, live_ids: set[int]) -> bool:
    recorded = db.scalars(select(Instance.vast_id).where(Instance.run_id == run_id,
                                                         Instance.status.in_(("creating", "running")))).all()
    return any(vast_id in live_ids for vast_id in recorded)


# --- runner callbacks ------------------------------------------------------------------------------


def record_events(db: Session, run: Run, events: list[dict]) -> bool:
    """Store and apply validated runner events (packages/jobspec/events.schema.json), in seq order.

    Idempotent per seq: an event already stored is skipped. Heartbeats only refresh last_heartbeat_at
    and are not stored. Events for a run that already ended are ignored so a former host cannot alter
    its metrics or grow run_events. Returns True when this batch ended the run (the caller then has
    the GPU shut down).
    """
    now = _now()
    ended = False
    prep = db.get(RunPreemption, run.id)
    seq_offset = (prep.preemptions if prep is not None else 0) * ATTEMPT_SEQ_STRIDE
    stored_seqs = [seq_offset + e["seq"] for e in events]
    seen = set(db.scalars(select(RunEvent.seq).where(
        RunEvent.run_id == run.id, RunEvent.seq.in_(stored_seqs))).all())
    for event in sorted(events, key=lambda e: e["seq"]):
        kind = event["kind"]
        active = run.status in ACTIVE_PHASES
        if not active:
            continue
        run.last_heartbeat_at = now  # any event is a sign of life
        stored_seq = seq_offset + event["seq"]
        if kind == "heartbeat" or stored_seq in seen:
            continue
        seen.add(stored_seq)
        data = {k: v for k, v in event.items() if k not in ("run_id", "seq", "ts", "kind")}
        ts = datetime.fromisoformat(event["ts"]) if isinstance(event["ts"], str) else event["ts"]
        db.add(RunEvent(run_id=run.id, seq=stored_seq, kind=kind, ts=aware(ts), data_json=json.dumps(data)))
        if run.cancel_requested:
            continue

        if kind == "status":
            status = data["status"]
            phase = STAGE_TO_PHASE[status]
            run.stage = status
            if phase == "ready":
                db.commit()
                ended = finalize(db, run, "ready") or ended
            elif phase == "failed":
                db.commit()
                ended = finalize(db, run, "failed", run.failure_code or "unknown", run.failure_detail) or ended
            else:
                run.status = phase
                if status == "load_and_train":
                    run.eta_seconds = None
        elif kind == "metric":
            progress = data.get("values", {}).get("progress")
            if isinstance(progress, int | float) and 0 <= progress <= 1:
                run.progress = float(progress)
                run.eta_seconds = _eta(db, run.id, aware(ts), float(progress))
        elif kind == "artifact":
            db.add(Artifact(run_id=run.id, kind=data["artifact_kind"], uri=data["uri"],
                            size_bytes=data.get("size_bytes"), meta_json=json.dumps(data.get("meta") or {})))
        elif kind == "failure":
            run.failure_code, run.failure_detail = data["code"], data.get("detail")
    db.commit()
    return ended


def _eta(db: Session, run_id: str, ts: datetime, progress: float) -> int | None:
    """Seconds left in training, from how long the progress so far took since load_and_train began."""
    began = db.scalars(
        select(RunEvent.ts).where(RunEvent.run_id == run_id, RunEvent.kind == "status",
                                  RunEvent.data_json.contains('"load_and_train"')).order_by(RunEvent.seq.desc())
    ).first()
    if began is None or progress <= 0:
        return None
    elapsed = max(0.0, (ts - aware(began)).total_seconds())
    return int(elapsed * (1 - progress) / progress)
