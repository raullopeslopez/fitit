"""Paridad pública de projection/1 con datos sintéticos y un único reloj."""

# ruff: noqa: F811 — las fixtures importadas se piden como parámetros.
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from app.activity import ActivitySessionIn
from app.activity_log import log_session
from test_energia_v2_qa_mcp import linked  # noqa: F401 — fixture de chat vinculado
from test_energy_v2 import eat, given_history, given_profile, given_steps, given_target, weigh
from test_mcp_food import DIARY_TIMEZONE, chat, signing_key  # noqa: F401 — fixtures de linked

scenarios("../features/energy_projection.feature")

CASES = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "energy_projection_v1.json").read_text()
)
OPEN = CASES["open"]
OPEN_DAY = date.fromisoformat(OPEN["projection"]["window"]["day"])


def open_diary(c, clock):
    clock.move_to(datetime.fromisoformat(OPEN["projection"]["window"]["as_of"]), tick=False)
    given_profile(c, OPEN["profile"]["height_cm"], OPEN["profile"]["birth_year"])
    given_target(c, OPEN["target_kcal"])
    eat(c, OPEN_DAY, OPEN["projection"]["intake_kcal"], ["desayuno", "comida"])
    return OPEN_DAY


@given("the open food diary of the shared projection fixture", target_fixture="day")
def open_case(linked, time_machine):
    day = open_diary(linked, time_machine)
    given_history(linked, 14, OPEN["energy_v2"]["mean_expenditure_kcal"], 99.9)
    given_steps(linked, 4844, "today")
    return day


@given("an open food day with a weighed profile and no step sync", target_fixture="day")
def missing_steps(linked, time_machine):
    day = open_diary(linked, time_machine)
    weigh(linked, 1, 99.9)
    return day


@given("a day with 3000 steps, an overlapping walk and a later weighing", target_fixture="day")
def overlapping_walk(linked, time_machine):
    day = open_diary(linked, time_machine)
    case = CASES["treadmill"][0]
    weigh(linked, 1, case["kg"])
    given_steps(linked, case["steps"], "today")
    block = {
        key: case[key] for key in ("kind", "minutes", "speed_kmh", "incline_pct", "in_step_count")
    }

    async def record(session):
        await log_session(
            session,
            linked.user_id,
            ActivitySessionIn(day=day, blocks=[block]),
            today=day,
            channel="chat",
            source="chat",
            confirm_new_session=True,
        )

    linked.db(record)
    time_machine.shift(timedelta(days=1))
    weigh(linked, 0, CASES["weight_history"]["future_kg"])
    return day


@given(
    parsers.parse("a complete diary on {iso} when the Madrid clocks change"), target_fixture="day"
)
def dst_day(linked, time_machine, iso):
    day = date.fromisoformat(iso)
    time_machine.move_to(datetime.combine(day, time(18), DIARY_TIMEZONE), tick=False)
    given_profile(linked, 180, 1986)
    weigh(linked, 1, 99.9)
    given_steps(linked, 3000, "today")
    eat(linked, day, 1800, ["desayuno", "comida", "cena"])
    return day


def rest_energy(c, day, **params):
    r = c.web.get("/api/energy", params={"from": day.isoformat(), "to": day.isoformat(), **params})
    assert r.status_code == 200, r.text
    (result,) = r.json()
    assert result["date"] == day.isoformat()
    return result["energy"]


def read_all(c, day):
    iso = day.isoformat()
    c.call("get_day", day=iso)
    single = c.content()
    c.call("get_days", from_day=iso, to_day=iso)
    assert c.content()["days"] == [single]
    assert rest_energy(c, day) == single["energy"]
    return single


@when("I read that date in the app, get_day and get_days", target_fixture="diary")
def read_day(linked, day):
    return read_all(linked, day)


@then("all three return the fixture projection beside the original energy and target")
def original_fixture(diary):
    e = diary["energy"]
    assert e["method"] == "energy/2"
    assert diary["target_kcal"] == OPEN["target_kcal"]
    for key in ("active_kcal", "mean_expenditure_kcal", "expenditure_kcal", "balance_kcal"):
        assert e[key] == OPEN["energy_v2"][key]
    assert e["scenario"]["target_remaining_kcal"] == OPEN["energy_v2"]["target_remaining_kcal"]
    assert e["scenario"]["kind"] == "intake_minus_habitual"
    assert e["scenario"]["reference_kcal"] == 2900
    assert "too_few_meals" in e["warnings"]
    assert e["projection"] == OPEN["projection"]


@when("I preview the fixture dinner in the app and chat", target_fixture="previews")
def preview(linked, day, diary):
    kcal = CASES["preview"]["extra_kcal"]
    rest = rest_energy(linked, day, preview_kcal=kcal)
    assert {k: v for k, v in rest.items() if k != "projection"} == {
        k: v for k, v in diary["energy"].items() if k != "projection"
    }
    linked.call(
        "preview_food",
        items=[{"name": "Pan", "grams": kcal}],
        meal_slot="cena",
        day=day.isoformat(),
    )
    return rest["projection"], linked.content()["day"]["projection"]


@then("both return the fixture dinner projection")
def dinner_fixture(previews):
    for projection in previews:
        assert projection == CASES["preview"]["projection"]


@then("reading my diary again returns the original entries, target and energy")
def still_original(linked, day, diary):
    assert read_all(linked, day) == diary


@then("the missing steps leave the activity and projection unknown")
def unknown_steps(diary):
    p = diary["energy"]["projection"]
    case = CASES["missing_steps"]
    assert p["activity"]["steps"] is None
    assert p["activity"]["net_kcal"] == case["net_kcal"]
    assert p["activity"]["gaps"] == case["gaps"]
    assert p["projected_expenditure_kcal"] is p["projected_balance_kcal"] is None
    assert "steps_missing" in p["reasons"]


@when("the phone syncs zero steps and I read the day again", target_fixture="diary")
def sync_zero(linked, day):
    given_steps(linked, 0, "today")
    return read_all(linked, day)


@then("the projection uses zero recorded activity")
def zero_recorded(diary):
    p = diary["energy"]["projection"]
    case = CASES["zero_steps"]
    assert p["activity"]["steps"] == 0
    assert p["activity"]["net_kcal"] == case["net_kcal"]
    assert p["projected_expenditure_kcal"] == case["projected_expenditure_kcal"]


@then("both the weight and the net activity come from that day")
def historical(diary):
    p = diary["energy"]["projection"]
    case = CASES["treadmill"][0]
    assert p["basal"]["weight_kg"] == case["kg"]
    assert p["activity"]["sessions"] == 1
    assert p["activity"]["net_kcal"] == case["net_kcal"]
    assert "already_in_steps" in p["activity"]["assumptions"]
    assert p["projected_expenditure_kcal"] is not None


@when(
    parsers.parse("I read that date in the app, get_day and get_days at {hour} the next day"),
    target_fixture="diary",
)
def read_next_day(linked, day, hour, time_machine):
    time_machine.move_to(
        datetime.combine(day + timedelta(days=1), time.fromisoformat(hour), DIARY_TIMEZONE)
    )
    return read_all(linked, day)


@then(
    parsers.parse(
        "the food day is open with {hours:d} hours of civil rest and no accumulated total"
    )
)
def before_close(diary, hours):
    p = diary["energy"]["projection"]
    assert p["day_status"] == "open"
    assert p["activity"]["coverage"] == "complete"
    assert p["window"]["day"] == diary["date"]
    assert p["basal"]["rest_full_day_kcal"] == pytest.approx(
        p["basal"]["kcal_per_24h"] * hours / 24
    )
    assert p["accumulated_kcal"] is None
    assert "intraday_coverage_unknown" in p["accumulated_reasons"]


@then("the food day is closed and the accumulated expenditure matches the closed estimate")
def after_close(diary):
    e = diary["energy"]
    assert e["projection"]["day_status"] == "closed"
    assert e["balance_kcal"] is not None
    assert e["expenditure_kcal"] is not None
    assert e["projection"]["accumulated_kcal"] == e["expenditure_kcal"]
