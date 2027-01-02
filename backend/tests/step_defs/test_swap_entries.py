import asyncio
from datetime import date

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import select

from app.db import get_session
from app.main import app
from app.models import LogEntry, Plan, PlanEntry

scenarios("../features/swap_entries.feature")

MOMENT = "2026-12-22T21:00:00+01:00"
DAY = date(2026, 12, 22)


@pytest.fixture()
def ctx():
    return {"foods": {}}


def _food(client, ctx, name):
    if name not in ctx["foods"]:
        resp = client.post("/foods", json={"name": name, "kcal_100g": 200, "protein_100g": 20})
        assert resp.status_code == 201, resp.text
        ctx["foods"][name] = resp.json()["id"]
    return ctx["foods"][name]


def _cena(client):
    resp = client.get("/food-log", params={"date": DAY.isoformat()})
    assert resp.status_code == 200, resp.text
    return [e for e in resp.json()["entries"] if e["meal_slot"] == "cena"]


def _named(entries, name):
    return next(e for e in entries if e["food_name"] == name)


def _read(entries):
    """Todo lo que se lee de unas tomas menos su id, que al volver es otro."""
    return sorted(({k: v for k, v in e.items() if k != "id"} for e in entries), key=lambda e: e["food_name"])


def _new(client, ctx, name, grams, **extra):
    return {
        "food_id": _food(client, ctx, name), "grams": grams, "logged_at": MOMENT, "meal_slot": "cena", **extra,
    }


def _of_dish(entry):
    return {k: entry[k] for k in ("dish_id", "group_id", "group_name", "group_servings")}


def _swap(client, ctx, remove, add):
    resp = client.post("/food-log/swap", json={"remove": remove, "add": add})
    ctx["resp"] = resp
    return resp


def _db(work):
    async def run():
        async for session in app.dependency_overrides[get_session]():
            return await work(session)

    return asyncio.run(run())


def _dish(client, ctx, name, servings, ingredients):
    body = [{"food_id": _food(client, ctx, n), "grams": g} for n, g in ingredients]
    resp = client.post("/dishes", json={"name": name, "servings": servings, "ingredients": body})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


@given(
    parsers.parse(
        'the cena was {servings:g} servings of the dish "{dish}" with {g1:g} g of "{f1}" and {g2:g} g of "{f2}"'
    )
)
def given_cena(client, ctx, servings, dish, g1, f1, g2, f2):
    dish_id = _dish(client, ctx, dish, servings, [(f1, g1), (f2, g2)])
    resp = client.post(
        f"/dishes/{dish_id}/log", json={"servings": servings, "meal_slot": "cena", "logged_at": MOMENT}
    )
    assert resp.status_code == 201, resp.text
    ctx["before"] = _cena(client)


@given(parsers.parse('"{name}" was deleted'))
def given_deleted(client, ctx, name):
    assert client.delete(f"/food-log/{_named(ctx['before'], name)['id']}").status_code == 204
    ctx["before"] = _cena(client)


@given("the plan had another dish for that cena, and it is answered")
def given_plan(client, ctx):
    planned = _dish(client, ctx, "Sopa", 1, [("Lenteja cocida", 100)])

    async def work(session):
        entry = await session.get(LogEntry, ctx["before"][0]["id"])
        plan = Plan(user_id=entry.user_id, week_start=date(2026, 12, 21), seed=1)
        plan.entries.append(
            PlanEntry(log_date=DAY, slot="cena", dish_id=planned, status="swapped", log_entry_id=entry.id)
        )
        session.add(plan)
        await session.commit()

    _db(work)


@when(parsers.parse('I swap "{old}" for {grams:g} g of "{name}" in its dish'))
def when_swap(client, ctx, old, grams, name):
    entry = _named(ctx["before"], old)
    ctx["old"] = entry
    assert _swap(client, ctx, [entry["id"]], [_new(client, ctx, name, grams, **_of_dish(entry))]).status_code == 201


@when("I swap it back")
def when_swap_back(client, ctx):
    old = ctx["old"]
    back = {k: v for k, v in old.items() if v is not None and k not in ("id", "log_date")} | {"logged_at": MOMENT}
    assert _swap(client, ctx, [ctx["resp"].json()[0]["id"]], [back]).status_code == 201


@when(parsers.parse('I add {grams:g} g of "{name}" to the dish'))
def when_add(client, ctx, grams, name):
    extra = _of_dish(ctx["before"][0])
    assert _swap(client, ctx, [], [_new(client, ctx, name, grams, **extra)]).status_code == 201


@when(parsers.parse('I swap the whole dish for the dish "{dish}" with {grams:g} g of "{name}"'))
def when_swap_dish(client, ctx, dish, grams, name):
    dish_id = _dish(client, ctx, dish, 1, [(name, grams)])
    new = _new(client, ctx, name, grams, dish_id=dish_id, group_id="otro", group_name=dish, group_servings=1)
    assert _swap(client, ctx, [e["id"] for e in ctx["before"]], [new]).status_code == 201


@when(parsers.parse('I swap an entry that does not exist for {grams:g} g of "{name}"'))
def when_swap_foreign(client, ctx, grams, name):
    _swap(client, ctx, [ctx["before"][0]["id"], 99999], [_new(client, ctx, name, grams)])


@then(parsers.re(r'the cena is one dish "(?P<dish>[^"]+)" with (?P<names>.+)'))
def then_one_dish(client, dish, names):
    entries = _cena(client)
    assert sorted(e["food_name"] for e in entries) == sorted(n.strip('"') for n in names.split(" and "))
    assert len({e["group_id"] for e in entries}) == 1 and entries[0]["group_id"]
    assert {e["group_name"] for e in entries} == {dish}


@then(parsers.parse('"{name}" reads the same as it did'))
def then_same_one(client, ctx, name):
    assert _named(_cena(client), name) == _named(ctx["before"], name)


@then("the cena reads the same as it did")
def then_same(client, ctx):
    assert _read(_cena(client)) == _read(ctx["before"])


@then(parsers.parse('"{name}" has {kcal:g} kcal'))
def then_kcal(client, name, kcal):
    assert _named(_cena(client), name)["kcal"] == kcal


@then("it is not the old dish group")
def then_new_group(client, ctx):
    assert _cena(client)[0]["group_id"] not in ("otro", ctx["before"][0]["group_id"])


@then("the plan still has that cena answered by an entry that exists")
def then_plan(client):
    async def work(session):
        row = (await session.execute(select(PlanEntry))).scalar_one()
        return row.status, row.log_entry_id

    status, entry_id = _db(work)
    assert status == "swapped"
    assert entry_id in {e["id"] for e in _cena(client)}


@then("it is refused and the cena reads the same as it did")
def then_refused(client, ctx):
    assert ctx["resp"].status_code == 404
    assert _cena(client) == ctx["before"]
