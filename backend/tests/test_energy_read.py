"""Gasto activo leído de la base (#431): sesiones, pasos y peso a fecha."""

import asyncio
from datetime import date, timedelta

import pytest

from app.activity import ActivitySessionIn
from app.activity_log import log_session
from app.auth import hash_password
from app.energy_read import active_baseline, read_energy
from app.models import BodyWeight, DailySteps, Day, SetEntry, User, Workout, Exercise

TODAY = date(2026, 12, 10)
YESTERDAY = TODAY - timedelta(days=1)


def run(sessionmaker, fn):
    async def go():
        async with sessionmaker() as session:
            out = await fn(session)
            await session.commit()
            return out

    return asyncio.run(go())


@pytest.fixture()
def me(db_sessionmaker):
    async def add(session):
        user = User(username="me", password_hash=hash_password("x"))
        session.add(user)
        await session.flush()
        return user.id

    return run(db_sessionmaker, add)


def weigh(sm, user, day, kg):
    async def add(session):
        session.add(BodyWeight(user_id=user, measured_on=day, kg=kg))

    run(sm, add)


def steps(sm, user, day, n):
    async def add(session):
        session.add(DailySteps(user_id=user, date=day, steps=n))

    run(sm, add)


def session_on(sm, user, day, blocks, **extra):
    async def add(session):
        return await log_session(
            session, user, ActivitySessionIn(day=day, blocks=blocks), today=TODAY,
            channel="chat", source="chat", confirm_new_session=True, **extra,
        )

    return run(sm, add)


def energy(sm, user, start, end=None):
    return run(sm, lambda s: read_energy(s, user, start, end or start, today=TODAY))


def test_the_mixed_session_of_the_epic(db_sessionmaker, me):
    weigh(db_sessionmaker, me, YESTERDAY - timedelta(days=3), 80.0)
    steps(db_sessionmaker, me, YESTERDAY, 8000)
    session_on(db_sessionmaker, me, YESTERDAY, [
        {"kind": "strength", "minutes": 15},
        {"kind": "walk", "minutes": 15, "speed_kmh": [5, 5.5], "in_step_count": False},
        {"kind": "run", "minutes": 15, "speed_kmh": [6.5, 8.5], "in_step_count": False},
    ])

    (day,) = energy(db_sessionmaker, me, YESTERDAY).days

    assert day.weight_kg == 80.0 and day.weight_on == YESTERDAY - timedelta(days=3)
    # pasos 320 + fuerza 40–100 + andar 50–55 + correr 130–170
    assert day.active_kcal == (540, 645)
    assert day.coverage == "complete"
    assert day.method == "energy/1"
    (s,) = day.sessions
    assert s.kcal == (220, 325)


def test_the_same_query_again_gives_the_same_numbers(db_sessionmaker, me):
    weigh(db_sessionmaker, me, YESTERDAY, 80.0)
    session_on(db_sessionmaker, me, YESTERDAY, [{"kind": "cardio", "minutes": [20, 30]}])
    assert energy(db_sessionmaker, me, YESTERDAY) == energy(db_sessionmaker, me, YESTERDAY)


def test_blocks_joined_to_sets_count_once(db_sessionmaker, me):
    weigh(db_sessionmaker, me, YESTERDAY, 80.0)
    steps(db_sessionmaker, me, YESTERDAY, 0)

    async def workout(session):
        day = Day(user_id=me, date=YESTERDAY)
        session.add(day)
        await session.flush()
        w = Workout(day_id=day.id, name="Pierna")
        ex = Exercise(user_id=me, name="Sentadilla")
        session.add_all([w, ex])
        await session.flush()
        from datetime import UTC, datetime, time

        for n in range(3):
            moment = datetime.combine(YESTERDAY, time(10, 20 * n), tzinfo=UTC)
            session.add(SetEntry(workout_id=w.id, exercise_id=ex.id, set_index=n, reps=5, created_at=moment))
        return w.id

    wid = run(db_sessionmaker, workout)
    session_on(db_sessionmaker, me, YESTERDAY, [{"kind": "strength", "minutes": 15}], workout_id=wid)

    (day,) = energy(db_sessionmaker, me, YESTERDAY).days
    # 15 min de bloques (40–100), no los 40 que infieren las series.
    assert day.active_kcal == (40, 100)


def test_without_a_weight_up_to_that_day_there_is_no_estimate(db_sessionmaker, me):
    weigh(db_sessionmaker, me, TODAY, 80.0)  # posterior: no vale para ayer
    steps(db_sessionmaker, me, YESTERDAY, 8000)
    (day,) = energy(db_sessionmaker, me, YESTERDAY).days
    assert day.active_kcal is None and day.coverage == "none"
    assert "weight_missing" in day.gaps


def test_missing_steps_leave_a_partial_day(db_sessionmaker, me):
    weigh(db_sessionmaker, me, YESTERDAY, 80.0)
    session_on(db_sessionmaker, me, YESTERDAY, [{"kind": "strength", "minutes": 15}])
    (day,) = energy(db_sessionmaker, me, YESTERDAY).days
    assert day.coverage == "partial" and "steps_missing" in day.gaps
    assert day.active_kcal == (40, 100)


def test_the_baseline_only_counts_complete_days(db_sessionmaker, me):
    weigh(db_sessionmaker, me, TODAY - timedelta(days=28), 80.0)
    weigh(db_sessionmaker, me, TODAY - timedelta(days=14), 80.0)
    for n in range(1, 21):
        steps(db_sessionmaker, me, TODAY - timedelta(days=n), 10000)  # 400 kcal
    # Un día sin pasos: parcial, fuera de la media.
    session_on(db_sessionmaker, me, TODAY - timedelta(days=25), [{"kind": "strength", "minutes": 60}])

    base = run(db_sessionmaker, lambda s: active_baseline(s, me, today=TODAY))

    assert base.days == 20
    assert (round(base.estimate.low), round(base.estimate.high)) == (400, 400)


# --- Pasos del día frente a bloques (#446, docs/energia-v2.md §6) ---------------

CINTA = {"kind": "run", "minutes": 27, "speed_kmh": [8, 8], "incline_pct": 1, "in_step_count": True}


def cinta(sm, user, n_steps):
    weigh(sm, user, YESTERDAY, 80.0)
    if n_steps is not None:
        steps(sm, user, YESTERDAY, n_steps)
    session_on(sm, user, YESTERDAY, [CINTA])
    (day,) = energy(sm, user, YESTERDAY).days
    return day


def test_cinta_2127_deducts_only_the_steps_recorded(db_sessionmaker, me):
    day = cinta(db_sessionmaker, me, 2127)
    assert day.active_kcal == (301, 301)  # antes 192–224
    assert day.steps_kcal == 85
    assert day.sessions[0].kcal == (216, 216)
    assert "steps_budget_capped" in day.assumptions
    assert day.coverage == "complete"


def test_cinta_with_zero_steps_counts_the_run_whole(db_sessionmaker, me):
    day = cinta(db_sessionmaker, me, 0)
    assert day.active_kcal == (301, 301)  # antes 107–139
    assert day.coverage == "complete"


def test_cinta_without_steps_is_a_partial_floor_with_the_run_whole(db_sessionmaker, me):
    day = cinta(db_sessionmaker, me, None)
    assert day.active_kcal == (301, 301)
    assert day.coverage == "partial" and "steps_missing" in day.gaps
    assert "steps_unknown_not_deducted" in day.assumptions


def test_two_sessions_share_the_steps_of_the_day(db_sessionmaker, me):
    weigh(db_sessionmaker, me, YESTERDAY, 80.0)
    steps(db_sessionmaker, me, YESTERDAY, 4000)
    paseo = {"kind": "walk", "minutes": 30, "speed_kmh": [5, 5], "in_step_count": True}
    session_on(db_sessionmaker, me, YESTERDAY, [paseo])
    session_on(db_sessionmaker, me, YESTERDAY, [paseo])
    (day,) = energy(db_sessionmaker, me, YESTERDAY).days
    assert len(day.sessions) == 2
    assert [s.kcal for s in day.sessions] == [(20, 20), (20, 20)]
    # 160 de pasos + 20 + 20: lo descontado son los 4.000 pasos, no 6.000–7.800.
    assert day.active_kcal == (200, 200)
