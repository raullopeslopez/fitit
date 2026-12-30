"""Leer actividad: la ruta REST, el número de consultas y la medianoche (#430).

Lo que ve el chat lo fija `features/mcp_activity.feature`; aquí, lo que el
escenario no alcanza: que la app lee lo mismo por `GET /activity`, que leer un
mes no cuesta una consulta por sesión, y que el día civil manda en el borde.
"""

import asyncio
from datetime import date, datetime, timedelta

from sqlalchemy import event

from app.activity import ActivitySessionIn, activity_date
from app.activity_log import log_session
from app.activity_read import read_activity
from app.auth import hash_password
from app.models import DailySteps, User

# El calendario, como `_mediodia` en `conftest.py`, y no el día de Madrid de ahora:
# esto se calcula al cargar el archivo, con el reloj de verdad, y entre las 23:00 y
# las 00:00 UTC en Madrid ya era mañana.
TODAY = date.today()


def test_the_app_reads_the_same_activity(client):
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    w = client.post("/workouts", json={"date": yesterday, "name": "Pierna"}).json()
    client.post(f"/workouts/{w['id']}/sets", json={"exercise_name": "Sentadilla", "reps": 5})
    client.put("/steps", json={"days": [{"date": yesterday, "steps": 9000}]})

    body = client.get("/activity", params={"from": yesterday}).json()

    assert body["contract"] == "activity/1"
    assert [d["date"] for d in body["days"]] == [yesterday, TODAY.isoformat()]
    day = body["days"][0]
    assert day["steps"] == 9000 and day["steps_status"] == "synced"
    (session,) = day["sessions"]
    assert session["name"] == "Pierna"
    assert session["exercises"] == ["Sentadilla"]
    # Una sola serie no tiene duración: desconocida, no cero.
    assert session["minutes"] is None
    assert day["sessions_without_duration"] == 1
    assert body["days"][1]["activity_status"] == "none_recorded"


def test_the_app_cannot_read_more_than_31_days_or_the_future(client):
    too_far = (TODAY - timedelta(days=31)).isoformat()
    assert client.get("/activity", params={"from": too_far}).status_code == 422
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    resp = client.get("/activity", params={"from": TODAY.isoformat(), "to": tomorrow})
    assert resp.status_code == 422


def test_activity_needs_a_login(unauthed_client):
    assert unauthed_client.get("/activity", params={"from": TODAY.isoformat()}).status_code == 401


def _user(sessionmaker, name):
    async def add():
        async with sessionmaker() as session:
            user = User(username=name, password_hash=hash_password("x"))
            session.add(user)
            await session.commit()
            return user.id

    return asyncio.run(add())


def _log(sessionmaker, user_id, day, today=TODAY, **extra):
    async def add():
        async with sessionmaker() as session:
            await log_session(
                session,
                user_id,
                ActivitySessionIn(day=day, blocks=[{"kind": "walk", "minutes": 30}]),
                today=today,
                channel="chat",
                source="chat",
                confirm_new_session=True,
                **extra,
            )
            await session.commit()

    asyncio.run(add())


def _read(sessionmaker, user_id, start, end, today=TODAY, statements=None):
    async def run():
        async with sessionmaker() as session:
            engine = None
            if statements is not None:
                engine = (await session.connection()).sync_engine

                @event.listens_for(engine, "before_cursor_execute")
                def count(*_args):
                    statements.append(1)

            try:
                return await read_activity(session, user_id, start, end, today=today)
            finally:
                if statements is not None:
                    event.remove(engine, "before_cursor_execute", count)

    return asyncio.run(run())


def test_reading_a_month_costs_the_same_queries_as_a_day(db_sessionmaker):
    """Sin N+1: el número de consultas no crece con días ni sesiones."""
    user = _user(db_sessionmaker, "me")
    start = TODAY - timedelta(days=29)

    _log(db_sessionmaker, user, start)
    one = []
    _read(db_sessionmaker, user, start, TODAY, statements=one)
    for n in range(1, 10):
        _log(db_sessionmaker, user, start + timedelta(days=n * 3))
        _log(db_sessionmaker, user, start + timedelta(days=n * 3))
    _log(db_sessionmaker, user, start)
    many = []
    result = _read(db_sessionmaker, user, start, TODAY, statements=many)

    assert sum(len(d.sessions) for d in result.days) == 20
    assert len(many) == len(one)


def test_each_user_reads_only_their_own(db_sessionmaker):
    me, other = _user(db_sessionmaker, "me"), _user(db_sessionmaker, "other")
    _log(db_sessionmaker, other, TODAY)

    async def steps():
        async with db_sessionmaker() as session:
            session.add(DailySteps(user_id=other, date=TODAY, steps=5000))
            await session.commit()

    asyncio.run(steps())
    (day,) = _read(db_sessionmaker, me, TODAY, TODAY).days
    assert day.sessions == [] and day.steps is None


def test_just_after_midnight_the_new_civil_day_is_today():
    """00:30 en Madrid: la actividad ya es del día nuevo (la comida, aún del anterior)."""
    from zoneinfo import ZoneInfo

    madrid = ZoneInfo("Europe/Madrid")
    assert activity_date(datetime(2026, 12, 10, 0, 30, tzinfo=madrid)) == date(2026, 12, 10)


def test_a_session_belongs_to_its_civil_day_and_today_is_unfinished(db_sessionmaker):
    user = _user(db_sessionmaker, "me")
    day = date(2026, 12, 10)
    _log(db_sessionmaker, user, day, today=day)

    before, current = _read(db_sessionmaker, user, day - timedelta(days=1), day, today=day).days

    assert before.sessions == [] and before.finished is True
    assert len(current.sessions) == 1 and current.finished is False
