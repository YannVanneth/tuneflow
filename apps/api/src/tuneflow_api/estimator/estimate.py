"""The price shown before a run starts: which GPU, how long, how many dollars, and why, in plain words."""

from sqlalchemy.orm import Session

from tuneflow_api.estimator import (
    rank_offers,
    required_vram_gb,
    result_gb,
    run_phases,
    training_plan,
    transfer_usd,
)
from tuneflow_api.models import Dataset, User
from tuneflow_api.providers.vast.types import Offer, OfferQuery
from tuneflow_api.runs.budget import available_budget_usd
from tuneflow_api.runs.schemas import Effort, Estimate, ModelCard

HIGH_FACTOR = 1.5  # usd_high = 1.5 x the expected total + 15 minutes of price
SLACK_HOURS = 0.25
LONG_SAVE_HOURS = 0.25  # explain the saving time when it takes longer than this


class NoOfferFits(Exception):
    """No offered machine has enough GPU memory for this model."""


def usd_high(usd: float, dph_usd: float) -> float:
    """The pessimistic total for an expected total of `usd` (hourly price and internet charges together)."""
    return HIGH_FACTOR * usd + dph_usd * SLACK_HOURS


def disk_gb(model: ModelCard) -> float:
    """Disk for the base model, the merged copy and the GGUF file."""
    return max(60.0, round(model.size_b * 5 + 40))


def offer_query(model: ModelCard, effort: Effort, team_cap_usd: float) -> OfferQuery:
    """The Vast search behind every price: the estimate shown before starting and the rental itself use this
    same query, so the run rents from the offers the person was priced on. No machine may cost more per hour
    than a whole run may spend."""
    return OfferQuery(min_gpu_ram_gb=required_vram_gb(model, effort), max_dph_usd=team_cap_usd,
                      min_disk_gb=disk_gb(model))


def offer_usd_high(offer: Offer, model: ModelCard, n_tokens: int, epochs: float) -> float:
    """The pessimistic total for renting this offer, rounded like Estimate.usd_high."""
    hours = run_phases(offer, model, n_tokens=n_tokens, epochs=epochs).total_hours
    return round(usd_high(offer.dph_usd * hours + transfer_usd(offer, model), offer.dph_usd), 2)


def _duration(hours: float) -> str:
    minutes = round(hours * 60)
    if minutes < 90:
        return f"about {max(minutes, 1)} minutes"
    return f"about {round(hours, 1):g} hours"


def _money(usd: float) -> str:
    return f"${usd:,.2f}"


def estimate_run(
    db: Session,
    user: User,
    dataset: Dataset,
    model: ModelCard,
    effort: Effort,
    offers: list[Offer],
    run_cap_usd: float,
    *,
    exclude_run_id: str | None = None,
) -> Estimate:
    plan = training_plan(model, dataset.n_examples, dataset.n_tokens, effort)
    ranked = rank_offers(offers, model, dataset.n_tokens, effort, epochs=plan.epochs)
    if not ranked:
        raise NoOfferFits(f"no offer with at least {required_vram_gb(model, effort)} GB of GPU memory")
    best = ranked[0]
    phases = run_phases(best, model, n_tokens=dataset.n_tokens, epochs=plan.epochs)
    hours = phases.total_hours
    net = transfer_usd(best, model)
    usd = best.dph_usd * hours + net
    high = usd_high(usd, best.dph_usd)
    remaining = available_budget_usd(db, user, exclude_run_id=exclude_run_id)

    usd_r, high_r = round(usd, 2), round(high, 2)
    fits_cap = high_r <= run_cap_usd
    fits_budget = high_r <= remaining
    need = required_vram_gb(model, effort)

    explanations = [
        (f"Using the {best.gpu_name} GPU, which has {best.gpu_ram_gb:.0f} GB of memory, because this "
        f"model needs at least {need:.0f} GB to learn."),
        (f"It has the lowest expected total cost of the {len(ranked)} suitable machines available right now."
         if len(ranked) > 1 else "It is the only suitable machine available right now."),
        (f"Learning from your {dataset.n_examples:,} examples should take {_duration(phases.train_hours)}, "
         f"plus {_duration(phases.boot_hours)} to start the machine and load the model and "
         f"{_duration(phases.check_hours + phases.export_hours + phases.save_hours)} to check and save the "
         f"result."),
    ]
    if phases.save_hours + phases.export_hours >= LONG_SAVE_HOURS:
        explanations.append(
            f"Saving takes {_duration(phases.export_hours + phases.save_hours)} because the finished AI is "
            f"about {result_gb(model):.0f} GB to prepare and upload."
        )
    if net >= 0.01:
        explanations.append(
            f"This machine also charges about {_money(net)} for internet use, to download the model and "
            f"upload the result."
        )
    explanations.append(
        f"At {_money(best.dph_usd)} per hour this should cost about {_money(usd_r)}, and we plan for up to "
        f"{_money(high_r)} in case it runs slower."
    )
    if not fits_cap:
        explanations.append(
            f"That is more than the {_money(run_cap_usd)} one training may spend, so choose a smaller model or "
            f"a quicker effort, or ask your admin to raise the limit."
        )
    if not fits_budget:
        explanations.append(
            f"That is more than the {_money(remaining)} left in your monthly budget, so ask your admin to "
            f"raise it."
        )

    return Estimate(
        gpu_name=best.gpu_name,
        dph_usd=round(best.dph_usd, 4),
        hours=round(hours, 2),
        usd=usd_r,
        usd_high=high_r,
        explanations=explanations,
        fits_run_cap=fits_cap,
        remaining_budget_usd=remaining,
        fits_monthly_budget=fits_budget,
    )
