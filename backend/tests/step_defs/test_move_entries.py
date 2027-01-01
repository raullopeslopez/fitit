import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../features/move_entries.feature")

MOMENT = "2026-12-22T21:00:00+01:00"


@pytest.fixture()
def ctx():
    return {"foods": {}}


def _food(client, ctx, name):
    resp = client.post("/foods", json={"name": name, "kcal_100g": 100, "protein_100g": 20})
    assert resp.status_code == 201, resp.text
    ctx["foods"][name] = resp.json()["id"]
    return ctx["foods"][name]


def _slot(client, slot):
    resp = client.get("/food-log", params={"date": "2026-12-22"})
    assert resp.status_code == 200, resp.text
    return [e for e in resp.json()["entries"] if e["meal_slot"] == slot]


def _read(entries):
    """Todo lo que se lee de una toma menos en qué comida está."""
    return sorted(
        ({k: v for k, v in e.items() if k != "meal_slot"} for e in entries), key=lambda e: e["id"]
    )


def _move(client, entries, slot, **body):
    return client.post(
        "/food-log/move", json={"ids": [e["id"] for e in entries], "meal_slot": slot, **body}
    )


@given(parsers.parse('the cena was {servings:g} servings of the dish "{dish}" and {grams:g} g of "{food}"'))
def given_cena(client, ctx, servings, dish, grams, food):
    ingredients = [
        {"food_id": _food(client, ctx, name), "grams": g}
        for name, g in (("Lenteja cocida", 400), ("Chorizo", 100))
    ]
    made = client.post("/dishes", json={"name": dish, "servings": 4, "ingredients": ingredients}).json()
    resp = client.post(
        f"/dishes/{made['id']}/log",
        json={"servings": servings, "meal_slot": "cena", "logged_at": MOMENT},
    )
    assert resp.status_code == 201, resp.text
    resp = client.post(
        "/food-log",
        json={"food_id": _food(client, ctx, food), "grams": grams, "meal_slot": "cena", "logged_at": MOMENT},
    )
    assert resp.status_code == 201, resp.text
    ctx["before"] = _slot(client, "cena")


@given(parsers.parse('"{name}" is corrected to {kcal:g} kcal afterwards'))
def given_corrected(client, ctx, name, kcal):
    resp = client.patch(f"/foods/{ctx['foods'][name]}", json={"kcal_100g": kcal})
    assert resp.status_code == 200, resp.text


@when("I move the whole cena to the comida")
def when_move_all(client, ctx):
    resp = _move(client, ctx["before"], "comida")
    assert resp.status_code == 200, resp.text


@when(parsers.parse('I move one ingredient of "{dish}" to the comida'))
def when_move_one(client, ctx, dish):
    ctx["one"] = next(e for e in ctx["before"] if e["group_name"] == dish)
    resp = _move(client, [ctx["one"]], "comida")
    assert resp.status_code == 200, resp.text


@when("I move it back to its dish in the cena")
def when_move_back(client, ctx):
    resp = _move(client, [ctx["one"]], "cena", group_id=ctx["one"]["group_id"])
    assert resp.status_code == 200, resp.text


@when("I move an entry that is not mine together with the cena")
def when_move_foreign(client, ctx):
    ctx["resp"] = _move(client, [*ctx["before"], {"id": 999999}], "comida")


@then("the comida reads the same as the cena did")
def then_same(client, ctx):
    assert _read(_slot(client, "comida")) == _read(ctx["before"])


@then("the cena is empty")
def then_empty(client):
    assert _slot(client, "cena") == []


@then("the comida is that ingredient, outside any dish")
def then_loose(client, ctx):
    (entry,) = _slot(client, "comida")
    assert entry["id"] == ctx["one"]["id"]
    assert (entry["group_id"], entry["dish_id"], entry["group_name"]) == (None, None, None)
    assert entry["kcal"] == ctx["one"]["kcal"]


@then("the cena reads the same as it did")
def then_back(client, ctx):
    assert _read(_slot(client, "cena")) == _read(ctx["before"])


@then("it is refused and nothing has moved")
def then_refused(client, ctx):
    assert ctx["resp"].status_code == 404
    assert _read(_slot(client, "cena")) == _read(ctx["before"])


@when(parsers.parse('I delete one ingredient of "{dish}" and undo it'))
def when_delete_undo(client, ctx, dish):
    one = next(e for e in ctx["before"] if e["group_name"] == dish)
    assert client.delete(f"/food-log/{one['id']}").status_code == 204
    back = {k: v for k, v in one.items() if v is not None}
    resp = client.post("/food-log/restore", json={"entries": [back]})
    assert resp.status_code == 201, resp.text


@then(parsers.parse('"{dish}" is still one dish with the same ingredients'))
def then_one_dish(client, ctx, dish):
    def of(entries):
        return sorted((e["group_id"], e["food_name"], e["grams"]) for e in entries if e["group_name"] == dish)

    assert of(_slot(client, "cena")) == of(ctx["before"])
