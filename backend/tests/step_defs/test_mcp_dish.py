"""Pasos de `mcp_dish.feature`: dictar un plato al chat y repetirlo (#504).

El arnés es el de `test_mcp_food.py`: el chat habla con `/mcp` por la app de
verdad, y lo que hago «en la app» entra por la API REST como el mismo usuario.
"""

import re
import uuid
from datetime import timedelta

from pytest_bdd import given, parsers, scenarios, then, when

from app.models import ExternalIdentity
from test_mcp_food import (  # noqa: F401 — `chat` y `signing_key` son fixtures
    ISSUER,
    SUBJECT,
    P,
    chat,
    signing_key,
    today,
)

scenarios("../features/mcp_dish.feature")

LUNCH = "comida"


def _servings(text: str) -> float:
    return float(text)


# --- Background -----------------------------------------------------------------


@given("my chat account is linked to my Fitit diary")
def given_linked(chat):
    async def add(session):
        session.add(ExternalIdentity(issuer=ISSUER, subject=SUBJECT, user_id=chat.user_id))

    chat.db(add)


@given(P('the chat calls as client "{client_id:Q}"'))
def given_client(chat, client_id):
    chat.client_id = client_id


@given(P('writing is granted to client "{client_id:Q}"'))
def given_write_grant(chat, client_id):
    chat.grant(client_id)


@given(P('a food "{name:Q}" with {kcal:g} kcal per 100 g'))
def given_food(chat, name, kcal):
    chat.create_food(name, kcal)


# --- Ayudas ---------------------------------------------------------------------


def _items(text: str) -> list[dict]:
    """`300 g of "A" and 50 g of "B"` → items de log_food."""
    found = re.findall(r'(an estimated )?([\d.]+) g of "([^"]+)"', text)
    assert found, text
    items = []
    for estimated, grams, name in found:
        item = {"name": name, "grams": float(grams)}
        if estimated:
            item["estimated"] = True
        items.append(item)
    return items


def _dish_call(chat, tool, dish, items=None, meal_slot=None, day=None):
    args = {"dish": dish}
    if items is not None:
        args["items"] = items
    if meal_slot:
        args["meal_slot"] = meal_slot
    if day is not None:
        args["day"] = day.isoformat()
    if tool == "log_food":
        args["request_id"] = uuid.uuid4().hex
    return chat.call(tool, **args)


def _at_lunch_today(chat):
    return [e for e in chat.entries() if e.meal_slot == LUNCH and e.log_date == today()]


def _grams_by_food(entries) -> dict[str, float]:
    return {e.food_name_snapshot: e.grams for e in entries}


# --- Dado -----------------------------------------------------------------------


@given(
    parsers.re(
        r'the chat logged the dish "(?P<name>[^"]+)" (?P<ago>\d+) days ago with (?P<rest>.+)'
    )
)
def given_logged_dish(chat, name, ago, rest):
    _dish_call(
        chat, "log_food", {"name": name}, _items(rest), LUNCH, today() - timedelta(days=int(ago))
    )
    assert chat.content()["dish"]["group_id"], chat.content()


@given(P('"{food:Q}" was deleted from that dish in the diary'))
def given_deleted_from_dish(chat, food):
    (entry,) = [e for e in chat.entries() if e.food_name_snapshot == food]
    resp = chat.web.delete(f"/api/food-log/{entry.id}")
    assert resp.status_code == 204, resp.text


@given(
    parsers.re(r'a saved dish "(?P<name>[^"]+)" for (?P<servings>\d+) servings with (?P<rest>.+)')
)
def given_saved_dish(chat, name, servings, rest):
    ingredients = [
        {"food_id": chat.foods[i["name"]]["id"], "grams": i["grams"]} for i in _items(rest)
    ]
    resp = chat.web.post(
        "/api/dishes", json={"name": name, "servings": int(servings), "ingredients": ingredients}
    )
    assert resp.status_code == 201, resp.text
    chat.dish_id = resp.json()["id"]


# --- Cuando ---------------------------------------------------------------------


@when(parsers.re(r'the chat logs the dish "(?P<name>[^"]+)" for lunch with (?P<rest>.+)'))
def when_log_dictated(chat, name, rest):
    _dish_call(chat, "log_food", {"name": name}, _items(rest), LUNCH)


@when(P('the chat logs {grams:g} g of "{name:Q}"'))
def when_log_plain(chat, grams, name):
    chat.log([{"name": name, "grams": grams}])
    chat.content()


@when(P('the chat previews the dish "{name:Q}" by its name alone'))
def when_preview_by_name(chat, name):
    _dish_call(chat, "preview_food", {"name": name})


@when(P('the chat logs the dish "{name:Q}" for lunch by its name alone'))
def when_log_by_name(chat, name):
    _dish_call(chat, "log_food", {"name": name}, meal_slot=LUNCH)


@when(P('the chat logs {servings:g} servings of the dish "{name:Q}" for lunch by its name alone'))
def when_log_servings_by_name(chat, servings, name):
    _dish_call(chat, "log_food", {"name": name, "servings": servings}, meal_slot=LUNCH)


@when(P('the chat logs {servings:g} servings of the saved dish "{name:Q}" for lunch'))
def when_log_saved(chat, servings, name):
    _dish_call(chat, "log_food", {"dish_id": chat.dish_id, "servings": servings}, meal_slot=LUNCH)


# --- Entonces -------------------------------------------------------------------


@then(
    parsers.re(
        r'every entry at lunch is the dish "(?P<name>[^"]+)" with (?P<servings>[\d.]+) servings?'
    )
)
def then_every_lunch_entry(chat, name, servings):
    chat.content()
    entries = _at_lunch_today(chat)
    assert entries
    assert {e.group_name for e in entries} == {name}
    assert {e.group_servings for e in entries} == {float(servings)}
    assert len({e.group_id for e in entries}) == 1 and entries[0].group_id


@then(P('the chat is told it logged the dish "{name:Q}", {kcal:g} kcal'))
def then_told_logged(chat, name, kcal):
    dish = chat.content()["dish"]
    assert dish["name"] == name
    assert dish["kcal"] == kcal


@then("no entry is in a dish")
def then_no_group(chat):
    entries = chat.entries()
    assert entries
    assert all(e.group_id is None and e.group_name is None for e in entries)
    assert chat.content().get("dish") is None


@then(P('the preview is the dish "{name:Q}" from {ago:d} days ago, {kcal:g} kcal'))
def then_preview_last_time(chat, name, ago, kcal):
    dish = chat.content()["dish"]
    assert dish["name"] == name
    assert dish["source"] == "last_time"
    assert dish["from_day"] == (today() - timedelta(days=ago)).isoformat()
    assert dish["kcal"] == kcal


@then(P('the preview is the saved dish "{name:Q}", {servings:g} serving'))
def then_preview_saved(chat, name, servings):
    dish = chat.content()["dish"]
    assert dish["name"] == name
    assert dish["source"] == "saved"
    assert dish["servings"] == servings
    assert dish["dish_id"] == chat.dish_id


@then(parsers.re(r"it previews (?P<rest>.+?)(?P<only> only)?$"))
def then_previews(chat, rest, only):
    lines = chat.content()["lines"]
    assert {line["food"]: line["grams"] for line in lines} == {
        i["name"]: i["grams"] for i in _items(rest)
    }


@then(parsers.re(r"only the (?P<count>\d+) entries of (?:\d+ days ago|before) are in the diary"))
def then_only_entries(chat, count):
    assert len(chat.entries()) == int(count)


@then(parsers.re(r"lunch today has (?P<rest>.+)"))
def then_lunch_has(chat, rest):
    assert _grams_by_food(_at_lunch_today(chat)) == {i["name"]: i["grams"] for i in _items(rest)}


@then(P('the previewed "{food:Q}" is an estimate'))
def then_previewed_estimate(chat, food):
    (line,) = [line for line in chat.content()["lines"] if line["food"] == food]
    assert line["estimated"] is True


@then(P('the chat is asked which dish: "{first:Q}" or "{second:Q}"'))
def then_asked_which(chat, first, second):
    out = chat.content()
    assert out["dish"] is None
    assert out["dish_unresolved"]["status"] == "ambiguous"
    assert [c["name"] for c in out["dish_unresolved"]["candidates"]] == [first, second]


@then(P('the chat is told there is no dish "{name:Q}"'))
def then_no_dish(chat, name):
    out = chat.content()
    assert out["dish"] is None
    assert out["dish_unresolved"] == {"text": name, "status": "not_found", "candidates": []}


@then("nothing is logged")
def then_nothing(chat):
    assert chat.entries() == []


@then(P('"{name:Q}" comes back unresolved'))
def then_unresolved(chat, name):
    assert name in [u["text"] for u in chat.content()["unresolved"]]


@when("the chat logs nothing at all")
def when_log_nothing(chat):
    chat.call("log_food", request_id=uuid.uuid4().hex)


@then("the chat is told to give the items eaten, or a dish")
def then_told_give_something(chat):
    assert "give the items eaten, or a dish" in chat.error()


@given(P('that dish was renamed in the diary to "{name:Q}"'))
def given_renamed_in_diary(chat, name):
    (group_id,) = {e.group_id for e in chat.entries()}
    resp = chat.web.patch(f"/api/food-log/groups/{group_id}", json={"name": name})
    assert resp.status_code == 200, resp.text
