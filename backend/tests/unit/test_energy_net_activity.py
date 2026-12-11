import json
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest

from app.activity import ACTIVITY_TIMEZONE, ActivitySessionIn, activity_date
from app.activity_log import log_session
from app.energy_net_activity import net_activity
from app.energy_read import read_energy
from app.models import BodyWeight, DailySteps, Day, Exercise, SetEntry, User, Workout
from app.nutrition import food_log_date

DAY = date(2026, 12, 10)
CASES = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "energy_projection_v1.json").read_text()
)


@pytest.fixture
async def activity_reader(db_sessionmaker):
    async with db_sessionmaker() as session:
        user = User(username="activity", password_hash="unused")
        session.add(user)
        await session.flush()

        async def read_day(*, steps, kg=80.0, day=DAY, today=DAY, workouts=(), untimed=False):
            if kg is not None:
                session.add(BodyWeight(user_id=user.id, measured_on=day, kg=kg))
            if steps is not None:
                session.add(DailySteps(user_id=user.id, date=day, steps=steps))
            for blocks in workouts:
                await log_session(
                    session, user.id, ActivitySessionIn(day=day, blocks=blocks),
                    today=today, channel="chat", source="chat", confirm_new_session=True,
                )
            if untimed:
                training = Day(user_id=user.id, date=day)
                exercise = Exercise(user_id=user.id, name="Sentadilla")
                session.add_all([training, exercise])
                await session.flush()
                workout = Workout(day_id=training.id, name="Fuerza")
                session.add(workout)
                await session.flush()
                session.add(SetEntry(workout_id=workout.id, exercise_id=exercise.id, set_index=0, reps=5))
            (energy,) = (await read_energy(session, user.id, day, day, today=today)).days
            return energy

        yield read_day


async def test_open_day_keeps_the_legacy_estimate_at_whole_kcal(activity_reader):
    expected = CASES["open"]["projection"]["activity"]
    day = await activity_reader(steps=4844, kg=99.9)

    assert net_activity(day).model_dump(mode="json") == expected


@pytest.mark.parametrize("case", ["zero_steps", "missing_steps"])
async def test_measured_zero_differs_from_missing_steps(activity_reader, case):
    expected = CASES[case]
    day = await activity_reader(steps=expected["steps"])
    assert day.active_kcal == (0, 0)  # energy/2 también da cero cuando falta la fila

    activity = net_activity(day).model_dump(mode="json")
    for field in ("steps", "sessions", "net_kcal", "gaps"):
        assert activity[field] == expected[field]
    assert activity["steps_kcal"] == expected["steps"]
    assert activity["coverage"] == "partial"


@pytest.mark.parametrize(("steps", "net_kcal"), [(None, None), (1000, (40, 40))])
async def test_strength_without_duration_keeps_the_session_and_gap(activity_reader, steps, net_kcal):
    day = await activity_reader(steps=steps, untimed=True)
    activity = net_activity(day)

    assert activity.sessions == 1
    assert activity.net_kcal == net_kcal
    assert activity.coverage == "partial"
    assert activity.gaps == day.gaps
    assert "session_without_duration" in activity.gaps


@pytest.mark.parametrize("fixture", CASES["treadmill"], ids=["counted", "outside", "unknown"])
async def test_treadmill_overlap_preserves_the_reconciled_range(activity_reader, fixture):
    block = {
        key: fixture[key] for key in ("kind", "minutes", "speed_kmh", "incline_pct", "in_step_count")
    }
    day = await activity_reader(
        steps=fixture["steps"], kg=fixture["kg"], workouts=[[block]], today=DAY + timedelta(days=1),
    )
    activity = net_activity(day)

    assert activity.net_kcal == tuple(fixture["net_kcal"])
    assert activity.sessions == 1
    assert activity.coverage == "complete"
    assert activity.assumptions == {
        True: ["already_in_steps"], False: [], None: ["step_overlap_unknown"],
    }[fixture["in_step_count"]]


async def test_blocks_across_sessions_share_one_daily_step_budget(activity_reader):
    walk = {"kind": "walk", "minutes": 30, "speed_kmh": [5, 5], "in_step_count": True}
    strength = {"kind": "strength", "minutes": 15}
    day = await activity_reader(steps=4000, workouts=[[walk, strength], [walk]])
    activity = net_activity(day)

    assert activity.steps_kcal == 160
    assert activity.sessions == 2
    assert activity.net_kcal == (240, 300)
    assert "steps_budget_capped" in activity.assumptions


async def test_timed_session_remains_a_partial_estimate_without_steps(activity_reader):
    walk = {"kind": "walk", "minutes": 10, "speed_kmh": [6, 6], "in_step_count": True}
    day = await activity_reader(steps=None, workouts=[[walk]], today=DAY + timedelta(days=1))
    activity = net_activity(day)

    assert activity.net_kcal == (40, 40)
    assert activity.coverage == "partial"
    assert activity.gaps == ["steps_missing"]
    assert "steps_unknown_not_deducted" in activity.assumptions


async def test_steps_without_weight_remain_visible_without_an_estimate(activity_reader):
    activity = net_activity(await activity_reader(steps=4844, kg=None))

    assert activity.steps == 4844
    assert activity.steps_kcal is None
    assert activity.net_kcal is None
    assert activity.coverage == "none"
    assert activity.gaps == ["weight_missing"]


@pytest.mark.parametrize("fixture", CASES["dst"], ids=["spring", "autumn"])
@pytest.mark.parametrize("finished", [False, True], ids=["before-midnight", "at-midnight"])
async def test_civil_steps_close_at_madrid_midnight_on_dst_days(activity_reader, fixture, finished):
    day = date.fromisoformat(fixture["day"])
    tomorrow = day + timedelta(days=1)
    midnight = datetime.combine(tomorrow, time.min, tzinfo=ACTIVITY_TIMEZONE)
    as_of = midnight if finished else midnight.astimezone(UTC) - timedelta(seconds=1)
    assert food_log_date(as_of.astimezone(ACTIVITY_TIMEZONE)) == day

    activity = net_activity(await activity_reader(steps=1000, day=day, today=activity_date(as_of)))

    assert activity.steps == 1000
    assert activity.net_kcal == (40, 40)
    assert activity.coverage == ("complete" if finished else "partial")
    assert activity.gaps == ([] if finished else ["day_not_finished"])
