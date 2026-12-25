from datetime import UTC, date, datetime, timedelta

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from app.db import get_session
from app.main import app
from app.models import ActivityBlock

scenarios("../features/log_afterwards.feature")


@pytest.fixture()
def ctx():
    return {}


def _new(client, **body):
    resp = client.post("/workouts", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _set(client, workout_id, minutes, **extra):
    performed = (datetime.now(UTC) - timedelta(minutes=minutes)).isoformat()
    resp = client.post(
        f"/workouts/{workout_id}/sets",
        json={"exercise_name": "Remo T", "reps": 10, "weight": 55, "performed_at": performed, **extra},
    )
    assert resp.status_code == 201, resp.text


def _get(client, ctx):
    resp = client.get(f"/workouts/{ctx['id']}")
    assert resp.status_code == 200, resp.text
    return resp.json()


def _today(client):
    hoy = date.today().isoformat()
    return [w["id"] for d in client.get("/days").json() if d["date"] == hoy for w in d["workouts"]]


@given("a workout today")
def given_today(client, ctx):
    ctx["id"] = _new(client)


@given(parsers.parse('a workout today called "{name}"'))
def given_named(client, ctx, name):
    ctx["id"] = _new(client, name=name)


@given("another workout today")
def given_another(client, ctx):
    ctx["other"] = _new(client)


@given("a workout that does not exist")
def given_missing(ctx):
    ctx["id"] = 999_999


@given("a workout today that only has a block of cardio")
def given_block(client, ctx):
    # La app no apunta bloques, sólo el chat: se escribe en la base.
    ctx["id"] = _new(client)

    async def write():
        async for session in app.dependency_overrides[get_session]():
            session.add(
                ActivityBlock(
                    workout_id=ctx["id"],
                    position=0,
                    kind="walk",
                    duration_min_s=1800,
                    duration_max_s=1800,
                    duration_exact=True,
                )
            )
            await session.commit()

    client.portal.call(write)


@given(parsers.parse("{count:d} sets written down over the last {minutes:d} minutes"))
def given_written_many(client, ctx, count, minutes):
    for i in range(count):
        _set(client, ctx["id"], minutes - minutes * i / (count - 1), timed=False)


@given(parsers.parse("a set written down {minutes:d} minutes ago"))
def given_written(client, ctx, minutes):
    _set(client, ctx["id"], minutes, timed=False)


@given(parsers.parse("a set logged live {minutes:d} minutes ago"))
def given_live(client, ctx, minutes):
    _set(client, ctx["id"], minutes)


@when(parsers.parse("I say it took {minutes:d} minutes"))
def when_say(client, ctx, minutes):
    ctx["resp"] = client.patch(f"/workouts/{ctx['id']}", json={"duration_seconds": minutes * 60})


@when("I take the length back")
def when_unsay(client, ctx):
    resp = client.patch(f"/workouts/{ctx['id']}", json={"duration_seconds": None})
    assert resp.status_code == 200, resp.text


@when(parsers.parse("I move it to {days:d} days ago"))
def when_move(client, ctx, days):
    day = (date.today() - timedelta(days=days)).isoformat()
    ctx["resp"] = client.patch(f"/workouts/{ctx['id']}", json={"date": day})


@when("I leave it empty")
def when_leave(client, ctx):
    resp = client.delete(f"/workouts/{ctx['id']}", params={"only_empty": True})
    assert resp.status_code == 204, resp.text


@then("the workout has no length")
def then_none(client, ctx):
    assert _get(client, ctx)["duration_seconds"] is None


@then(parsers.parse("the workout took {minutes:d} minutes"))
def then_took(client, ctx, minutes):
    took = _get(client, ctx)["duration_seconds"]
    assert took is not None
    assert abs(took - minutes * 60) < 60


@then("the first set is not timed and the second is")
def then_timed(client, ctx):
    assert [s["timed"] for s in _get(client, ctx)["sets"]] == [False, True]


@then(parsers.parse("the day feed says it took {minutes:d} minutes"))
def then_feed(client, ctx, minutes):
    found = [w for d in client.get("/days").json() for w in d["workouts"] if w["id"] == ctx["id"]]
    assert found[0]["duration_seconds"] == minutes * 60


@then(parsers.parse("the activity of the day says {minutes:d} minutes, stated"))
def then_activity(client, ctx, minutes):
    hoy = date.today().isoformat()
    resp = client.get("/activity", params={"from": hoy, "to": hoy})
    assert resp.status_code == 200, resp.text
    session = resp.json()["days"][0]["sessions"][0]
    assert session["minutes"] == [minutes, minutes]
    assert session["timed_by"] == "stated"


@then(parsers.parse('it is still called "{name}"'))
def then_called(client, ctx, name):
    assert _get(client, ctx)["name"] == name


@then("it is refused")
def then_refused(ctx):
    assert ctx["resp"].status_code == 422


@then(parsers.parse("it belongs to {days:d} days ago, with its set"))
def then_belongs(client, ctx, days):
    got = _get(client, ctx)
    assert got["date"] == (date.today() - timedelta(days=days)).isoformat()
    assert len(got["sets"]) == 1


@then("today has no workouts")
def then_today_empty(client):
    hoy = date.today().isoformat()
    assert [d for d in client.get("/days").json() if d["date"] == hoy] == []


@then("today still has the other one")
def then_other(client, ctx):
    assert _today(client) == [ctx["other"]]


@then("today still has it")
def then_still(client, ctx):
    assert _today(client) == [ctx["id"]]


@then("it is not found")
def then_404(ctx):
    assert ctx["resp"].status_code == 404


@then("that length is mine")
def length_is_mine(client, ctx):
    assert _get(client, ctx)["duration_stated"] is True


@then("that length is measured")
def length_is_measured(client, ctx):
    assert _get(client, ctx)["duration_stated"] is False


# ── Lo que escribió el chat (#526) ─────────────────────────────────────────


@given(parsers.parse("a workout from {days:d} days ago"))
def given_past(client, ctx, days):
    ctx["id"] = _new(client, date=(date.today() - timedelta(days=days)).isoformat())


@given("the chat wrote a 45 minute run of 5 km in it")
def given_run(client, ctx):
    async def write():
        async for session in app.dependency_overrides[get_session]():
            session.add(
                ActivityBlock(
                    workout_id=ctx["id"],
                    position=0,
                    kind="run",
                    duration_min_s=2700,
                    duration_max_s=2700,
                    duration_exact=True,
                    distance_km=5,
                    note="suave",
                )
            )
            await session.commit()

    client.portal.call(write)


@when("I look at my training days")
def when_look(client, ctx):
    resp = client.get("/days")
    assert resp.status_code == 200, resp.text
    ctx["days"] = resp.json()


def _is_the_run(workout):
    [block] = workout["blocks"]
    assert (block["kind"], block["minutes"], block["distance_km"]) == ("run", [45, 45], 5)
    assert block["duration_exact"] is True
    assert block["note"] == "suave"
    assert block["speed_kmh"] is None, "what nobody said stays unknown"


@then("that workout shows one 45 minute run of 5 km")
def then_shows_run(ctx):
    [found] = [w for d in ctx["days"] for w in d["workouts"] if w["id"] == ctx["id"]]
    _is_the_run(found)


@then("opening it shows the same")
def then_opening(client, ctx):
    _is_the_run(_get(client, ctx))
