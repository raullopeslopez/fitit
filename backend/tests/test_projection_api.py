"""Conexión de projection/1 a REST y MCP, sobre el diario real de SQLite."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
import time_machine
from sqlalchemy import event, select

from app import energy_basal, energy_net_activity, energy_projection
from app.energy_projection_contract import Projection
from app.models import BodyWeight, DailySteps, DailyTarget, LogEntry, User
from tests.step_defs import test_mcp_food as mcp
from tests.step_defs.test_mcp_food import chat, signing_key  # noqa: F401


@pytest.fixture()
def linked(chat):  # noqa: F811
    mcp.given_linked(chat)
    chat.grant("claude", access="read")
    return chat


@pytest.fixture()
def projection_fixtures():
    fixture_path = Path(__file__).parent / "fixtures" / "energy_projection_v1.json"
    return json.loads(fixture_path.read_text())


@pytest.fixture()
def projection_stub(monkeypatch, projection_fixtures):
    registered = Projection.model_validate(projection_fixtures["open"]["projection"])
    preview = Projection.model_validate(projection_fixtures["preview"]["projection"])
    calls = []

    def day_window(day, as_of):
        sample = registered.window
        delta = day - sample.day
        return sample.model_copy(
            update={
                "day": day,
                "as_of": as_of,
                "civil_start": sample.civil_start + delta,
                "civil_end": sample.civil_end + delta,
                "food_start": sample.food_start + delta,
                "food_end": sample.food_end + delta,
            }
        )

    async def read_bmr_days(session, user, days, *, windows):
        assert list(windows) == [day.date for day in days]
        return {day.date: registered.basal for day in days}

    def net_activity(day):
        return registered.activity.model_copy(
            update={
                "steps": day.steps,
                "steps_kcal": day.steps_kcal,
                "net_kcal": day.active_kcal,
                "gaps": day.gaps,
                "coverage": day.coverage,
            }
        )

    def project_day(**kwargs):
        calls.append(kwargs)
        intake = kwargs["intake"]
        fixture = preview if intake.kind == "preview" else registered
        changes = {key: kwargs[key] for key in ("window", "basal", "activity")}
        if intake.kind == "preview" and intake.extra_kcal is None:
            changes.update(
                intake_kcal=None,
                projected_balance_kcal=None,
                projected_expenditure_kcal=None,
                reasons=["preview_kcal_unknown"],
            )
        return fixture.model_copy(update=changes)

    monkeypatch.setattr(energy_basal, "day_window", day_window)
    monkeypatch.setattr(energy_basal, "read_bmr_days", read_bmr_days)
    monkeypatch.setattr(energy_net_activity, "net_activity", net_activity)
    monkeypatch.setattr(energy_projection, "project_day", project_day)
    return calls


def _get(linked, day, **params):  # noqa: F811
    return linked.web.get("/api/energy", params={"from": day, "to": day, **params})


@pytest.mark.parametrize("use_stubs", [True, False], ids=["adaptadores", "dominio"])
def test_api_uses_projection_fixture_without_changing_energy_v2(
    linked, projection_fixtures, request, use_stubs
):
    calls = request.getfixturevalue("projection_stub") if use_stubs else None
    opened = projection_fixtures["open"]
    day = opened["projection"]["window"]["day"]
    today = date.fromisoformat(day)
    as_of = datetime.fromisoformat(opened["projection"]["window"]["as_of"])

    async def seed(session):
        user = await session.get(User, linked.user_id)
        user.objetivo_kcal = opened["target_kcal"]
        for name, value in opened["profile"].items():
            setattr(user, name, value)
        session.add_all(
            [
                BodyWeight(user_id=user.id, measured_on=today - timedelta(days=1), kg=99.9),
                DailySteps(user_id=user.id, date=today, steps=4844),
            ]
        )

    linked.db(seed)
    with time_machine.travel(as_of, tick=False):
        food = linked.create_food("Pan", 100)
        linked.log_in_app("Pan", 1183, slot="comida")
        response = _get(linked, day)
        assert response.status_code == 200, response.text
        (row,) = response.json()
        energy = row["energy"]
        assert energy["method"] == "energy/2"
        assert energy["projection"] == opened["projection"]
        assert energy["active_kcal"] == opened["energy_v2"]["active_kcal"]
        assert energy["scenario"]["target_remaining_kcal"] == 1386
        assert energy["balance_kcal"] is energy["expenditure_kcal"] is None

        linked.call("get_day", day=day)
        assert linked.content()["energy"] == energy
        linked.call("get_days", from_day=day)
        assert linked.content()["days"][0]["energy"] == energy

        linked.call("preview_food", items=[{"food_id": food["id"], "grams": 973}], day=day)
        mcp_preview = linked.content()["day"]
        assert mcp_preview["projection"] == projection_fixtures["preview"]["projection"]
        response = _get(linked, day, preview_kcal=973)
        assert response.status_code == 200, response.text
        (row,) = response.json()
        rest_preview = row["energy"]
        assert rest_preview["projection"] == mcp_preview["projection"]
        assert {k: v for k, v in rest_preview.items() if k != "projection"} == {
            k: v for k, v in energy.items() if k != "projection"
        }
        assert mcp_preview["target_kcal"] == opened["target_kcal"]
        assert len(linked.entries()) == 1

    async def target(session):
        user = await session.get(User, linked.user_id)
        return user.objetivo_kcal, list(await session.scalars(select(DailyTarget)))

    assert linked.db(target) == (opened["target_kcal"], [])
    if calls is not None:
        assert [call["intake"].extra_kcal for call in calls] == [0, 0, 0, 973, 973]
        assert all(call["intake"].registered_kcal == 1183 for call in calls)


def test_historical_preview_uses_real_clock_and_preserves_unknown(linked):
    now = datetime(2026, 12, 11, 2, tzinfo=mcp.DIARY_TIMEZONE)
    day = "2026-12-09"
    with time_machine.travel(now, tick=False):
        linked.call("preview_food", day=day, items=[{"name": "Sin registrar", "grams": 100}])
        projection = linked.content()["day"]["projection"]
        assert projection["window"]["as_of"] == now.isoformat()
        assert projection["window"]["day"] == day
        assert projection["intake_kcal"] is None
        assert "preview_kcal_unknown" in projection["reasons"]
        assert "no_entries" in projection["reasons"]
        assert _get(linked, "2026-12-11").status_code == 422

        response = _get(linked, day, preview_kcal=0)
        assert response.status_code == 200, response.text
        projection = response.json()[0]["energy"]["projection"]
        assert projection["intake_kind"] == "preview"
        assert projection["intake_kcal"] == 0


def test_closed_expenditure_does_not_depend_on_food_or_preview(linked):
    now = datetime(2026, 12, 11, 12, tzinfo=mcp.DIARY_TIMEZONE)
    day = date(2026, 12, 10)

    async def seed(session):
        user = await session.get(User, linked.user_id)
        user.sex, user.height_cm, user.birth_year = "male", 180, 1986
        session.add_all(
            [
                BodyWeight(user_id=user.id, measured_on=day, kg=99.9),
                DailySteps(user_id=user.id, date=day, steps=0),
            ]
        )

    linked.db(seed)
    with time_machine.travel(now, tick=False):
        response = _get(linked, day.isoformat())
        assert response.status_code == 200, response.text
        energy = response.json()[0]["energy"]
        assert energy["balance_kcal"] is None
        projection = energy["projection"]
        assert projection["day_status"] == "closed"
        assert projection["intake_kcal"] is None
        assert projection["accumulated_kcal"] == energy["expenditure_kcal"]
        assert projection["accumulated_kcal"] is not None
        assert projection["activity"]["net_kcal"] == [0, 0]

        response = _get(linked, day.isoformat(), preview_kcal=500)
        assert response.status_code == 200, response.text
        preview = response.json()[0]["energy"]["projection"]
        assert preview["intake_kcal"] == 500
        assert preview["accumulated_kcal"] == projection["accumulated_kcal"]
        assert linked.entries() == []


@pytest.mark.parametrize("extra", ["nan", "inf", "-inf", "-1"])
def test_rest_rejects_invalid_preview_kcal(linked, extra):
    today = mcp.now_iso()[:10]
    assert _get(linked, today, preview_kcal=extra).status_code == 422


def test_rest_preview_requires_one_explicit_date(linked):
    today = mcp.now_iso()[:10]
    earlier = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    r = linked.web.get("/api/energy", params={"from": earlier, "to": today, "preview_kcal": 1})
    assert r.status_code == 422
    r = linked.web.get("/api/energy", params={"from": today, "preview_kcal": 1})
    assert r.status_code == 422


def test_get_days_queries_do_not_grow_and_rows_are_scoped(linked):
    now = datetime(2026, 12, 11, 2, tzinfo=mcp.DIARY_TIMEZONE)
    first, last = date(2026, 12, 4), date(2026, 12, 10)

    async def seed(session):
        me = await session.get(User, linked.user_id)
        me.objetivo_kcal = 2000
        other = User(username="other", objetivo_kcal=1000)
        session.add(other)
        await session.flush()
        session.add_all(
            [
                DailyTarget(user_id=me.id, log_date=first, kcal=2100),
                DailyTarget(user_id=other.id, log_date=last, kcal=1000),
                DailySteps(user_id=me.id, date=first, steps=0),
                DailySteps(user_id=other.id, date=last, steps=999),
            ]
        )
        return other.id

    other_id = linked.db(seed)
    with time_machine.travel(now, tick=False):
        linked.create_food("Agua", 0)
        linked.log_in_app("Agua", 100, logged_at="2026-12-04T12:00:00+01:00")
        engine = linked.sessionmaker.kw["bind"].sync_engine

        async def seed_other_log(session):
            row = (await session.scalars(select(LogEntry))).one()
            session.add(
                LogEntry(
                    user_id=other_id,
                    log_date=last,
                    logged_at=row.logged_at,
                    grams=100,
                    food_name_snapshot="Other",
                    kcal=1000,
                )
            )

        linked.db(seed_other_log)
        queries = []

        def count_query(conn, cursor, statement, params, context, executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                queries.append(statement)

        event.listen(engine, "before_cursor_execute", count_query)
        try:
            linked.call("get_days", from_day=last.isoformat())
            linked.content()
            single = len(queries)
            queries.clear()
            linked.call("get_days", from_day=first.isoformat(), to_day=last.isoformat())
            days = linked.content()["days"]
        finally:
            event.remove(engine, "before_cursor_execute", count_query)

        assert len(queries) == single, queries
        assert len(days) == 7
        assert days[0]["totals"]["kcal"] == days[0]["energy"]["steps"] == 0
        assert days[0]["target_kcal"] == 2100
        assert days[-1]["totals"]["kcal"] is days[-1]["energy"]["steps"] is None
        assert days[-1]["entries"] == []
        assert days[-1]["target_kcal"] == 2000
        assert days[0]["energy"]["projection"]["intake_kcal"] == 0
        assert days[-1]["energy"]["projection"]["intake_kcal"] is None
        assert all(d["energy"]["projection"]["window"]["as_of"] == now.isoformat() for d in days)
