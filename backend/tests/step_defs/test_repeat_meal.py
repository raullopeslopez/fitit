import asyncio
from datetime import datetime, timedelta

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from app.auth import get_current_user
from app.db import get_session
from app.main import app
from app.models import Food, LogEntry, User
from app.nutrition import food_log_date

scenarios("../features/repeat_meal.feature")

HOY = datetime.fromisoformat("2026-12-22T21:00:00+01:00")
AYER = HOY - timedelta(days=1)
# Lo que la pantalla lee de una toma: si esto coincide, se lee igual.
LEIDO = (
    "food_id", "food_name", "grams", "edible_grams", "kcal", "protein", "meal_slot",
    "measure", "measure_count", "measure_size", "quantity_estimated", "group_name", "group_servings",
)


@pytest.fixture()
def ctx():
    return {"foods": {}}


def _food(client, ctx, name, **body):
    resp = client.post("/foods", json={"name": name, "kcal_100g": 100, "protein_100g": 20, **body})
    assert resp.status_code == 201, resp.text
    ctx["foods"][name] = resp.json()["id"]
    return ctx["foods"][name]


def _log(client, food_id, **body):
    resp = client.post(
        "/food-log",
        json={"food_id": food_id, "meal_slot": "cena", "logged_at": AYER.isoformat(), **body},
    )
    assert resp.status_code == 201, resp.text


def _cena(client, moment):
    resp = client.get("/food-log", params={"date": food_log_date(moment).isoformat()})
    assert resp.status_code == 200, resp.text
    return [e for e in resp.json()["entries"] if e["meal_slot"] == "cena"]


@given(parsers.parse('yesterday\'s cena was {grams:g} g of "{one}" and {count:g} "{measure}" of "{two}"'))
def given_two(client, ctx, grams, one, count, measure, two):
    _log(client, _food(client, ctx, one), grams=grams)
    _log(client, _food(client, ctx, two), measure=measure, quantity=count)


@given(parsers.parse('yesterday\'s cena was about {grams:g} g of "{name}"'))
def given_guess(client, ctx, grams, name):
    resp = client.post(
        "/food-log/batch",
        json={
            "entries": [{"food_id": _food(client, ctx, name), "grams": grams, "estimated": True}],
            "meal_slot": "cena",
            "logged_at": AYER.isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text


@given(parsers.parse('yesterday\'s cena was {servings:g} servings of the dish "{name}"'))
def given_dish(client, ctx, servings, name):
    food = _food(client, ctx, "Lenteja cocida")
    dish = client.post(
        "/dishes", json={"name": name, "servings": 4, "ingredients": [{"food_id": food, "grams": 400}]}
    ).json()
    resp = client.post(
        f"/dishes/{dish['id']}/log",
        json={"servings": servings, "meal_slot": "cena", "logged_at": AYER.isoformat()},
    )
    assert resp.status_code == 201, resp.text


@given(parsers.parse('yesterday\'s cena was {grams:g} g of "{name}" weighed with the bone'))
def given_bone(client, ctx, grams, name):
    _log(client, _food(client, ctx, name, refuse_pct=30, kcal_basis="edible"), grams=grams, with_bone=True)


@given(parsers.parse('somebody else\'s cena yesterday was {grams:g} g of "{name}"'))
def given_other(client, grams, name):
    async def _run():
        gen = app.dependency_overrides[get_session]()
        session = await gen.__anext__()
        try:
            other = User(username="bob", password_hash="x")
            food = Food(user_id=None, name=name, name_folded=name.lower(), source="ciqual", kcal_100g=100)
            session.add_all([other, food])
            await session.flush()
            assert other.id != app.dependency_overrides[get_current_user]()
            session.add(
                LogEntry(
                    user_id=other.id, logged_at=AYER, log_date=food_log_date(AYER), meal_slot="cena",
                    food_id=food.id, food_name_snapshot=name, grams=grams,
                )
            )
            await session.commit()
        finally:
            await gen.aclose()

    asyncio.run(_run())


@given(parsers.parse('I correct "{name}" to {kcal:g} kcal per 100 g'))
def given_corrected(client, ctx, name, kcal):
    resp = client.patch(f"/foods/{ctx['foods'][name]}", json={"kcal_100g": kcal})
    assert resp.status_code == 200, resp.text


@when("I repeat yesterday's cena today")
def when_repeat(client, ctx):
    ctx["before"] = _cena(client, AYER)
    ctx["resp"] = client.post(
        "/food-log/repeat",
        json={
            "from_date": food_log_date(AYER).isoformat(),
            "meal_slot": "cena",
            "logged_at": HOY.isoformat(),
        },
    )


@then("today's cena reads the same as yesterday's")
def then_same(client, ctx):
    assert ctx["resp"].status_code == 201, ctx["resp"].text
    today = _cena(client, HOY)
    assert today and [e["id"] for e in today] == [e["id"] for e in ctx["resp"].json()]
    assert [{k: e[k] for k in LEIDO} for e in today] == [{k: e[k] for k in LEIDO} for e in ctx["before"]]


@then("yesterday's cena is still there")
def then_still(client, ctx):
    assert _cena(client, AYER) == ctx["before"]


@then(parsers.parse('today\'s "{name}" is still an estimate'))
def then_estimate(client, name):
    (entry,) = _cena(client, HOY)
    assert entry["food_name"] == name
    assert entry["quantity_estimated"] is True
    assert entry["entry_source"] == "estimated"


@then(parsers.parse('today\'s cena is one dish, "{name}", with {servings:g} servings'))
def then_dish(client, ctx, name, servings):
    today = _cena(client, HOY)
    (group,) = {e["group_id"] for e in today}
    assert group and group != ctx["before"][0]["group_id"]
    assert {(e["group_name"], e["group_servings"]) for e in today} == {(name, servings)}
    ctx["group"] = group


@then("changing today's dish leaves yesterday's alone")
def then_apart(client, ctx):
    assert client.patch(f"/food-log/groups/{ctx['group']}", json={"servings": 1}).status_code == 200
    assert _cena(client, AYER) == ctx["before"]


@then(parsers.parse('today\'s "{name}" has {kcal:g} kcal'))
def then_kcal(client, name, kcal):
    (entry,) = [e for e in _cena(client, HOY) if e["food_name"] == name]
    assert entry["kcal"] == pytest.approx(kcal)


@then("it says there is nothing to repeat")
def then_nothing(ctx):
    assert ctx["resp"].status_code == 404


@then("today's cena is still empty")
def then_empty(client):
    assert _cena(client, HOY) == []


# --- Borrar una comida entera y deshacerlo (#528) ----------------------------
def _dia(client):
    resp = client.get("/food-log", params={"date": food_log_date(AYER).isoformat()})
    assert resp.status_code == 200, resp.text
    return resp.json()["entries"]


@given(parsers.parse('yesterday\'s cena also had {grams:g} g of "{name}"'))
def given_also(client, ctx, grams, name):
    _log(client, _food(client, ctx, name), grams=grams)


@given(parsers.parse('yesterday\'s snack was {grams:g} g of "{name}"'))
def given_snack(client, ctx, grams, name):
    _log(client, _food(client, ctx, name), grams=grams, meal_slot="snack")


@given(parsers.parse('yesterday {grams:g} g of "{name}" went to no meal'))
def given_no_meal(client, ctx, grams, name):
    _log(client, _food(client, ctx, name), grams=grams, meal_slot=None)


def _borrar(client, ctx, slot):
    ctx["borradas"] = [e for e in _dia(client) if e["meal_slot"] == slot]
    params = {"date": food_log_date(AYER).isoformat()}
    if slot:
        params["meal_slot"] = slot
    ctx["resp"] = client.delete("/food-log/meals", params=params)


@when("I delete yesterday's cena")
def when_delete(client, ctx):
    _borrar(client, ctx, "cena")


@when("I delete what went to no meal yesterday")
def when_delete_loose(client, ctx):
    _borrar(client, ctx, None)


def _deshacer(client, ctx, **cambio):
    # Lo que manda la pantalla: lo que leyó antes de borrar, con el reloj del móvil.
    entries = [{**e, "logged_at": AYER.isoformat(), **cambio} for e in ctx["borradas"]]
    ctx["resp"] = client.post("/food-log/restore", json={"entries": entries})


@when("I undo the deletion")
def when_undo(client, ctx):
    _deshacer(client, ctx)
    assert ctx["resp"].status_code == 201, ctx["resp"].text


@when("I undo the deletion with a food that is not mine")
def when_undo_foreign(client, ctx):
    ctx["borradas"][-1]["food_id"] = 999_999
    _deshacer(client, ctx)
    assert ctx["resp"].status_code == 404


@then("yesterday's cena is empty")
def then_cena_empty(client, ctx):
    assert _cena(client, AYER) == []


@then("yesterday's cena reads as it did")
def then_as_it_did(client, ctx):
    campos = (*LEIDO, "quantity_source", "weight_basis", "volume_ml", "dish_id", "entry_source", "logged_at")
    assert ctx["borradas"]
    assert [{k: e[k] for k in campos} for e in _cena(client, AYER)] == [
        {k: e[k] for k in campos} for e in ctx["borradas"]
    ]


@then("only the dish is grouped")
def then_only_dish(client):
    assert [bool(e["group_id"]) for e in _cena(client, AYER)] == [True, False]


@then("yesterday's snack is still there")
def then_snack(client, ctx):
    assert ctx["resp"].status_code == 204, ctx["resp"].text
    assert [e["meal_slot"] for e in _dia(client)] == ["snack"]


@then("nothing is left without a meal yesterday")
def then_no_loose(client, ctx):
    assert ctx["resp"].status_code == 204, ctx["resp"].text
    assert _dia(client) == []


@then("it says there is nothing to delete")
def then_nothing_to_delete(ctx):
    assert ctx["resp"].status_code == 404
