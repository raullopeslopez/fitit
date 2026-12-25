import re
from datetime import date, timedelta

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../features/usual_exercises.feature")


@pytest.fixture()
def ctx():
    return {}


def _train(client, name, days_ago, sets):
    day = (date.today() - timedelta(days=days_ago)).isoformat()
    workout_id = client.post("/workouts", json={"date": day}).json()["id"]
    for fields in sets:
        resp = client.post(f"/workouts/{workout_id}/sets", json={"exercise_name": name, **fields})
        assert resp.status_code == 201, resp.text
    return workout_id


def _pairs(text):
    return [
        {"weight": float(w), "reps": int(r)} for w, r in re.findall(r"([\d.]+) x (\d+)", text)
    ]


@given(parsers.re(r'I trained "(?P<name>[^"]+)" (?P<days>[\d, and]+) days ago$'))
def given_days(client, name, days):
    for d in re.findall(r"\d+", days):
        _train(client, name, int(d), [{"weight": 40, "reps": 10}])


@given(parsers.re(r'I trained "(?P<name>[^"]+)" (?P<days>\d+) days ago with (?P<n>\d+) sets$'))
def given_many(client, name, days, n):
    _train(client, name, int(days), [{"weight": 40, "reps": 10}] * int(n))


@given(parsers.re(r'I trained "(?P<name>[^"]+)" (?P<days>\d+) days ago with (?P<sets>[\d.]+ x .+)$'))
def given_sets(client, name, days, sets):
    _train(client, name, int(days), _pairs(sets))


@given(parsers.re(r'I am training "(?P<name>[^"]+)" now with (?P<sets>.+)$'))
def given_now(client, ctx, name, sets):
    ctx["now"] = _train(client, name, 0, _pairs(sets))


@given(parsers.parse('an exercise "{name}" with no sets'))
def given_unlogged(client, name):
    assert client.post("/exercises", json={"name": name}).status_code == 201


@given(parsers.parse('I did {minutes:d} minutes and {km:g} km of "{name}" {days:d} days ago'))
def given_cardio(client, minutes, km, name, days):
    _train(client, name, days, [{"kind": "cardio", "duration_seconds": minutes * 60, "distance": km}])


@when("I ask for my exercises")
def when_ask(client, ctx):
    resp = client.get("/exercises/usual")
    assert resp.status_code == 200, resp.text
    ctx["list"] = resp.json()


@when("I ask for my exercises from the session I am in")
def when_ask_now(client, ctx):
    resp = client.get("/exercises/usual", params={"exclude_workout_id": ctx["now"]})
    assert resp.status_code == 200, resp.text
    ctx["list"] = resp.json()


def _one(ctx, name):
    return next(e for e in ctx["list"] if e["name"] == name)


@then(parsers.parse("they come as {names}"))
def then_order(ctx, names):
    assert [e["name"] for e in ctx["list"]] == re.findall(r'"([^"]+)"', names)


@then(parsers.re(r'"(?P<name>[^"]+)" last went (?P<sets>[\d.]+ x .+), (?P<days>\d+) days ago$'))
def then_last(ctx, name, sets, days):
    e = _one(ctx, name)
    assert [{"weight": s["weight"], "reps": s["reps"]} for s in e["last_sets"]] == _pairs(sets)
    assert e["last_date"] == (date.today() - timedelta(days=int(days))).isoformat()


@then(parsers.parse('the marks of "{name}" are {marks}'))
def then_marks(ctx, name, marks):
    want = [{"reps": int(r), "weight": float(w)} for w, r in re.findall(r"([\d.]+) at (\d+)", marks)]
    assert _one(ctx, name)["best_by_reps"] == want


@then(parsers.parse('"{name}" has no last time'))
def then_nothing(ctx, name):
    e = _one(ctx, name)
    assert e["last_sets"] == [] and e["last_date"] is None and e["best_by_reps"] == []


@then(parsers.parse('"{name}" last went {minutes:d} minutes and {km:g} km'))
def then_cardio(ctx, name, minutes, km):
    e = _one(ctx, name)
    assert e["kind"] == "cardio"
    assert [(s["duration_seconds"], s["distance"]) for s in e["last_sets"]] == [(minutes * 60, km)]
