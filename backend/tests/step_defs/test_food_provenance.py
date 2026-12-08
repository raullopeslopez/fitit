"""Pasos de `food_provenance.feature`: de dónde salen las cifras y cómo se corrige (#412).

El chat, la app y la base son los de `test_mcp_food.py` (y los pasos de identidad
de `test_product_identity.py`): se importan sus pasos para que las features hablen
con las mismas palabras. Todo es sintético: ni un dato de nadie.
"""

import uuid
from datetime import date

from pytest_bdd import given, scenarios, then, when
from sqlalchemy import select

from app.models import Food, LogEntry
from app.naming import fold_exercise_name

from tests.step_defs import test_mcp_food as _mcp
from tests.step_defs import test_product_identity as _identity
from tests.step_defs.test_mcp_food import P, _food_id, now_iso, today

globals().update(
    {
        k: v
        for module in (_mcp, _identity)
        for k, v in vars(module).items()
        if k.startswith("pytestbdd_") or k in ("chat", "off", "signing_key")
    }
)

scenarios("food_provenance.feature")


def _none(text):
    """«nothing», «none» y «unknown» en un escenario son `null` en la respuesta."""
    return None if text in ("nothing", "none", "unknown") else text


def _app_read(chat, name):
    resp = chat.web.get(f"/api/foods/{_food_id(chat, name)}")
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- Given ----------------------------------------------------------------------


@given(P('a CIQUAL food "{name:Q}" with code "{code:Q}" and {kcal:g} kcal per 100 g'))
def given_ciqual(chat, name, code, kcal):
    async def add(session):
        session.add(
            Food(
                user_id=None,
                name=name,
                name_folded=fold_exercise_name(name),
                source="ciqual",
                source_ref=code,
                kcal_100g=kcal,
            )
        )

    chat.db(add)


@given(
    P(
        'a food of mine "{name:Q}" stored before provenance existed, from a chat with '
        'source "{source:Q}"'
    )
)
def given_legacy(chat, name, source):
    # Como la dejó la app antes de #412: ni base, ni fecha, ni clase de fuente.
    async def add(session):
        session.add(
            Food(
                user_id=chat.user_id,
                name=name,
                name_folded=fold_exercise_name(name),
                source="chat",
                source_note=source,
                kcal_100g=200,
            )
        )

    chat.db(add)


@given(
    P(
        'Open Food Facts knows "{ean:Q}" as the drink "{name:Q}" by "{brand:Q}" with '
        "{kcal:g} kcal per 100 ml"
    )
)
def given_off_drink(off, ean, name, brand, kcal):
    off["known"][ean] = {
        "status": 1,
        "product": {
            "product_name": name,
            "brands": brand,
            "nutrition_data_per": "100g",
            "quantity": "1 L",
            "categories_tags": ["en:beverages"],
            "nutriments": {"energy-kcal_100g": kcal},
        },
    }


@given(P('I logged {grams:g} g of "{name:Q}" in the app'))
@when(P('I log {grams:g} g of "{name:Q}" in the app again'))
def given_logged(chat, grams, name):
    resp = chat.web.post(
        "/api/food-log",
        json={"food_id": _food_id(chat, name), "grams": grams, "logged_at": now_iso()},
    )
    assert resp.status_code == 201, resp.text


# --- When -----------------------------------------------------------------------


@when(P('I read "{name:Q}" in the app'))
def when_read(chat, name):
    chat.app_food = _app_read(chat, name)


@when(P('I scan "{ean:Q}" in the app, which asks Open Food Facts'))
def when_app_scan_off(chat, off, ean):
    # El escáner recibe a quién preguntar por dependencia; aquí, el OFF falso.
    from app import openfoodfacts
    from app.main import app
    from app.routers.foods import get_barcode_lookup

    app.dependency_overrides[get_barcode_lookup] = lambda: openfoodfacts.fetch
    try:
        resp = chat.web.get(f"/api/foods/barcode/{ean}")
    finally:
        app.dependency_overrides.pop(get_barcode_lookup, None)
    assert resp.status_code == 200, resp.text
    chat.result = {"scan": resp.json()}


@when(P('the chat previews {grams:g} g of "{name:Q}"'))
def when_preview(chat, grams, name):
    chat.call("preview_food", items=[{"food_id": _food_id(chat, name), "grams": grams}])


@when(
    P(
        'the chat corrects "{name:Q}" to the variant "{variant:Q}", state "{state:Q}", '
        'made by "{maker:Q}", sold at "{retailer:Q}"'
    )
)
def when_chat_identity(chat, name, variant, state, maker, retailer):
    chat.call(
        "correct_food",
        request_id=uuid.uuid4().hex,
        food_id=_food_id(chat, name),
        variant=variant,
        state=state,
        manufacturer=maker,
        retailer=retailer,
    )
    chat.content()


@when(P('I rename "{old:Q}" to "{new:Q}" in the app'))
def when_app_rename(chat, old, new):
    food_id = chat.foods[old]["id"]
    chat.app_response = chat.web.patch(f"/api/foods/{food_id}", json={"name": new})


@when(P('the chat renames "{old:Q}" to "{new:Q}" expecting a refusal'))
def when_chat_rename_refused(chat, old, new):
    chat.call(
        "correct_food", request_id=uuid.uuid4().hex, food_id=chat.foods[old]["id"], name=new
    )


@when(
    P(
        'I create "{name:Q}" in the app with {protein:g} g protein, {fat:g} g fat and '
        "{carbs:g} g carbs per 100 g"
    )
)
def when_app_create_macros(chat, name, protein, fat, carbs):
    chat.app_response = chat.web.post(
        "/api/foods",
        json={"name": name, "protein_100g": protein, "fat_100g": fat, "carbs_100g": carbs},
    )


@when(
    P(
        'I create "{name:Q}" in the app with {kcal:g} kcal, {protein:g} g protein, {fat:g} g fat '
        "and {carbs:g} g carbs per 100 g"
    )
)
def when_app_create_full(chat, name, kcal, protein, fat, carbs):
    chat.app_response = chat.web.post(
        "/api/foods",
        json={
            "name": name,
            "kcal_100g": kcal,
            "protein_100g": protein,
            "fat_100g": fat,
            "carbs_100g": carbs,
        },
    )


@when(
    P(
        'I correct "{name:Q}" in the app to {protein:g} g protein, {fat:g} g fat and '
        "{carbs:g} g carbs per 100 g"
    )
)
def when_app_correct_macros(chat, name, protein, fat, carbs):
    chat.app_response = chat.web.patch(
        f"/api/foods/{_food_id(chat, name)}",
        json={"protein_100g": protein, "fat_100g": fat, "carbs_100g": carbs},
    )


@when(P('I set the kcal of "{name:Q}" to {kcal:g} in the app'))
def when_set_kcal(chat, name, kcal):
    resp = chat.web.patch(f"/api/foods/{_food_id(chat, name)}", json={"kcal_100g": kcal})
    assert resp.status_code == 200, resp.text


@when(P('I set the kcal of "{name:Q}" to {kcal:g} in the app expecting a refusal'))
def when_set_kcal_refused(chat, name, kcal):
    chat.app_response = chat.web.patch(
        f"/api/foods/{_food_id(chat, name)}", json={"kcal_100g": kcal}
    )


# --- Then -----------------------------------------------------------------------


@then(P('its figures come from "{origin:Q}", referenced as "{ref:Q}", per "{basis:Q}"'))
def then_origin(chat, origin, ref, basis):
    prov = chat.app_food["provenance"]
    assert (prov["origin"], prov["reference"], prov["basis"]) == (
        _none(origin),
        _none(ref),
        _none(basis),
    )


@then(P('its source note is still "{note:Q}", with no kind of source'))
def then_note_kept(chat, note):
    assert (chat.app_food["source_note"], chat.app_food["source_kind"]) == (note, None)


@then(P('its review state is "{review:Q}" and it is official'))
def then_official(chat, review):
    prov = chat.app_food["provenance"]
    assert (prov["review"], prov["official"]) == (review, True)


@then(P('its review state is "{review:Q}" and it is not official'))
def then_not_official(chat, review):
    prov = chat.app_food["provenance"]
    assert (prov["review"], prov["official"]) == (review, False)


@then(P('its review state is "{review:Q}" by "{who:Q}" today and it is not official'))
def then_verified(chat, review, who):
    prov = chat.app_food["provenance"]
    assert (prov["review"], prov["verified_by"], prov["official"]) == (review, who, False)
    assert prov["verified_on"] is not None
    # «Hoy» en UTC o en Madrid: la fecha es del momento, no del día alimentario.
    assert abs((date.fromisoformat(prov["verified_on"]) - today()).days) <= 1


@then(P('its review state is "{review:Q}" with no date and it is not official'))
def then_no_date(chat, review):
    prov = chat.app_food["provenance"]
    assert (prov["review"], prov["verified_on"], prov["verified_by"], prov["official"]) == (
        review,
        None,
        None,
        False,
    )


def _chat_found(chat, name):
    (found,) = [f for f in chat.content()["foods"] if f["name"] == name]
    return found["provenance"]


@then(P('the chat finds "{name:Q}" from "{origin:Q}", review "{review:Q}", official'))
def then_chat_official(chat, name, origin, review):
    prov = _chat_found(chat, name)
    assert (prov["origin"], prov["review"], prov["official"]) == (origin, review, True)


@then(P('the chat finds "{name:Q}" from "{origin:Q}", review "{review:Q}", not official'))
def then_chat_not_official(chat, name, origin, review):
    prov = _chat_found(chat, name)
    assert (prov["origin"], prov["review"], prov["official"]) == (origin, review, False)


@then(
    P(
        'the proposal comes from "{origin:Q}", referenced as "{ref:Q}", per "{basis:Q}", '
        "not official"
    )
)
def then_chat_proposal(chat, origin, ref, basis):
    prov = chat.content()["provenance"]
    assert (prov["origin"], prov["reference"], prov["basis"], prov["official"]) == (
        origin,
        ref,
        basis,
        False,
    )


@then(P('the app\'s proposal comes from "{origin:Q}", per "{basis:Q}", not official'))
def then_app_proposal(chat, origin, basis):
    prov = chat.result["scan"]["provenance"]
    assert (prov["origin"], prov["basis"], prov["official"]) == (origin, basis, False)


@then(
    P(
        'the preview line for "{name:Q}" comes from "{origin:Q}", review "{review:Q}", '
        "not official"
    )
)
def then_preview_provenance(chat, name, origin, review):
    (line,) = chat.content()["lines"]
    assert line["food"] == name
    prov = line["provenance"]
    assert (prov["origin"], prov["review"], prov["official"]) == (origin, review, False)


@then(P('the app says "{name:Q}" is sold at "{retailer:Q}", as written in the food'))
def then_app_retailer(chat, name, retailer):
    identity = _app_read(chat, name)["identity"]
    assert (identity["retailer"], identity["retailer_source"]) == (retailer, "declared")


@then(P('the app says that product is already "{name:Q}"'))
def then_app_same_product(chat, name):
    resp = chat.app_response
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"]["food"]["id"] == chat.foods[name]["id"]


@then(P('the chat is told "{name:Q}" already exists, with its food id'))
def then_chat_same_product(chat, name):
    error = chat.error()
    assert f'"{name}"' in error and str(chat.foods[name]["id"]) in error


@then("the app accepts the correction")
def then_app_accepts(chat):
    assert chat.app_response.status_code == 200, chat.app_response.text


@then("the app refuses figures that add up to more than 100 g")
def then_app_impossible(chat):
    resp = chat.app_response
    assert resp.status_code == 422, resp.text
    assert "100 g" in resp.text


@then("the chat is told the figures add up to more than 100 g")
def then_chat_impossible(chat):
    assert "100 g" in chat.error()


@then(P('in the app "{name:Q}" has no fibre figure, not zero'))
def then_no_fibre(chat, name):
    assert chat.app_response.status_code == 200, chat.app_response.text
    assert _app_read(chat, name)["fiber_100g"] is None


@then(P("the app accepts it, saying {kcal:g} kcal do not match the macros"))
def then_app_mismatch(chat, kcal):
    resp = chat.app_response
    assert resp.status_code == 201, resp.text
    assert resp.json()["mismatch"]["declared"] == kcal


@then(P('the diary has "{name:Q}" at {first:g} kcal and at {second:g} kcal'))
def then_diary_two(chat, name, first, second):
    async def read(session):
        rows = await session.scalars(
            select(LogEntry)
            .where(LogEntry.user_id == chat.user_id, LogEntry.food_name_snapshot == name)
            .order_by(LogEntry.id)
        )
        return [e.kcal for e in rows]

    assert chat.db(read) == [first, second]


def _history(chat, name):
    resp = chat.web.get(f"/api/foods/{_food_id(chat, name)}/changes")
    assert resp.status_code == 200, resp.text
    return resp.json()


@then(P('the history of "{name:Q}" has {count:d} changes'))
def then_history_count(chat, name, count):
    chat.history = _history(chat, name)
    assert len(chat.history) == count


def _kcal(change, old, new):
    before, after = change["changes"]["kcal_100g"]
    assert (before, after) == (_none(old) and float(old), float(new))


@then(P('change {n:d} is a "{action:Q}" from the "{channel:Q}" with kcal from {old} to {new:g}'))
def then_change_create(chat, n, action, channel, old, new):
    change = chat.history[n - 1]
    assert (change["action"], change["channel"]) == (action, channel)
    assert change["at"]
    _kcal(change, old, new)


@then(P('change {n:d} is a "{action:Q}" from the "{channel:Q}" that took it out of review'))
def then_change_confirm(chat, n, action, channel):
    change = chat.history[n - 1]
    assert (change["action"], change["channel"]) == (action, channel)
    assert change["changes"]["needs_review"] == [True, False]


@then(
    P(
        'change {n:d} is a "{action:Q}" from the "{channel:Q}" with kcal from {old:g} to '
        '{new:g}, source "{source:Q}"'
    )
)
def then_change_correct(chat, n, action, channel, old, new, source):
    change = chat.history[n - 1]
    assert (change["action"], change["channel"]) == (action, channel)
    _kcal(change, str(old), new)
    assert change["source_note"] == _none(source)


@then("the app refuses to correct the shared catalogue")
def then_catalogue_refused(chat):
    assert chat.app_response.status_code == 403, chat.app_response.text
