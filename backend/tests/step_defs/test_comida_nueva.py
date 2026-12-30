"""Comida en el diseño nuevo (#474): lo de siempre por comida, nombre corto,
familia de color y la semana contra el objetivo de cada día."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from app.main import app

scenarios("../features/comida_nueva.feature")

COMIDAS = {"breakfast": "desayuno", "dinner": "cena"}


@pytest.fixture()
def ctx():
    return {"foods": {}}


def _sembrar_catalogo(name, subgroup, aliases=()):
    """El catálogo compartido no tiene puerta HTTP: se siembra por debajo."""
    from app.db import get_session
    from app.models import Food, FoodAlias
    from app.naming import fold_exercise_name as fold

    async def go():
        gen = app.dependency_overrides[get_session]()
        session = await gen.__anext__()
        try:
            food = Food(
                user_id=None,
                name=name,
                name_folded=fold(name),
                source="ciqual",
                source_ref=name,
                group_code=subgroup[:2],
                subgroup_code=subgroup,
                kcal_100g=100,
            )
            food.aliases = [FoodAlias(alias=a, alias_folded=fold(a)) for a in aliases]
            session.add(food)
            await session.commit()
            return food.id
        finally:
            await gen.aclose()

    return asyncio.run(go())


def _mio(client, ctx, name):
    if name not in ctx["foods"]:
        resp = client.post("/foods", json={"name": name, "kcal_100g": 100})
        assert resp.status_code == 201, resp.text
        ctx["foods"][name] = resp.json()["id"]
    return ctx["foods"][name]


def _apuntar(client, food_id, grams, slot=None, dias_atras=0):
    hoy = datetime.now(UTC).date()
    body = {"food_id": food_id, "grams": grams}
    if slot:
        body["meal_slot"] = slot
    if dias_atras:
        body["logged_at"] = f"{hoy - timedelta(days=dias_atras)}T12:00:00+00:00"
    resp = client.post("/food-log", json=body)
    assert resp.status_code == 201, resp.text


@given(
    parsers.parse(
        'I had {meal} on {n:d} days, with "{a}" on {k:d} of them and "{b}" on {m:d}'
    )
)
@given(
    parsers.parse(
        'I had {meal} on {n:d} days, with "{a}" on {k:d} of them and "{b}" on {m:d} of them'
    )
)
def given_meals(client, ctx, meal, n, a, k, b, m):
    slot = COMIDAS[meal]
    for dia in range(1, n + 1):
        if dia <= k:
            _apuntar(client, _mio(client, ctx, a), 60, slot, dia)
        elif dia <= k + m:
            _apuntar(client, _mio(client, ctx, b), 60, slot, dia)
        else:
            _apuntar(client, _mio(client, ctx, "Café"), 200, slot, dia)


@given(parsers.parse('I had dinner on {n:d} days, always the dish "{dish}" with "{name}"'))
def given_dish_dinners(client, ctx, n, dish, name):
    hoy = datetime.now(UTC).date()
    plato = client.post(
        "/dishes",
        json={"name": dish, "servings": 1, "ingredients": [{"food_id": _mio(client, ctx, name), "grams": 90}]},
    ).json()
    for dia in range(1, n + 1):
        resp = client.post(
            f"/dishes/{plato['id']}/log",
            json={"servings": 1, "meal_slot": "cena", "logged_at": f"{hoy - timedelta(days=dia)}T20:00:00+00:00"},
        )
        assert resp.status_code == 201, resp.text


@when("I ask for what I usually have at each meal", target_fixture="habitual")
def when_habitual(client):
    resp = client.get("/foods/habitual")
    assert resp.status_code == 200, resp.text
    return resp.json()


@then(parsers.parse('"{name}" is usual at {meal}'))
def then_usual(habitual, name, meal):
    assert any(f["name"] == name and f["meal_slot"] == COMIDAS[meal] for f in habitual), habitual


@then(parsers.parse('"{name}" is not usual'))
def then_not_usual(habitual, name):
    assert all(f["name"] != name for f in habitual), habitual


@then(parsers.parse('"{name}" is offered at {grams:g} g'))
def then_offered(habitual, name, grams):
    assert next(f for f in habitual if f["name"] == name)["grams"] == grams


@given(parsers.parse('the catalogue has "{name}" in subgroup "{sub}" also called "{a}" and "{b}"'))
def given_catalogue_two_aliases(ctx, client, name, sub, a, b):
    ctx["foods"][name] = _sembrar_catalogo(name, sub, (a, b))


@given(parsers.parse('the catalogue has "{name}" in subgroup "{sub}" also called "{a}"'))
def given_catalogue_alias(ctx, client, name, sub, a):
    ctx["foods"][name] = _sembrar_catalogo(name, sub, (a,))


@given(parsers.parse('the catalogue has "{name}" in subgroup "{sub}"'))
def given_catalogue(ctx, client, name, sub):
    ctx["foods"][name] = _sembrar_catalogo(name, sub)


@given(parsers.parse('I have added my own food "{name}"'))
def given_own(client, ctx, name):
    _mio(client, ctx, name)


@when(parsers.parse('I log {grams:g} g of "{name}" and read the day'), target_fixture="entry")
def when_log_and_read(client, ctx, grams, name):
    _apuntar(client, ctx["foods"][name], grams)
    entries = client.get("/food-log").json()["entries"]
    assert len(entries) == 1
    return entries[0]


@then(parsers.parse('the entry reads "{short}"'))
def then_short(entry, short):
    assert entry["short_name"] == short


@then(parsers.parse('the entry is in the family "{familia}"'))
def then_family(entry, familia):
    assert entry["familia"] == familia


@then("the entry has no family")
def then_no_family(entry):
    assert entry["familia"] is None


@given("my goal is to lose weight")
def given_goal(client):
    resp = client.patch("/targets", json={"goal": "cut"})
    assert resp.status_code == 200, resp.text


@when("I read the day", target_fixture="day")
def when_read_day(client):
    return client.get("/food-log").json()


@then(parsers.parse('the day\'s goal is "{goal}"'))
def then_goal(day, goal):
    assert day["goal"] == goal


@given(parsers.parse("my daily target is {kcal:d} kcal"))
def given_target(client, kcal):
    # Las kcal salen del reparto (Atwater): 100·4 + 20·9 + 355·4 = 2000.
    assert kcal == 2000
    resp = client.patch(
        "/auth/me", json={"objetivo_proteina": 100, "objetivo_grasa": 20, "objetivo_hidratos": 355}
    )
    assert resp.status_code == 200, resp.text


@given(parsers.parse("I have logged {kcal:d} kcal today"))
def given_logged_today(client, ctx, kcal):
    # 100 kcal por 100 g: los gramos son las kcal.
    _apuntar(client, _mio(client, ctx, "Lentejas"), kcal)


@when("I read the food week ending today", target_fixture="week")
def when_week(client):
    resp = client.get("/food-log/week")
    assert resp.status_code == 200, resp.text
    return resp.json()


@then("the week has 7 days, ending today")
def then_seven(client, week):
    hoy = client.get("/food-log").json()["date"]
    assert len(week) == 7
    assert week[-1]["date"] == hoy
    assert [d["date"] for d in week] == sorted(d["date"] for d in week)


@then(parsers.parse("today has {kcal:d} kcal against a target of {target:d}"))
def then_today(week, kcal, target):
    assert week[-1]["kcal"] == kcal
    assert week[-1]["target_kcal"] == target


@then("a day with nothing logged has unknown kcal, not zero")
def then_unknown(week):
    assert week[0]["kcal"] is None
