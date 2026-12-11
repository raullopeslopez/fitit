"""Ventanas de projection/1 y estimación basal a la fecha del día civil."""
import asyncio
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.activity import ACTIVITY_TIMEZONE
from app.energy_basal import day_window, read_bmr_days
from app.energy_projection_contract import Basal, DayWindow
from app.energy_read import DayEnergy, read_energy
from app.models import BodyWeight, User

CASES = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "energy_projection_v1.json").read_text()
)
DAY = date(2026, 12, 10)


def _read_fixture(days, as_of, **profile):
    session = AsyncMock(spec=AsyncSession)
    user = User(**(CASES["open"]["profile"] | profile))
    rows = [
        DayEnergy(
            date=day, weight_kg=95, weight_on=day, active_kcal=None, steps=None,
            steps_kcal=None, sessions=[], coverage="none", gaps=[], assumptions=[],
        )
        for day in days
    ]
    windows = {day: day_window(day, as_of) for day in days}
    result = asyncio.run(read_bmr_days(session, user, rows, windows=windows))
    session.scalar.assert_not_awaited()
    return result


def test_window_matches_shared_example_and_preserves_the_clock():
    expected = DayWindow.model_validate(CASES["open"]["projection"]["window"])
    assert day_window(DAY, expected.as_of) == expected

    next_day = DAY + timedelta(days=1)
    moment = datetime(2026, 12, 11, 0, 30, tzinfo=UTC)
    window = day_window(DAY, moment)
    assert window.as_of == moment
    assert window.civil_end < moment < window.food_end
    assert window.civil_end == day_window(next_day, moment).civil_start
    assert window.food_end == day_window(next_day, moment).food_start


@pytest.mark.parametrize("case", CASES["dst"], ids=["spring", "autumn"])
def test_dst_uses_physical_seconds_and_clamps_the_cut(case):
    day = date.fromisoformat(case["day"])
    hours = case["civil_hours"]
    before = datetime(day.year, day.month, day.day, tzinfo=UTC) - timedelta(days=1)
    for moment, elapsed in [
        (before, 0),
        (datetime(day.year, day.month, day.day, 12, tzinfo=ACTIVITY_TIMEZONE), hours - 12),
        (before + timedelta(days=3), hours),
    ]:
        basal = _read_fixture([day], moment)[day]
        assert basal.kcal_per_24h == 1880
        assert basal.rest_to_cut_kcal == pytest.approx(1880 * elapsed / 24)
        assert basal.rest_full_day_kcal == pytest.approx(1880 * hours / 24)


def test_uses_the_year_of_the_requested_day():
    next_year = date(2027, 1, 1)
    basal = _read_fixture([DAY, next_year], datetime(2027, 1, 2, tzinfo=UTC))
    assert basal[DAY].kcal_per_24h - basal[next_year].kcal_per_24h == 5


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("birth_year", None, "age_missing"),
        ("height_cm", None, "height_missing"),
        ("sex", None, "sex_missing"),
        ("sex", "other", "sex_missing"),
    ],
)
def test_identifies_missing_profile_values(field, value, reason):
    basal = _read_fixture([DAY], datetime(2026, 12, 11, tzinfo=UTC), **{field: value})[DAY]
    assert basal.reasons == [reason]
    assert basal.kcal_per_24h is basal.rest_to_cut_kcal is basal.rest_full_day_kcal is None
    assert (basal.weight_kg, basal.weight_date, basal.weight_age_days) == (95, DAY, 0)


def test_reads_historical_measured_weight_from_energy_days(db_sessionmaker):
    case = CASES["weight_history"]

    async def run():
        async with db_sessionmaker() as session:
            user = User(username="basal", **CASES["open"]["profile"])
            session.add(user)
            await session.flush()
            session.add_all(
                BodyWeight(user_id=user.id, measured_on=date.fromisoformat(day), kg=kg)
                for day, kg in case["weighings"]
            )
            await session.flush()
            first = date.fromisoformat(case["weighings"][0][0]) - timedelta(days=1)
            energy = await read_energy(session, user.id, first, DAY, today=DAY)
            expected = CASES["open"]["projection"]
            moment = datetime.fromisoformat(expected["window"]["as_of"])
            windows = {day.date: day_window(day.date, moment) for day in energy.days}
            result = await read_bmr_days(session, user, energy.days, windows=windows)
            assert result[DAY] == Basal.model_validate(expected["basal"])
            assert result[DAY].kcal_per_24h - result[first + timedelta(days=1)].kcal_per_24h == (
                case["bmr_delta_from_95"]
            )
            assert result[first].reasons == ["weight_missing"]
            assert result[first].weight_date is None

    asyncio.run(run())


def test_keeps_stale_weight_date_and_age_from_before_or_within_the_range(db_sessionmaker):
    raw_day, kg = CASES["weight_history"]["stale_weighing"]
    measured = date.fromisoformat(raw_day)

    async def run():
        async with db_sessionmaker() as session:
            user = User(username="basal", **CASES["open"]["profile"])
            other = User(username="other")
            session.add_all([user, other])
            await session.flush()
            session.add_all([
                BodyWeight(user_id=user.id, measured_on=measured, kg=kg),
                BodyWeight(user_id=other.id, measured_on=DAY - timedelta(days=1), kg=90),
                BodyWeight(user_id=user.id, measured_on=DAY + timedelta(days=1), kg=104),
            ])
            await session.flush()
            first = DAY - timedelta(days=1)
            energy = await read_energy(session, user.id, first, DAY, today=DAY)
            moment = datetime(2026, 12, 11, tzinfo=UTC)
            windows = {day.date: day_window(day.date, moment) for day in energy.days}
            full = await read_bmr_days(session, user, energy.days, windows=windows)
            tail = await read_bmr_days(session, user, energy.days[1:], windows=windows)
            assert full[first].weight_age_days == 30
            assert full[first].weight_kg == kg
            stale = full[DAY]
            assert stale == tail[DAY]
            assert stale.weight_kg is stale.kcal_per_24h is None
            assert (stale.weight_date, stale.weight_age_days) == (measured, 31)
            assert stale.reasons == [CASES["weight_history"]["stale_reason"]]

    asyncio.run(run())
