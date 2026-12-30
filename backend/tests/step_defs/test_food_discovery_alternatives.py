"""Pasos de food_discovery_alternatives.feature: `discover_foods` en el chat y en REST (#423)."""

import json
import uuid
import logging
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import select
from test_mcp_food import (  # noqa: F401 — `chat` y `signing_key` son fixtures
    ISSUER,
    SUBJECT,
    P,
    chat,
    signing_key,
    today,
)

from app.models import ExternalIdentity, Food, FoodPackage, LogEntry, User
from app.naming import fold_exercise_name as fold

scenarios("../features/food_discovery_alternatives.feature")


@pytest.fixture(autouse=True)
def _discover_logs(caplog):
    caplog.set_level(logging.INFO, logger="app.food_alternatives")


FAMILY_CODE = {"dairy": "0502", "meat": "0402"}
PROTEIN_10 = {"per_100g": {"protein": {"min": 10}}}


# --- Given ---------------------------------------------------------------------------


@given("my chat account is linked to my Fitit diary")
def given_linked(chat):
    async def add(session):
        session.add(ExternalIdentity(issuer=ISSUER, subject=SUBJECT, user_id=chat.user_id))

    chat.db(add)


@given(P('reading is granted to client "{client_id:Q}"'))
def given_read_grant(chat, client_id):
    chat.grant(client_id, access="read")


def _catalogue(chat, name, *, brand=None, family=None, kcal, protein, package=None):
    async def add(session):
        session.add(
            Food(
                name=name,
                name_folded=fold(name),
                brand=brand,
                brand_folded=fold(brand) if brand else None,
                source="off" if brand else "ciqual",
                kcal_100g=kcal,
                protein_100g=protein,
                fat_100g=1.0,
                carbs_100g=5.0,
                fiber_100g=0.0,
                subgroup_code=FAMILY_CODE.get(family),
                package_grams=package,
            )
        )

    chat.db(add)


@given(
    parsers.re(
        r'the shared catalogue has "(?P<name>[^"]+)"(?: from "(?P<brand>[^"]+)")?'
        r"(?: in the (?P<family>dairy|meat) family)? with (?P<kcal>[\d.]+) kcal and "
        r"(?P<protein>[\d.]+) g of protein per 100 g(?: in pots of (?P<pot>[\d.]+) g)?$"
    )
)
def given_catalogue(chat, name, brand, family, kcal, protein, pot):
    _catalogue(
        chat,
        name,
        brand=brand,
        family=family,
        kcal=float(kcal),
        protein=float(protein),
        package=float(pot) if pot else None,
    )


@given(
    parsers.parse(
        "the shared catalogue has {n:d} more foods with {protein:g} g of protein per 100 g"
    )
)
def given_many(chat, n, protein):
    for i in range(n):
        _catalogue(chat, f"Proteico {i:02d}", kcal=150, protein=protein, package=100)


@given(parsers.parse("the shared catalogue has {n:d} more foods with every figure and no package"))
def given_many_complete(chat, n):
    async def add(session):
        for i in range(n):
            session.add(
                Food(
                    name=f"P{i:03d}",
                    name_folded=f"p{i:03d}",
                    kcal_100g=100,
                    protein_100g=20,
                    fat_100g=1,
                    carbs_100g=1,
                    fiber_100g=1,
                )
            )

    chat.db(add)


@given(P('"{name:Q}" comes in units of {grams:g} g'))
def given_unit(chat, name, grams):
    food_id = _food_id(chat, name)

    async def add(session):
        session.add(FoodPackage(food_id=food_id, units=1, unit_grams=grams))

    chat.db(add)


def _food_id(chat, name):
    async def get(session):
        return (await session.execute(select(Food.id).where(Food.name == name))).scalar_one()

    return chat.db(get)


def _log(chat, name, grams, days_ago, measure=None, count=None, slot=None):
    food_id = _food_id(chat, name)

    async def add(session):
        for d in days_ago:
            session.add(
                LogEntry(
                    user_id=chat.user_id,
                    logged_at=datetime.now(UTC) - timedelta(days=d),
                    log_date=today() - timedelta(days=d),
                    food_id=food_id,
                    food_name_snapshot=name,
                    grams=grams,
                    measure=measure,
                    measure_count=count,
                    meal_slot=slot,
                )
            )

    chat.db(add)


@given(P('I have logged {a:g} g of "{name:Q}" on {n:d} days and {b:g} g on 1 day'))
def given_usual(chat, a, name, n, b):
    _log(chat, name, a, [4 + i for i in range(n)])
    _log(chat, name, b, [10])


@given(P('I have logged {count:g} "{measure:Q}" of "{name:Q}" weighing {grams:g} g on {n:d} days'))
def given_measure(chat, count, measure, name, grams, n):
    _log(chat, name, grams, [4 + i for i in range(n)], measure=measure, count=count)


@given(P('I have had {grams:g} g of "{name:Q}" as a snack on {n:d} days'))
def given_snack(chat, grams, name, n):
    _log(chat, name, grams, [4 + i for i in range(n)], slot="snack")


@given("nothing outside Fitit can be reached")
def given_offline(monkeypatch):
    async def refuse(*args, **kwargs):
        raise AssertionError("discover_foods tried to reach the network")

    monkeypatch.setattr(httpx.AsyncClient, "send", refuse)


# --- When ----------------------------------------------------------------------------


def _ask(chat, *queries):
    chat.call("discover_foods", queries=list(queries))
    return chat.content()


@when("the chat lists its tools")
def when_list(chat):
    chat.tools = {t["name"]: t for t in chat.rpc("tools/list", {})["tools"]}


@when(
    "the chat asks for alternatives with at least 10 g of protein per 100 g",
    target_fixture="answer",
)
def when_protein(chat):
    return _ask(chat, PROTEIN_10)


@when("the chat asks for alternatives without filters", target_fixture="answer")
def when_unfiltered(chat):
    return _ask(chat, {})


@when(
    parsers.re(
        r"the chat asks for a (?P<meal>snack|dinner) with at least 10 g of protein per 100 g$"
    ),
    target_fixture="answer",
)
def when_meal(chat, meal):
    return _ask(chat, {**PROTEIN_10, "meal_slot": {"snack": "snack", "dinner": "cena"}[meal]})


@when("the chat asks for a snack of the meat family", target_fixture="answer")
def when_snack_family(chat):
    return _ask(chat, {"family": "carne", "meal_slot": "snack"})


@when(
    parsers.parse(
        "the chat asks for alternatives of at most {kcal:g} kcal and at least {protein:g} g of protein"
    ),
    target_fixture="answer",
)
def when_per_amount(chat, kcal, protein):
    return _ask(chat, {"per_amount": {"kcal": {"max": kcal}, "protein": {"min": protein}}})


@when(P('the chat previews the alternative "{name:Q}" as offered'), target_fixture="preview")
def when_preview(chat, answer, name):
    alt = _alt(answer, name)
    chat.call("preview_food", items=[alt["preview_item"]])
    return chat.content()


@when("the app asks for the same alternatives", target_fixture="app_answer")
def when_app(chat):
    resp = chat.web.post("/api/foods/discover/alternatives", json={"queries": [PROTEIN_10]})
    assert resp.status_code == 200, resp.text
    return resp.json()


@when(
    "the chat asks in one call for dairy alternatives and meat alternatives",
    target_fixture="answer",
)
def when_batch(chat):
    return _ask(chat, {"family": "lacteo"}, {"family": "carne"})


# --- Then ----------------------------------------------------------------------------


def _alts(answer, i=0):
    return answer["results"][i]["alternatives"]


def _alt(answer, name, i=0):
    rows = [a for a in _alts(answer, i) if a["name"] == name]
    assert rows, f"{name} is not in {[a['name'] for a in _alts(answer, i)]}"
    return rows[0]


@then(P('"{name:Q}" is among them, marked read-only'))
def then_tool(chat, name):
    assert name in chat.tools, sorted(chat.tools)
    assert chat.tools[name]["annotations"]["readOnlyHint"] is True


@then(P('"{name:Q}" is offered as {count:g} "{measure:Q}" of {grams:g} g, from its package'))
def then_package(answer, name, count, measure, grams):
    amount = _alt(answer, name)["amount"]
    assert amount == {"measure": measure, "count": count, "grams": grams, "source": "package"}


@then(P('"{name:Q}" is offered as {grams:g} g, as I usually have it'))
def then_usual_grams(answer, name, grams):
    amount = _alt(answer, name)["amount"]
    assert amount == {"measure": None, "count": None, "grams": grams, "source": "usual"}


@then(P('"{name:Q}" is offered as {count:g} "{measure:Q}" of {grams:g} g, as I usually have it'))
def then_usual_measure(answer, name, count, measure, grams):
    amount = _alt(answer, name)["amount"]
    assert amount == {"measure": measure, "count": count, "grams": grams, "source": "usual"}


@then(P('"{name:Q}" brings {kcal:g} kcal and {protein:g} g of protein'))
def then_brings(answer, name, kcal, protein):
    n = _alt(answer, name)["nutrients"]
    assert (n["kcal"], n["protein"]) == (kcal, protein)


@then(P('"{name:Q}" has no amount, and says the amount is unknown'))
def then_no_amount(answer, name):
    alt = _alt(answer, name)
    assert alt["amount"] is None and alt["nutrients"] is None and alt["preview_item"] is None
    assert "amount_unknown" in alt["uncertainty"]


@then(P('"{name:Q}" still has its figures per 100 g'))
def then_per_100g(answer, name):
    assert _alt(answer, name)["per_100g"]["kcal"] == 120


@then(parsers.re(r"the alternatives are (?P<names>.+)$"))
def then_alternatives(answer, names):
    expected = {n.strip().strip('"') for n in names.replace(" and ", ", ").split(", ")}
    assert {a["name"] for a in _alts(answer)} == expected


@then(parsers.parse("the answer says {n:d} food was left out for an unknown amount"))
def then_amount_unknown(answer, n):
    assert answer["results"][0]["excluded_unknown"].get("amount") == n


@then("the preview has the same kcal as the alternative")
def then_preview_kcal(answer, preview):
    (line,) = preview["lines"]
    assert line["kcal"] == _alt(answer, "Skyr natural")["nutrients"]["kcal"]


@then("my diary is still empty")
def then_empty(chat):
    assert chat.entries() == []


@then("both answers are the same")
def then_same(answer, app_answer):
    assert app_answer == answer


@then(P('the first answer has "{a:Q}" and the second "{b:Q}"'))
def then_batch(answer, a, b):
    assert a in {x["name"] for x in _alts(answer, 0)}
    assert b in {x["name"] for x in _alts(answer, 1)}
    assert b not in {x["name"] for x in _alts(answer, 0)}


@then(parsers.parse("the answer has {n:d} alternatives and is under {size:d} bytes"))
def then_small(answer, n, size):
    assert len(_alts(answer)) == n
    # Lo que viaja: JSON compacto, sin los espacios que `json.dumps` añade por defecto.
    wire = json.dumps(answer, ensure_ascii=False, separators=(",", ":"))
    assert len(wire.encode()) < size, len(wire.encode())


@then("every alternative with an amount comes before any without one")
def then_amount_first(answer):
    has = [a["amount"] is not None for a in _alts(answer)]
    assert False in has and True in has, has
    assert has == sorted(has, reverse=True), [(a["name"], a["amount"]) for a in _alts(answer)]


@then("there are alternatives")
def then_some(answer):
    assert _alts(answer)


# --- Fuera de Fitit (#424) -------------------------------------------------------------


@when("the chat asks for habitual alternatives, ready to look outside", target_fixture="answer")
def when_habitual_external(chat):
    return _ask(chat, {"mode": "habitual", "external": "requested"})


@when(
    "the chat asks for alternatives with at least 15 g of protein per 100 g",
    target_fixture="answer",
)
def when_protein_15(chat):
    return _ask(chat, {"per_100g": {"protein": {"min": 15}}})


@when(
    "the chat asks for alternatives with at least 15 g of protein per 100 g, without looking outside",
    target_fixture="answer",
)
def when_protein_15_never(chat):
    return _ask(chat, {"per_100g": {"protein": {"min": 15}}, "external": "never"})


@when(
    "the chat asks for alternatives without filters, ready to look outside", target_fixture="answer"
)
def when_unfiltered_requested(chat):
    return _ask(chat, {"external": "requested"})


@when(
    "the chat asks for 2 alternatives with at least 15 g of protein per 100 g",
    target_fixture="answer",
)
def when_two(chat):
    return _ask(chat, {"per_100g": {"protein": {"min": 15}}, "k": 2})


@when(
    P(
        'the product found outside is saved as "{name:Q}" with {kcal:g} kcal and {protein:g} g '
        "of protein per 100 g in bottles of {grams:g} g"
    )
)
def when_saved(chat, name, kcal, protein, grams):
    # Por la única puerta de lo tuyo (`POST /foods`), como lo haría `create_food`.
    resp = chat.web.post(
        "/api/foods",
        json={
            "name": name,
            "brand": "Marca Ficticia",
            "kcal_100g": kcal,
            "protein_100g": protein,
            "fat_100g": 1,
            "carbs_100g": 3,
            "package_grams": grams,
        },
    )
    assert resp.status_code == 201, resp.text


@then(P('the chat may not look outside Fitit, because "{reason:Q}"'))
def then_stay_inside(answer, reason):
    ext = answer["results"][0]["external_search"]
    assert (ext["allowed"], ext["reason"]) == (False, reason), ext
    assert ext["max_searches"] is None and ext["max_products"] is None


@then(P('the chat may look outside Fitit, because "{reason:Q}"'))
def then_may_go_out(answer, reason):
    ext = answer["results"][0]["external_search"]
    assert (ext["allowed"], ext["reason"]) == (True, reason), ext


@then(parsers.parse("the budget is {searches:d} searches and {products:d} products"))
def then_budget(answer, searches, products):
    ext = answer["results"][0]["external_search"]
    assert (ext["max_searches"], ext["max_products"]) == (searches, products)


@then("the logs count the question without naming any food")
def then_logged(caplog, answer):
    lines = [r.getMessage() for r in caplog.records if r.name == "app.food_alternatives"]
    assert lines == ["discover mode=hibrido k=6 found=1 passed=1 external=few_internal_candidates"]
    assert "Pechuga" not in lines[0]


# --- Preferencias (#425) ---------------------------------------------------------------


def _set_notes(chat, notes, user_id=None):
    async def put(session):
        user = await session.get(User, user_id or chat.user_id)
        user.profile_notes = notes

    chat.db(put)


@given(P('my notes say "{notes:Q}"'))
def given_notes(chat, notes):
    _set_notes(chat, notes.replace("\\n", "\n"))


@given(P('another user\'s notes say "{notes:Q}"'))
def given_other_notes(chat, notes):
    async def add(session):
        other = User(username="otra", password_hash="x", profile_notes=notes.replace("\\n", "\n"))
        session.add(other)

    chat.db(add)


@given(P('writing is granted to client "{client_id:Q}"'))
def given_write_grant(chat, client_id):
    chat.grant(client_id, access="write")


@when(P('the chat saves my notes as "{notes:Q}"'))
def when_save_notes(chat, notes):
    chat.call("save_notes", request_id=uuid.uuid4().hex, notes=notes.replace("\\n", "\n"))
    assert not chat.result.get("isError"), chat.result


@when("the chat asks for alternatives without saying a mode", target_fixture="answer")
def when_no_mode(chat):
    return _ask(chat, {})


@when("the chat asks for habitual alternatives", target_fixture="answer")
def when_habitual(chat):
    return _ask(chat, {"mode": "habitual"})


@when(P('the chat asks for alternatives excluding "{term:Q}"'), target_fixture="answer")
def when_excluding(chat, term):
    return _ask(chat, {"exclude": [term]})


@then(
    parsers.re(
        r'the answer used mode "(?P<mode>\w+)", (?P<origin>by default|from my notes|from the request)$'
    )
)
def then_mode(answer, mode, origin):
    source = {"by default": "default", "from my notes": "notes", "from the request": "request"}
    result = answer["results"][0]
    assert (result["mode"], result["mode_from"]) == (mode, source[origin]), result


@then(P('"{name:Q}" is not among them'))
def then_absent(answer, name):
    assert name not in [a["name"] for a in _alts(answer)]


@then(P('"{name:Q}" is among them'))
def then_present(answer, name):
    _alt(answer, name)


@then(P('the answer says "{term:Q}" was left out by my notes'))
def then_by_notes(answer, term):
    assert answer["results"][0]["excluded_by_notes"] == [term]
