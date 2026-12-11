"""Interfaz de #463 publicada por E3.0."""
from .energy_projection_contract import Basal, DayWindow, KcalRange, NetActivity, Projection, ScenarioIntake


def project_day(
    *,
    window: DayWindow,
    basal: Basal,
    activity: NetActivity,
    intake: ScenarioIntake,
    closed_expenditure_kcal: KcalRange | None,
    closure_reasons: list[str],
) -> Projection:
    raise NotImplementedError("#463")
