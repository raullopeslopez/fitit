"""Pasos de `commercial_formats.feature`: formatos comerciales (#413).

El chat, la app y la base son los de `test_mcp_food.py`, y sus pasos se traen de
allí como hace `test_product_identity.py`. Los formatos se dan de alta por la app
(`POST /api/foods`), la única puerta. Todo es sintético.
"""

import uuid

from pytest_bdd import given, scenarios, then, when
from sqlalchemy import func, select

from app.models import Food, FoodPackage, LogEntry, McpOperation, Portion

from tests.step_defs import test_mcp_food as _mcp
from tests.step_defs.test_mcp_food import P

globals().update(
    {
        k: v
        for k, v in vars(_mcp).items()
        if k.startswith("pytestbdd_") or k in ("chat", "off", "signing_key")
    }
)

scenarios("commercial_formats.feature")

GARBANZOS = {
    "brand": "Súper Ficticio",
    "kcal_100g": 120,
    "protein_100g": 7,
    "fat_100g": 2,
    "carbs_100g": 16,
    "fiber_100g": None,
}


def _alta(chat, name, **body):
    resp = chat.web.post("/api/foods", json={"name": name, **GARBANZOS, **body})
    assert resp.status_code == 201, resp.text
    chat.foods[name] = resp.json()
    return resp.json()


def _counts(chat):
    async def read(session):
        return tuple(
            [
                await session.scalar(select(func.count()).select_from(model))
                for model in (Food, FoodPackage, Portion, LogEntry, McpOperation)
            ]
        )

    return chat.db(read)


# --- Given ------------------------------------------------------------------------


@given(P('my food "{name:Q}" sold in a {grams:g} g package according to "{source:Q}"'))
def given_package(chat, name, grams, source):
    _alta(chat, name, packages=[{"net_quantity": grams, "net_unit": "g", "source": source}])


@given(P('my food "{name:Q}" with only its package of {grams:g} g'))
def given_legacy_package(chat, name, grams):
    _alta(chat, name, package_grams=grams)


@given(P('my food "{name:Q}" sold in a pack of {units:d} units, {grams:g} g, according to "{source:Q}"'))
def given_pack(chat, name, units, grams, source):
    _alta(
        chat,
        name,
        packages=[{"net_quantity": grams, "net_unit": "g", "units": units, "source": source}],
    )


@given(
    P(
        'my food "{name:Q}" sold in a jar of {net:g} g, {drained:g} g drained, '
        "with figures per {basis} product"
    )
)
def given_jar(chat, name, net, drained, basis):
    _alta(
        chat,
        name,
        package_basis=None if basis == "unknown" else basis,
        packages=[
            {"label": "bote", "net_quantity": net, "net_unit": "g", "drained_grams": drained,
             "source": "label"}
        ],
    )


@given(P('my food "{name:Q}" sold in a {ml:g} ml can according to "{source:Q}"'))
def given_can(chat, name, ml, source):
    _alta(chat, name, packages=[{"label": "lata", "net_quantity": ml, "net_unit": "ml",
                                 "source": source}])


@given(P('my food "{name:Q}" sold in packages of {first:g} g and {second:g} g'))
def given_two_formats(chat, name, first, second):
    _alta(
        chat,
        name,
        packages=[
            {"net_quantity": first, "net_unit": "g"},
            {"net_quantity": second, "net_unit": "g"},
        ],
    )


# --- When ---------------------------------------------------------------------------


@when(P('the chat previews {count:g} "{measure:Q}" of "{name:Q}"'))
def when_preview_package(chat, count, measure, name):
    chat.before = _counts(chat)
    item = {"food_id": chat.foods[name]["id"], "measure": measure, "count": count}
    chat.previewed_item = item
    chat.call("preview_food", items=[item])
    chat.preview = chat.content()


@when(P('the chat previews {pieces:g} pieces of "{name:Q}"'))
def when_preview_pieces(chat, pieces, name):
    item = {"food_id": chat.foods[name]["id"], "pieces": pieces}
    chat.previewed_item = item
    chat.call("preview_food", items=[item])
    chat.preview = chat.content()


@when("the chat logs the previewed line")
def when_log_previewed(chat):
    chat.log([chat.previewed_item])
    chat.logged = chat.content()


@when(P('the chat logs {count:g} "{measure:Q}" of "{name:Q}" in its {grams:g} g package'))
def when_log_chosen_package(chat, count, measure, name, grams):
    (pending,) = chat.preview["unresolved"]
    (chosen,) = [p for p in pending["packages"] if p["net_quantity"] == grams]
    item = {
        "food_id": chat.foods[name]["id"],
        "measure": measure,
        "count": count,
        "package_id": chosen["id"],
    }
    chat.log([item])


@when(
    P(
        'the chat creates "{name:Q}" from the label, {net:g} g with {drained:g} g drained '
        "in {units:d} units, figures per {basis}"
    )
)
def when_create_from_label(chat, name, net, drained, units, basis):
    chat.call(
        "create_food",
        request_id=uuid.uuid4().hex,
        name=name,
        kcal_100g=200,
        protein_100g=24,
        fat_100g=11,
        carbs_100g=1,
        source="product label",
        source_kind="label",
        user_confirmed=True,
        package_grams=net,
        drained_grams=drained,
        package_units=units,
        package_basis=basis,
    )
    chat.new_food_id = chat.content()["id"]


# --- Then ---------------------------------------------------------------------------


def _line(chat):
    assert chat.preview["unresolved"] == [], chat.preview["unresolved"]
    (line,) = chat.preview["lines"]
    return line


def _certainty(text):
    return {"not estimated": False, "certainty unknown": None}[text]


@then(
    P(
        "the preview line is {grams:g} g from a {per:g} g package, {basis}, "
        'from "{source:Q}", {certainty}'
    )
)
def then_line_from_package(chat, grams, per, basis, source, certainty):
    _check_line(chat, grams, per, basis, source, certainty)


@then(P("the preview line is {grams:g} g from a {per:g} g package, {basis}, from nobody, {certainty}"))
def then_line_from_unsourced_package(chat, grams, per, basis, certainty):
    _check_line(chat, grams, per, basis, None, certainty)


def _check_line(chat, grams, per, basis, source, certainty):
    line = _line(chat)
    assert line["grams"] == grams
    assert line["quantity_source"] == "package"
    assert line["quantity_estimated"] is _certainty(certainty)
    assert line["estimated"] is False
    package = line["package"]
    assert package["grams_per_package"] == per
    assert package["basis"] == basis
    assert package["format"]["source"] == source
    assert line["kept_measure"] is None


@then("the preview wrote nothing")
def then_preview_wrote_nothing(chat):
    assert _counts(chat) == chat.before


@then(P("the last entry is {grams:g} g with its quantity from the package, {certainty}"))
def then_last_entry_package(chat, grams, certainty):
    entry = max(chat.entries(), key=lambda e: e.id)
    assert entry.grams == grams
    assert entry.quantity_source == "package"
    assert entry.quantity_estimated is _certainty(certainty)
    assert entry.entry_source != "estimated"


@then("the logged line is the previewed line")
def then_logged_is_previewed(chat):
    (logged,) = chat.logged["logged"]
    line = _line(chat)
    for key in ("food_id", "grams", "kcal", "protein", "fat", "carbs", "quantity_source",
                "quantity_estimated", "package"):
        assert logged[key] == line[key], key


@then(P('no measure of mine was kept for "{name:Q}"'))
def then_no_measure_kept(chat, name):
    async def read(session):
        return await session.scalar(
            select(func.count()).select_from(Portion).where(Portion.user_id == chat.user_id)
        )

    assert chat.db(read) == 0


@then(P('"{name:Q}" comes back pending because "{reason:Q}"'))
def then_pending(chat, name, reason):
    content = chat.content()
    assert content.get("lines", []) == [] and content.get("logged", []) == []
    (pending,) = content["unresolved"]
    assert (pending["text"], pending["status"], pending["reason"]) == (
        name,
        "pending_package",
        reason,
    )
    assert pending["hint"]


@then(
    P(
        '"{name:Q}" comes back pending because "{reason:Q}" with packages of '
        "{first:g} g and {second:g} g"
    )
)
def then_pending_with(chat, name, reason, first, second):
    then_pending(chat, name, reason)
    (pending,) = chat.content()["unresolved"]
    assert [(p["net_quantity"], p["grams_per_package"]) for p in pending["packages"]] == [
        (first, first),
        (second, second),
    ]
    assert all(p["id"] for p in pending["packages"])


@then(
    P(
        'the found "{name:Q}" is sold in a {net:g} g package, {drained:g} g drained, '
        "figures per {basis}"
    )
)
def then_found_formats(chat, name, net, drained, basis):
    (found,) = [f for f in chat.content()["foods"] if f["name"] == name]
    assert found["package_basis"] == basis
    (fmt,) = found["packages"]
    assert (fmt["net_quantity"], fmt["net_unit"], fmt["drained_grams"]) == (net, "g", drained)


@then(
    P(
        'in the app "{name:Q}" has a {net:g} g package, {drained:g} g drained, {units}, '
        'from "{source:Q}", {confirmed}'
    )
)
def then_app_formats(chat, name, net, drained, units, source, confirmed):
    food = chat.web.get(f"/api/foods/{chat.new_food_id}").json()
    assert food["name"] == name
    (fmt,) = food["packages"]
    assert (fmt["net_quantity"], fmt["net_unit"], fmt["drained_grams"]) == (net, "g", drained)
    assert fmt["units"] == (None if units == "no units" else int(units.split()[0]))
    assert fmt["source"] == source
    assert fmt["confirmed"] is {"confirmed": True, "not confirmed": None}[confirmed]
    assert food["package_grams"] == net
