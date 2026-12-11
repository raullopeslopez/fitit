"""Reposo a la fecha del día civil para projection/1."""
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .activity import ACTIVITY_TIMEZONE
from .energy_projection_contract import Basal, DayWindow
from .energy_read import DayEnergy
from .models import BodyWeight, User
from .nutrition import DAY_STARTS_AT
from .targets import mifflin

SECONDS_PER_24H = timedelta(days=1).total_seconds()


def day_window(day: date, as_of: datetime) -> DayWindow:
    civil_start = datetime.combine(day, time.min, ACTIVITY_TIMEZONE)
    civil_end = datetime.combine(day + timedelta(days=1), time.min, ACTIVITY_TIMEZONE)
    return DayWindow(
        day=day,
        as_of=as_of,
        civil_start=civil_start,
        civil_end=civil_end,
        food_start=civil_start + DAY_STARTS_AT,
        food_end=civil_end + DAY_STARTS_AT,
    )


def _estimate(
    user: User, window: DayWindow, kg: float | None, measured_on: date | None
) -> Basal:
    age = None if user.birth_year is None else window.day.year - user.birth_year
    sex = user.sex if user.sex in ("male", "female") else None
    reasons = [
        reason
        for value, reason in (
            (kg, "weight_missing" if measured_on is None else "weight_stale"),
            (user.height_cm, "height_missing"),
            (age, "age_missing"),
            (sex, "sex_missing"),
        )
        if value is None
    ]
    kcal_per_24h = rest_to_cut = rest_full_day = None
    if not reasons:
        kcal_per_24h = mifflin(sex=sex, kg=kg, cm=user.height_cm, age=age)
        # La aritmética en UTC mide el tiempo físico incluso en los cambios de hora.
        start = window.civil_start.astimezone(UTC)
        end = window.civil_end.astimezone(UTC)
        cut = min(max(window.as_of.astimezone(UTC), start), end)
        rest_to_cut = kcal_per_24h * (cut - start).total_seconds() / SECONDS_PER_24H
        rest_full_day = kcal_per_24h * (end - start).total_seconds() / SECONDS_PER_24H
    return Basal(
        kcal_per_24h=kcal_per_24h,
        rest_to_cut_kcal=rest_to_cut,
        rest_full_day_kcal=rest_full_day,
        weight_kg=kg,
        weight_date=measured_on,
        weight_age_days=None if measured_on is None else (window.day - measured_on).days,
        reasons=reasons,
    )


async def read_bmr_days(
    session: AsyncSession, user: User, days: list[DayEnergy], *, windows: dict[date, DayWindow]
) -> dict[date, Basal]:
    """Reutiliza el peso vigente de cada fila del rango y conserva la fecha al caducar."""
    ordered = sorted(days, key=lambda day: day.date)
    if not ordered:
        return {}

    last_weighing = ordered[0].weight_on
    if last_weighing is None:
        # energy/2 descarta las pesadas caducadas. Recupera solo su fecha.
        last_weighing = await session.scalar(
            select(BodyWeight.measured_on)
            .where(BodyWeight.user_id == user.id, BodyWeight.measured_on < ordered[0].date)
            .order_by(BodyWeight.measured_on.desc())
            .limit(1)
        )

    result = {}
    for day in ordered:
        if day.weight_on is not None:
            last_weighing = day.weight_on
        result[day.date] = _estimate(user, windows[day.date], day.weight_kg, last_weighing)
    return result
