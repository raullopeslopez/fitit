"""Compone el escenario condicional de gasto civil de projection/1 (#463)."""

from datetime import UTC

from .energy_projection_contract import (
    Basal, DayWindow, KcalRange, NetActivity, Projection, ScenarioIntake,
)
from .energy_scenario import round10

_NO_ACTIVITY: KcalRange = (0, 0)
_ASSUMPTIONS = (
    "activity_as_recorded",
    "no_additional_activity",
    "no_untracked_activity",
    "mixed_diet_tef_5_15_percent",
    "no_additional_food",
)


def _scenario_kcal(intake: ScenarioIntake, reasons: list[str]) -> float | None:
    preview = intake.kind == "preview"
    registered = intake.registered_kcal
    if not intake.has_entries:
        reasons.append("no_entries")
        # Una cena conocida puede ser por sí sola toda la ingesta del escenario.
        registered = 0 if preview else None
    if intake.unknown_kcal or (intake.has_entries and registered is None):
        reasons.append("intake_has_unknown_kcal")
        registered = None

    extra = intake.extra_kcal if preview else 0
    if extra is None:
        reasons.append("preview_kcal_unknown")
    if registered is None or extra is None:
        return None
    return registered + extra


def _scenario_activity(activity: NetActivity) -> KcalRange | None:
    if activity.steps is None:
        return None
    if activity.coverage == "complete" or (
        activity.coverage == "partial" and activity.gaps == ["day_not_finished"]
    ):
        return activity.net_kcal
    return None


def project_day(
    *,
    window: DayWindow,
    basal: Basal,
    activity: NetActivity,
    intake: ScenarioIntake,
    closed_expenditure_kcal: KcalRange | None,
    closure_reasons: list[str],
) -> Projection:
    closed = window.as_of.astimezone(UTC) >= window.food_end.astimezone(UTC)
    accumulated = closed_expenditure_kcal if closed else None
    accumulated_reasons: list[str] = []
    if not closed:
        accumulated_reasons = ["intraday_coverage_unknown"]
    elif accumulated is None:
        accumulated_reasons = closure_reasons

    reasons = list(basal.reasons)
    net = _scenario_activity(activity)
    if net is None:
        reasons.extend(activity.gaps)
    kcal = _scenario_kcal(intake, reasons)

    tef = expenditure = balance = None
    rest = basal.rest_full_day_kcal
    if kcal is not None:
        tef_low, tef_high = kcal * 0.05, kcal * 0.15
        tef = round10(tef_low), round10(tef_high)
        if rest is not None and net is not None:
            # En este escenario, la actividad restante y la no contabilizada valen cero.
            low, high = rest + net[0] + tef_low, rest + net[1] + tef_high
            expenditure = round10(low), round10(high)
            balance = round10(kcal - high), round10(kcal - low)

    return Projection(
        window=window,
        day_status="closed" if closed else "open",
        basal=basal,
        activity=activity,
        intake_kind=intake.kind,
        intake_kcal=round(kcal) if kcal is not None else None,
        remaining_activity_kcal=_NO_ACTIVITY,
        untracked_activity_kcal=_NO_ACTIVITY,
        tef_kcal=tef,
        accumulated_kcal=accumulated,
        accumulated_reasons=accumulated_reasons,
        projected_expenditure_kcal=expenditure,
        projected_balance_kcal=balance,
        assumptions=list(_ASSUMPTIONS),
        reasons=list(dict.fromkeys(reasons)),
    )
