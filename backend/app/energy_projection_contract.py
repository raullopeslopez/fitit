"""Interfaz compartida de projection/1 (#460). No lee ni calcula energía."""
from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel

KcalRange = tuple[int, int]


class DayWindow(BaseModel):
    day: date
    as_of: AwareDatetime
    civil_start: AwareDatetime
    civil_end: AwareDatetime
    food_start: AwareDatetime
    food_end: AwareDatetime


class Basal(BaseModel):
    method: Literal["mifflin_st_jeor_1990"] = "mifflin_st_jeor_1990"
    kcal_per_24h: float | None
    rest_to_cut_kcal: float | None
    rest_full_day_kcal: float | None
    weight_kg: float | None
    weight_date: date | None
    weight_age_days: int | None
    reasons: list[str]


class NetActivity(BaseModel):
    method: Literal["energy/2"] = "energy/2"
    steps: int | None
    steps_kcal: int | None
    sessions: int
    # Intervalo entero de DayEnergy, antes del redondeo de presentación a decenas.
    net_kcal: KcalRange | None
    coverage: Literal["complete", "partial", "none"]
    gaps: list[str]
    assumptions: list[str]


class ScenarioIntake(BaseModel):
    registered_kcal: float | None
    has_entries: bool
    unknown_kcal: int
    # "preview" puede llevar None si alguna línea no se resolvió o le faltan kcal.
    kind: Literal["registered", "preview"]
    extra_kcal: float | None


class Projection(BaseModel):
    method: Literal["projection/1"] = "projection/1"
    window: DayWindow
    day_status: Literal["open", "closed"]
    basal: Basal
    activity: NetActivity
    intake_kind: Literal["registered", "preview"]
    intake_kcal: int | None
    remaining_activity_kcal: KcalRange
    untracked_activity_kcal: KcalRange
    tef_kcal: KcalRange | None
    accumulated_kcal: KcalRange | None
    accumulated_reasons: list[str]
    projected_expenditure_kcal: KcalRange | None
    projected_balance_kcal: KcalRange | None
    assumptions: list[str]
    reasons: list[str]
