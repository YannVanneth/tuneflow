"""The life of a training run on a rented Vast.ai GPU.

    queued -> provisioning -> booting -> training -> checking -> exporting -> saving -> ready
                                       (any phase) -> failed | cancelled

Cost safety (CLAUDE.md hard rule 6):
- every rented machine is recorded in `instances` right after it is rented, and destroyed when its run
  ends: by start_run's own failure path, by finish_run/cancel_run, by the watchdog (silent machine,
  spend cap, machine gone, finished run still holding a machine) and by the orphan sweep (any
  `tuneflow-*` machine no active run owns, plus retries of destroys that failed);
- a run never starts above its own cap, the team's per-run limit or the person's monthly budget left;
- while a run is going, spent_usd = dph x hours rented, refreshed every watchdog tick (once a minute).

The functions here take a SQLAlchemy session and a VastClient, so tests drive them with FakeVast.
"""

from __future__ import annotations

import base64
import json
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from tuneflow_api.estimator import TrainPlan, rank_offers, required_vram_gb, training_plan
from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.models import Artifact, Dataset, Instance, Run, RunEvent, User
from tuneflow_api.providers.vast.types import Offer, OfferQuery, VastClient, VastError
from tuneflow_api.runs.budget import remaining_budget_usd
from tuneflow_api.runs.jobspec_compiler import CALLBACK_TOKEN_ENV, HF_TOKEN_ENV, compile_jobspec
from tuneflow_api.runs.schemas import (
    ACTIVE_PHASES,
    FINAL_PHASES,
    STAGE_TO_PHASE,
    Estimate,
    ModelCard,
)
from tuneflow_api.runs.tokens import run_token

log = logging.getLogger(__name__)

LABEL_PREFIX = "tuneflow-"
JOBSPEC_ENV = "TF_JOBSPEC_B64"
ONSTART = f'echo "${JOBSPEC_ENV}" | base64 -d > /job.json && tuneflow-runner run --spec /job.json'
MAX_CREATE_TRIES = 3
PROVISION_TIMEOUT = timedelta(minutes=10)
BOOT_TIMEOUT = timedelta(minutes=25)
HEARTBEAT_TIMEOUT = timedelta(minutes=10)
OVERHEAD_HOURS = 0.25  # boot, model download, merge and export
LIVE_INSTANCE = ("creating", "running", "destroy_failed")
RENTED_PHASES = frozenset(ACTIVE_PHASES - {"queued", "provisioning"})

VAST_ERROR_TO_CODE = {
    "auth": "vast_key_invalid",
    "insufficient_credit": "vast_low_credit",
    "offer_gone": "no_gpu_available",
    "unavailable": "no_gpu_available",
}


def label_for(run_id: str) -> str:
    return f"{LABEL_PREFIX}{run_id}"


def _now() -> datetime:
    return datetime.now(UTC)


def aware(dt: datetime | None) -> datetime | None:
    """SQLite hands back naive datetimes; every stored time is UTC."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


# --- money -----------------------------------------------------------------------------------------


def reserved_usd(db: Session, user_id: int, *, exclude_run_id: str | None = None) -> float:
    """Money this person's other active runs may still spend (cap - spent so far)."""
    q = select(func.coalesce(func.sum(Run.cost_cap_usd - Run.spent_usd), 0.0)).where(
        Run.user_id == user_id, Run.status.in_(ACTIVE_PHASES)
    )
    if exclude_run_id:
        q = q.where(Run.id != exclude_run_id)
    return max(0.0, float(db.scalar(q) or 0.0))


def available_budget_usd(db: Session, user: User, *, exclude_run_id: str | None = None) -> float:
    """Monthly budget left once every other active run is allowed to reach its cap."""
    left = remaining_budget_usd(db, user) - reserved_usd(db, user.id, exclude_run_id=exclude_run_id)
    return max(0.0, round(left, 2))


def limit_problem(db: Session, run: Run, user: User, team_cap_usd: float) -> str | None:
    """The ErrorCode that forbids starting this run, or None."""
    if run.cost_cap_usd > team_cap_usd + 1e-9:
        return "over_run_cap"
    if run.cost_cap_usd > available_budget_usd(db, user, exclude_run_id=run.id) + 1e-9:
        return "over_monthly_budget"
    return None


def estimate_hours(model: ModelCard, n_tokens: int, plan: TrainPlan, offer: Offer | None = None) -> float:
    """A cautious wall-time guess used to pick and cap the GPU. The estimator task owns the precise
    estimate shown before starting; this only has to stay on the safe (long) side."""
    tokens_per_sec = 9000.0 / max(model.size_b, 0.5)  # an RTX 4090-class GPU, QLoRA
    if offer is not None and offer.dlperf:
        tokens_per_sec *= max(0.5, min(3.0, offer.dlperf / 60.0))
    return OVERHEAD_HOURS + (max(n_tokens, 1) * plan.epochs) / tokens_per_sec / 3600.0


def usd_high(dph_usd: float, hours: float) -> float:
    return 1.5 * dph_usd * hours + dph_usd * 0.25


def spend_at(run: Run, at: datetime) -> float:
    """dph x hours rented, never shown above cap + one minute of price."""
    started = aware(run.started_at)
    if started is None or not run.dph_usd:
        return run.spent_usd or 0.0
    hours = max(0.0, (at - started).total_seconds() / 3600.0)
    return round(min(run.dph_usd * hours, run.cost_cap_usd + run.dph_usd / 60.0), 6)


# --- ending a run ----------------------------------------------------------------------------------


def finalize(db: Session, run: Run, status: str, code: str | None = None, detail: str | None = None,
             *, at: datetime | None = None) -> bool:
    """Move an active run to a final status. False (and no change) when it already ended, so a late
    callback or a second worker can never reopen or overwrite a finished run."""
    at = at or _now()
    values: dict = {"status": status, "finished_at": at, "spent_usd": spend_at(run, at)}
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
    return bool(changed)


async def teardown(db: Session, vast: VastClient, run_id: str) -> bool:
    """Destroy every machine this run rented. True when none is left running."""
    all_gone = True
    rows = db.scalars(select(Instance).where(Instance.run_id == run_id, Instance.status.in_(LIVE_INSTANCE)))
    for inst in rows.all():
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


async def _destroy_by_label(vast: VastClient, run_id: str) -> None:
    """Destroy machines Vast has under this run's label that we never recorded (lost create replies)."""
    try:
        for info in await vast.list_instances():
            if info.label == label_for(run_id):
                await vast.destroy_instance(info.id)
    except Exception as exc:  # noqa: BLE001 - the orphan sweep is the backstop
        log.warning("cleanup by label for %s failed: %s", run_id, exc)


async def fail(db: Session, vast: VastClient, run: Run, code: str, detail: str | None = None) -> None:
    finalize(db, run, "failed", code, detail)
    await teardown(db, vast, run.id)


async def finish_run(db: Session, vast: VastClient, run_id: str) -> None:
    """Worker job after the runner reported succeeded/failed: shut the GPU down."""
    run = db.get(Run, run_id)
    if run is not None and run.status in FINAL_PHASES:
        await teardown(db, vast, run_id)


async def cancel_run(db: Session, vast: VastClient, run_id: str) -> None:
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
    """Rent the cheapest suitable GPU and start the runner on it. Safe to retry: only a queued run is
    picked up, and any failure leaves no machine behind."""
    claimed = db.execute(
        update(Run).where(Run.id == run_id, Run.status == "queued")
        .values(status="provisioning", last_heartbeat_at=_now())
    ).rowcount
    db.commit()
    if not claimed:
        return
    run = db.get(Run, run_id)
    db.refresh(run)
    try:
        await _provision(db, vast, run, public_url=public_url, image=image, hmac_key=hmac_key,
                         team_cap_usd=team_cap_usd, hf_token=hf_token, gguf_quant=gguf_quant)
    except BaseException as exc:
        await fail(db, vast, run, "unknown", f"{type(exc).__name__}: {exc}")
        await _destroy_by_label(vast, run.id)
        if not isinstance(exc, Exception):
            raise
        log.exception("start_run %s crashed", run_id)


async def _provision(db: Session, vast: VastClient, run: Run, *, public_url: str, image: str, hmac_key: str,
                     team_cap_usd: float, hf_token: str | None, gguf_quant: str) -> None:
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

    plan = training_plan(model, dataset.n_examples, dataset.n_tokens, run.effort)
    hours = estimate_hours(model, dataset.n_tokens, plan)
    disk_gb = max(60.0, round(model.size_b * 5 + 40))
    query = OfferQuery(min_gpu_ram_gb=required_vram_gb(model, run.effort),
                       max_dph_usd=round(run.cost_cap_usd / hours, 4), min_disk_gb=disk_gb)
    try:
        offers = await vast.search_offers(query)
    except VastError as exc:
        await fail(db, vast, run, VAST_ERROR_TO_CODE.get(exc.code, "unknown"), exc.detail or exc.code)
        return
    budget = min(run.cost_cap_usd, available_budget_usd(db, user, exclude_run_id=run.id))
    candidates = [
        o for o in rank_offers(offers, model, dataset.n_tokens, run.effort)
        if usd_high(o.dph_usd, estimate_hours(model, dataset.n_tokens, plan, o)) <= budget
    ]
    if not candidates:
        await fail(db, vast, run, "no_gpu_available", f"{len(offers)} offers found, none fits ${budget:.2f}")
        return

    token = run_token(hmac_key, run.id, "events")
    spec = compile_jobspec(run=run, dataset=dataset, model=model, plan=plan, public_url=public_url,
                           token=run_token(hmac_key, run.id, "data"),
                           hf_token_env=HF_TOKEN_ENV if run.hf_repo else None, gguf_quant=gguf_quant)
    spec_json = spec.model_dump_json()
    env = {JOBSPEC_ENV: base64.b64encode(spec_json.encode()).decode(), CALLBACK_TOKEN_ENV: token}
    if run.hf_repo and hf_token:
        env[HF_TOKEN_ENV] = hf_token
    run.jobspec_json = spec_json
    db.commit()

    tried: list[str] = []
    for offer in candidates[:MAX_CREATE_TRIES]:
        db.refresh(run)
        if run.cancel_requested:
            finalize(db, run, "cancelled")
            return
        try:
            vast_id = await vast.create_instance(offer.id, image=image, env=env, disk_gb=disk_gb,
                                                 label=label_for(run.id), onstart=ONSTART)
        except VastError as exc:
            tried.append(f"offer {offer.id}: {exc.code}")
            if exc.code in ("offer_gone", "unavailable"):
                continue
            await fail(db, vast, run, VAST_ERROR_TO_CODE.get(exc.code, "unknown"), exc.detail or exc.code)
            await _destroy_by_label(vast, run.id)
            return
        await _record_rental(db, vast, run, offer, vast_id, model, dataset, plan)
        return

    await fail(db, vast, run, "no_gpu_available", "; ".join(tried))
    await _destroy_by_label(vast, run.id)


async def _record_rental(db: Session, vast: VastClient, run: Run, offer: Offer, vast_id: int, model: ModelCard,
                         dataset: Dataset, plan: TrainPlan) -> None:
    now = _now()
    hours = estimate_hours(model, dataset.n_tokens, plan, offer)
    usd = offer.dph_usd * hours
    estimate = Estimate(
        gpu_name=offer.gpu_name, dph_usd=offer.dph_usd, hours=round(hours, 2), usd=round(usd, 2),
        usd_high=round(usd_high(offer.dph_usd, hours), 2),
        explanations=[(f"Rented a {offer.gpu_name} with {offer.gpu_ram_gb:g} GB of memory for "
                       f"${offer.dph_usd:.2f} an hour, the cheapest machine that fits.")],
        fits_run_cap=True, remaining_budget_usd=0.0, fits_monthly_budget=True,
    )
    db.add(Instance(run_id=run.id, vast_id=vast_id, offer_id=offer.id, label=label_for(run.id), status="running",
                    dph_usd=offer.dph_usd, created_at=now))
    if not run.estimate_json:
        run.estimate_json = estimate.model_dump_json()
    run.gpu_name, run.dph_usd = offer.gpu_name, offer.dph_usd
    run.started_at, run.last_heartbeat_at = now, now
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


async def watchdog(db: Session, vast: VastClient, now: datetime | None = None) -> None:
    """Every minute: refresh spend, enforce the cap, catch silent or dead machines, finish cancels, and
    shut down machines still held by runs that already ended."""
    now = now or _now()
    for run in db.scalars(select(Run).where(Run.status.in_(ACTIVE_PHASES - {"queued"}))).all():
        try:
            await _watch_one(db, vast, run, now)
        except Exception:
            log.exception("watchdog failed for run %s", run.id)

    held = select(Instance.run_id).join(Run, Run.id == Instance.run_id).where(
        Instance.status.in_(("creating", "running")), Run.status.in_(FINAL_PHASES)
    )
    for run_id in set(db.scalars(held).all()):
        await teardown(db, vast, run_id)


async def _watch_one(db: Session, vast: VastClient, run: Run, now: datetime) -> None:
    last_sign = aware(run.last_heartbeat_at) or aware(run.started_at) or aware(run.created_at)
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

    spent = spend_at(run, now)
    if spent >= run.cost_cap_usd:
        finalize(db, run, "failed", "over_run_cap", f"spent ${spent:.2f} of ${run.cost_cap_usd:.2f}", at=now)
        await teardown(db, vast, run.id)
        return
    run.spent_usd = spent
    db.commit()

    for inst in db.scalars(select(Instance).where(Instance.run_id == run.id,
                                                  Instance.status.in_(("creating", "running")))).all():
        try:
            info = await vast.show_instance(inst.vast_id)
        except VastError:
            continue  # Vast unreachable: rely on the heartbeat timeout instead
        if info is None or info.state == "exited":
            finalize(db, run, "failed", "gpu_lost", f"instance {inst.vast_id} is {info.state if info else 'gone'}",
                     at=now)
            await teardown(db, vast, run.id)
            return

    limit = BOOT_TIMEOUT if run.status == "booting" else HEARTBEAT_TIMEOUT
    if now - last_sign > limit:
        code = "boot_timeout" if run.status == "booting" else "heartbeat_timeout"
        finalize(db, run, "failed", code, f"no word from the runner since {last_sign.isoformat()}", at=now)
        await teardown(db, vast, run.id)


async def orphan_sweep(db: Session, vast: VastClient) -> None:
    """Every 5 minutes: destroy `tuneflow-*` machines that no active run owns, fail active runs that
    lost theirs, and retry destroys that failed earlier."""
    for inst in db.scalars(select(Instance).where(Instance.status == "destroy_failed")).all():
        try:
            await vast.destroy_instance(inst.vast_id)
        except Exception as exc:  # noqa: BLE001
            log.warning("retrying destroy of %s failed again: %s", inst.vast_id, exc)
            continue
        inst.status, inst.destroyed_at = "destroyed", _now()
        db.commit()

    try:
        live = await vast.list_instances()
    except VastError as exc:
        log.warning("orphan sweep could not list instances: %s", exc)
        return
    for info in live:
        if not info.label.startswith(LABEL_PREFIX):
            continue  # not ours
        run_id = info.label[len(LABEL_PREFIX):]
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
        if run is not None and run.status in ACTIVE_PHASES:
            await fail(db, vast, run, "gpu_lost", f"instance {info.id} was not the one this run recorded")


# --- runner callbacks ------------------------------------------------------------------------------


def record_events(db: Session, run: Run, events: list[dict]) -> bool:
    """Store and apply validated runner events (packages/jobspec/events.schema.json), in seq order.

    Idempotent per seq: an event already stored is skipped. Heartbeats only refresh last_heartbeat_at
    and are not stored. Events for a run that already ended are kept for the technical log but never
    change it. Returns True when this batch ended the run (the caller then has the GPU shut down).
    """
    now = _now()
    ended = False
    seen = set(db.scalars(select(RunEvent.seq).where(
        RunEvent.run_id == run.id, RunEvent.seq.in_([e["seq"] for e in events]))).all())
    for event in sorted(events, key=lambda e: e["seq"]):
        kind = event["kind"]
        active = run.status in ACTIVE_PHASES
        if active:
            run.last_heartbeat_at = now  # any event is a sign of life
        if kind == "heartbeat" or event["seq"] in seen:
            continue
        seen.add(event["seq"])
        data = {k: v for k, v in event.items() if k not in ("run_id", "seq", "ts", "kind")}
        ts = datetime.fromisoformat(event["ts"]) if isinstance(event["ts"], str) else event["ts"]
        db.add(RunEvent(run_id=run.id, seq=event["seq"], kind=kind, ts=aware(ts), data_json=json.dumps(data)))
        if not active or run.cancel_requested:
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
