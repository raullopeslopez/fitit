"""Pasos de `formats_from_chat.feature`: el chat enriquece los formatos de un
alimento que ya tienes con `correct_food` (#417).

El chat, la app y la base son los de `test_mcp_food.py`; los pasos de preview y
de formatos se traen de `test_commercial_formats.py`. Todo es sintético.
"""

import json
import uuid

from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import select

from app.models import Food, FoodChange, FoodPackage

from tests.step_defs import test_commercial_formats as _formats
from tests.step_defs import test_mcp_food as _mcp
from tests.step_defs.test_mcp_food import P

for _module in (_mcp, _formats):
    globals().update(
        {
            k: v
            for k, v in vars(_module).items()
            if k.startswith("pytestbdd_") or k in ("chat", "off", "signing_key")
        }
    )

scenarios("formats_from_chat.feature")

BOLITAS = {
    "brand": "Súper Ficticio",
    "kcal_100g": 200,
    "protein_100g": 12,
    "fat_100g": 10,
    "carbs_100g": 15,
}
FIGURES = ("kcal_100g", "protein_100g", "fat_100g", "carbs_100g", "fiber_100g")


def _rid():
    return uuid.uuid4().hex


def _alta(chat, name, **body):
    resp = chat.web.post("/api/foods", json={"name": name, **BOLITAS, **body})
    assert resp.status_code == 201, resp.text
    chat.foods[name] = resp.json()
    return resp.json()


def _food(chat, name):
    """El alimento tal como lo ve la app ahora."""
    resp = chat.web.get(f"/api/foods/{chat.foods[name]['id']}")
    assert resp.status_code == 200, resp.text
    return resp.json()


def _correct(chat, food, **args):
    chat.call("correct_food", request_id=_rid(), food_id=chat.foods[food]["id"], **args)
    return chat.result


def _formats_of(chat, name):
    return _food(chat, name)["packages"]


def _package(grams, label, units=None, source=None, confirmed=None, reference=None, each=None):
    package = {"label": label, "net_quantity": grams, "net_unit": "g"}
    for key, value in (
        ("units", units),
        ("source", source),
        ("confirmed", confirmed),
        ("reference", reference),
        ("unit_grams", each),
    ):
        if value is not None:
            package[key] = value
    return package


def _log_grams(chat, name, grams):
    chat.log([{"food_id": chat.foods[name]["id"], "grams": grams}])
    chat.content()
    chat.entry_before = max(chat.entries(), key=lambda e: e.id)


# --- Given ------------------------------------------------------------------------


@given(P('my food "{name:Q}" with no format'))
def given_no_format(chat, name):
    _alta(chat, name)


@given(P('my food "{name:Q}" with no format, logged once as {grams:g} g'))
def given_no_format_logged(chat, name, grams):
    _alta(chat, name)
    _log_grams(chat, name, grams)


@given(P('my provisional food "{name:Q}" logged once as {grams:g} g'))
def given_provisional_logged(chat, name, grams):
    chat.call(
        "create_food",
        request_id=_rid(),
        name=name,
        source="https://ficticio.example/bolitas",
        source_kind="supermarket",
        **BOLITAS,
    )
    created = chat.content()
    assert created["provisional"] is True
    chat.foods[name] = {"id": created["id"]}
    chat.foods[name] = _food(chat, name)
    _log_grams(chat, name, grams)


@given(P('my food "{name:Q}" sold in a {first:g} g "{a:Q}" and a {second:g} g "{b:Q}"'))
def given_two_labelled(chat, name, first, a, second, b):
    _alta(chat, name, packages=[_package(first, a), _package(second, b)])


# --- When -------------------------------------------------------------------------


@when(
    P(
        'the chat adds to "{name:Q}" a {grams:g} g "{label:Q}" of {units:d} units from '
        '"{source:Q}", confirmed, read on "{reference:Q}"'
    )
)
def when_add_confirmed(chat, name, grams, label, units, source, reference):
    chat.before_food = _food(chat, name)
    _correct(
        chat,
        name,
        packages=[_package(grams, label, units, source, True, reference)],
    )


@when(P('the chat adds to "{name:Q}" a {grams:g} g "{label:Q}" of {units:d} units from "{source:Q}"'))
def when_add(chat, name, grams, label, units, source):
    chat.before_food = _food(chat, name)
    _correct(chat, name, packages=[_package(grams, label, units, source)])


@when(
    P(
        'the chat adds to "{name:Q}" a {grams:g} g "{label:Q}" of {units:d} units of '
        '{each:g} g each from "{source:Q}"'
    )
)
def when_add_declared(chat, name, grams, label, units, each, source):
    _correct(chat, name, packages=[_package(grams, label, units, source, each=each)])
    chat.content()


@when(P('the chat updates the {grams:g} g format of "{name:Q}" to {units:d} units'))
def when_update(chat, grams, name, units):
    chat.ids_before = [p["id"] for p in _formats_of(chat, name)]
    (target,) = [p for p in _formats_of(chat, name) if p["net_quantity"] == grams]
    _correct(chat, name, packages=[{"id": target["id"], "units": units}])
    chat.content()


@when(P('the chat corrects the name of "{name:Q}" to "{new:Q}"'))
def when_rename(chat, name, new):
    _correct(chat, name, name=new)
    chat.content()
    chat.foods[new] = chat.foods[name]


@when(P('the chat removes the {grams:g} g format of "{name:Q}"'))
def when_remove(chat, grams, name):
    (target,) = [p for p in _formats_of(chat, name) if p["net_quantity"] == grams]
    _correct(chat, name, remove_package_ids=[target["id"]])
    chat.content()


@when(P('the chat replaces the formats of "{name:Q}" with a {grams:g} g one from "{source:Q}"'))
def when_replace(chat, name, grams, source):
    _correct(
        chat,
        name,
        replace_packages=True,
        packages=[_package(grams, "bote", source=source)],
    )
    chat.content()


@when(P('the chat sends twice the same request adding a {grams:g} g "{label:Q}" to "{name:Q}"'))
def when_twice(chat, grams, label, name):
    args = {
        "request_id": _rid(),
        "food_id": chat.foods[name]["id"],
        "packages": [_package(grams, label, source="label")],
    }
    chat.call("correct_food", **args)
    first = chat.content()
    chat.call("correct_food", **args)
    assert chat.content() == first


@when(P('the chat adds to catalogue "{name:Q}" a {grams:g} g "{label:Q}" from "{source:Q}"'))
def when_add_catalogue(chat, name, grams, label, source):
    async def find(session):
        return await session.scalar(
            select(Food.id).where(Food.user_id.is_(None), Food.name == name)
        )

    chat.call(
        "correct_food",
        request_id=_rid(),
        food_id=chat.db(find),
        packages=[_package(grams, label, source=source)],
    )


@when(parsers.re(r'the chat sends to "(?P<name>[^"]+)" the format change (?P<change>\{.*\})$'))
def when_send_change(chat, name, change):
    args = json.loads(change)
    for package in args.get("packages", []):
        if package.get("id") == 0:
            package["id"] = _formats_of(chat, name)[0]["id"]
    if args.get("remove_package_ids") == [0]:
        args["remove_package_ids"] = [_formats_of(chat, name)[0]["id"]]
    _correct(chat, name, **args)


@when(P('the chat searches for "{name:Q}"'))
def when_search(chat, name):
    chat.call("search_foods", text=name)
    (chat.found,) = [f for f in chat.content()["foods"] if f["id"] == chat.foods[name]["id"]]


# --- Then -------------------------------------------------------------------------


@then(P("the correction shows no format before and a {grams:g} g format of {units:d} units after"))
def then_before_after(chat, grams, units):
    content = chat.content()
    assert content["before"]["packages"] == []
    (after,) = content["food"]["packages"]
    assert (after["net_quantity"], after["net_unit"], after["units"]) == (grams, "g", units)
    assert content["redone_entries"] is None


@then(P('"{name:Q}" keeps its id and its figures'))
def then_same_food(chat, name):
    now = _food(chat, name)
    assert now["id"] == chat.before_food["id"]
    for key in FIGURES:
        assert now[key] == chat.before_food[key], key
    assert now["needs_review"] == chat.before_food["needs_review"]
    assert now["source_kind"] == chat.before_food["source_kind"]

    async def count(session):
        return len(list(await session.scalars(select(Food.id).where(Food.user_id == chat.user_id))))

    assert chat.db(count) == 1


@then(P('"{name:Q}" has {n:d} format'))
def then_n_formats(chat, name, n):
    assert len(_formats_of(chat, name)) == n


@then(
    P(
        'the found format is {grams:g} g, {units:d} units, from "{source:Q}", confirmed, '
        'read on "{reference:Q}"'
    )
)
def then_found_format(chat, grams, units, source, reference):
    (fmt,) = chat.found["packages"]
    assert (fmt["net_quantity"], fmt["units"], fmt["source"], fmt["confirmed"]) == (
        grams,
        units,
        source,
        True,
    )
    assert fmt["reference"] == reference


@then(P("the found format averages {avg:g} g a unit and declares none"))
def then_found_average(chat, avg):
    (fmt,) = chat.found["packages"]
    assert fmt["avg_unit_grams"] == avg
    assert fmt["unit_grams"] is None


@then(P("the preview line is {grams:g} g by a declared unit of {each:g} g"))
def then_declared_unit(chat, grams, each):
    line = _formats._line(chat)
    assert line["grams"] == grams
    package = line["package"]
    assert package["by_units"] is True
    assert package["unit_grams"] == each
    assert package["unit_grams_declared"] is True


@then("no entry was redone")
def then_nothing_redone(chat):
    assert chat.content()["redone_entries"] is None


@then(P('"{name:Q}" is still provisional'))
def then_still_provisional(chat, name):
    assert _food(chat, name)["needs_review"] is True


@then(P('the entry of "{name:Q}" still has its figures'))
def then_entry_frozen(chat, name):
    (entry,) = [e for e in chat.entries() if e.food_id == chat.foods[name]["id"]]
    before = chat.entry_before
    assert (entry.grams, entry.kcal, entry.protein, entry.fat, entry.carbs) == (
        before.grams,
        before.kcal,
        before.protein,
        before.fat,
        before.carbs,
    )


def _shape(packages):
    return sorted((p["net_quantity"], p["units"]) for p in packages)


@then(P('"{name:Q}" has formats of {first:g} g with {units:d} units and {second:g} g'))
def then_formats_units_first(chat, name, first, units, second):
    assert _shape(_formats_of(chat, name)) == sorted([(first, units), (second, None)])


@then(P('"{name:Q}" has formats of {first:g} g and {second:g} g with {units:d} units'))
def then_formats_units_second(chat, name, first, second, units):
    assert _shape(_formats_of(chat, name)) == sorted([(first, None), (second, units)])


@then(P('"{name:Q}" has formats of {first:g} g and {second:g} g'))
def then_two_formats(chat, name, first, second):
    assert _shape(_formats_of(chat, name)) == sorted([(first, None), (second, None)])


@then(P('"{name:Q}" has formats of {grams:g} g'))
def then_one_format(chat, name, grams):
    assert _shape(_formats_of(chat, name)) == [(grams, None)]


@then(P('the format ids of "{name:Q}" did not change'))
def then_same_ids(chat, name):
    assert [p["id"] for p in _formats_of(chat, name)] == chat.ids_before


@then(P('the only format of "{name:Q}" is confirmed'))
def then_only_confirmed(chat, name):
    (fmt,) = _formats_of(chat, name)
    assert fmt["confirmed"] is True


def _changes(chat, name):
    async def read(session):
        return list(
            await session.scalars(
                select(FoodChange)
                .where(FoodChange.food_id == chat.foods[name]["id"])
                .order_by(FoodChange.id)
            )
        )

    return chat.db(read)


@then(P('"{name:Q}" has {n:d} change in its history'))
def then_n_changes(chat, name, n):
    corrections = [c for c in _changes(chat, name) if c.action != "create"]
    assert len(corrections) == n


@then(P('the last change of "{name:Q}" is a chat correction of its formats'))
def then_last_change(chat, name):
    change = _changes(chat, name)[-1]
    assert (change.action, change.channel) == ("correct", "chat")
    changes = json.loads(change.changes)
    before, after = changes["packages"]
    assert before == [] and after[0]["net_quantity"] == 360
    assert not set(changes) & set(FIGURES)
    assert change.mcp_operation_id is not None


@then(P('the call is refused mentioning "{text:Q}"'))
def then_refused(chat, text):
    assert text in chat.error()

    async def rows(session):
        return list(await session.scalars(select(FoodPackage.id)))

    chat.refused_packages = chat.db(rows)


