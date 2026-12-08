"""Pasos de `product_identity.feature`: qué producto es un alimento (#409).

El chat, la app y la base son los de `test_mcp_food.py`: sus fixtures y los
pasos que ya dicen lo mismo se importan de allí, para que las dos features
hablen con las mismas palabras. Todo es sintético: ni un dato de nadie.
"""

import uuid

from pytest_bdd import given, scenarios, then, when

from app.models import Food
from app.naming import fold_exercise_name

from tests.step_defs import test_mcp_food as _mcp
from tests.step_defs.test_mcp_food import P

# Los pasos de `mcp_food.feature` también valen aquí: pytest-bdd los registra
# como fixtures del módulo que los define, así que se traen todos de una vez,
# con las fixtures del chat, de la base y de Open Food Facts.
globals().update(
    {
        k: v
        for k, v in vars(_mcp).items()
        if k.startswith("pytestbdd_") or k in ("chat", "off", "signing_key")
    }
)

scenarios("product_identity.feature")


def _catalogue(chat, name, brand=None, *, barcode=None, variant=None, state=None, kcal=46):
    async def add(session):
        food = Food(
            user_id=None,
            name=name,
            name_folded=fold_exercise_name(name),
            brand=brand,
            brand_folded=fold_exercise_name(brand) if brand else None,
            barcode=barcode,
            variant=variant,
            state=state,
            source="off",
            source_ref=barcode or f"ref-{uuid.uuid4().hex[:12]}",
            kcal_100g=kcal,
            protein_100g=4,
        )
        session.add(food)
        await session.flush()
        return food.id

    food_id = chat.db(add)
    chat.foods[name] = {"id": food_id}
    return food_id


def _mine(chat, name, **fields):
    resp = chat.web.post("/api/foods", json={"name": name, "kcal_100g": 60, **fields})
    assert resp.status_code == 201, resp.text
    chat.foods[name] = resp.json()
    chat.new_food_id = resp.json()["id"]
    return resp.json()


# --- Given ----------------------------------------------------------------------


@given(P('catalogue products "{name:Q}" from "{first:Q}" and from "{second:Q}"'))
def given_products(chat, name, first, second):
    _catalogue(chat, name, first)
    _catalogue(chat, name, second)


@given(P('a catalogue product "{name:Q}" from "{brand:Q}"'))
def given_product(chat, name, brand):
    _catalogue(chat, name, brand)


@given(P('a catalogue product "{name:Q}" from "{brand:Q}" with barcode "{ean:Q}"'))
def given_product_barcode(chat, name, brand, ean):
    _catalogue(chat, name, brand, barcode=ean)


@given(P('a catalogue product "{name:Q}" from "{brand:Q}" in state "{state:Q}"'))
def given_product_state(chat, name, brand, state):
    _catalogue(chat, name, brand, state=state)


@given(
    P(
        'catalogue products "{name:Q}" from "{brand:Q}" in the variants "{a:Q}" and "{b:Q}", '
        "with the same figures"
    )
)
def given_variants(chat, name, brand, a, b):
    _catalogue(chat, name, brand, barcode="8480000000011", variant=a)
    _catalogue(chat, name, brand, barcode="8480000000028", variant=b)


@given(
    P(
        'the catalogue has "{name:Q}" from "{brand:Q}" twice, under two barcodes, '
        "with the same figures"
    )
)
def given_twice(chat, name, brand):
    _catalogue(chat, name, brand, barcode="8480000000011")
    _catalogue(chat, name, brand, barcode="8480000000028")


@given(P('a food of mine "{name:Q}" from "{brand:Q}" sold at "{retailer:Q}"'))
def given_mine_retailer(chat, name, brand, retailer):
    _mine(chat, name, brand=brand, retailer=retailer)


@given(P('a food of mine "{name:Q}" from "{brand:Q}" in the variant "{variant:Q}"'))
def given_mine_variant(chat, name, brand, variant):
    _mine(chat, name, brand=brand, variant=variant)


@given(P('a food of mine "{name:Q}" that I usually log as {grams:g} g'))
def given_mine_habit(chat, name, grams):
    _mine(chat, name)
    for _ in range(2):
        resp = chat.web.post(
            "/api/food-log", json={"food_id": chat.foods[name]["id"], "grams": grams}
        )
        assert resp.status_code == 201, resp.text


# --- When -----------------------------------------------------------------------


@when(P('I search the app for "{text:Q}"'))
def when_app_search(chat, text):
    resp = chat.web.get("/api/foods", params={"q": text})
    assert resp.status_code == 200, resp.text
    chat.result = {"app": resp.json()}


@when(P('I create "{name:Q}" in the app with barcode "{ean:Q}"'))
def when_app_create_barcode(chat, name, ean):
    chat.result = {"response": chat.web.post("/api/foods", json={"name": name, "barcode": ean})}


@when(P('I create "{name:Q}" in the app from "{brand:Q}" in the variant "{variant:Q}"'))
def when_app_create_variant(chat, name, brand, variant):
    chat.result = {
        "response": chat.web.post(
            "/api/foods",
            json={"name": name, "brand": brand, "variant": variant, "kcal_100g": 60},
        )
    }


@when(P('I scan "{ean:Q}" in the app'))
def when_app_scan(chat, off, ean):
    resp = chat.web.get(f"/api/foods/barcode/{ean}")
    assert resp.status_code == 200, resp.text
    chat.result = {"scan": resp.json()}


@when(
    P(
        'I create "{name:Q}" in the app from "{brand:Q}", made by "{maker:Q}", '
        'variant "{variant:Q}", state "{state:Q}"'
    )
)
def when_app_create_identity(chat, name, brand, maker, variant, state):
    _mine(chat, name, brand=brand, manufacturer=maker, variant=variant, state=state)


@when(
    P(
        'the chat creates "{name:Q}" from "{brand:Q}" in the variant "{variant:Q}" with '
        '{kcal:g} kcal per 100 g from "{source:Q}", confirmed by me'
    )
)
def when_create_variant(chat, name, brand, variant, kcal, source):
    chat.call(
        "create_food",
        request_id=uuid.uuid4().hex,
        name=name,
        brand=brand,
        variant=variant,
        kcal_100g=kcal,
        source=source,
        source_kind="label",
        user_confirmed=True,
    )


# --- Then -----------------------------------------------------------------------


@then(P('the app finds only "{name:Q}" from "{brand:Q}"'))
def then_app_only(chat, name, brand):
    assert [(f["name"], f["brand"]) for f in chat.result["app"]] == [(name, brand)]


@then(P('the app says "{name:Q}" is sold at "{retailer:Q}", as written'))
def then_app_retailer(chat, name, retailer):
    (found,) = [f for f in chat.result["app"] if f["name"] == name]
    assert found["identity"]["retailer"] == retailer
    assert found["identity"]["retailer_source"] == "declared"


def _found(chat):
    return chat.content()["foods"]


@then(P('the "{brand:Q}" one is sold at "{retailer:Q}", known by its brand'))
def then_retailer_by_brand(chat, brand, retailer):
    (found,) = [f for f in _found(chat) if f["brand"] == brand]
    assert found["identity"]["retailer"] == retailer
    assert found["identity"]["retailer_source"] == "brand"


@then(P('the "{brand:Q}" one is sold at no supermarket in particular'))
def then_no_retailer(chat, brand):
    (found,) = [f for f in _found(chat) if f["brand"] == brand]
    assert found["identity"]["retailer"] is None


@then(P('it finds only the "{brand:Q}" one, matched by its barcode'))
def then_by_barcode(chat, brand):
    foods = _found(chat)
    assert [f["brand"] for f in foods] == [brand]
    assert foods[0]["match"] == "barcode"


@then(P('"{name:Q}" matched by its name'))
def then_match_name(chat, name):
    (found,) = [f for f in _found(chat) if f["name"] == name]
    assert found["match"] == "name"


@then(P('"{name:Q}" matched only partly'))
def then_match_partial(chat, name):
    (found,) = [f for f in _found(chat) if f["name"] == name]
    assert found["match"] == "partial"


@then(P('it finds {count:d} foods, the variants "{a:Q}" and "{b:Q}"'))
def then_variants(chat, count, a, b):
    foods = _found(chat)
    assert len(foods) == count
    assert {f["identity"]["variant"] for f in foods} == {a, b}


@then(P('the app says that barcode is already "{name:Q}"'))
def then_app_barcode_taken(chat, name):
    resp = chat.result["response"]
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"]["food"]["name"] == name


@then(P('the barcode was resolved from "{resolution:Q}"'))
def then_resolution(chat, resolution):
    assert chat.content()["resolution"] == resolution


@then(P('the scanner gives "{name:Q}", resolved from "{resolution:Q}"'))
def then_scanner(chat, name, resolution):
    scan = chat.result["scan"]
    assert scan["food"]["name"] == name
    assert scan["resolution"] == resolution


@then(P('nothing is logged and "{text:Q}" comes back as ambiguous'))
def then_nothing_ambiguous(chat, text):
    assert chat.entries() == []
    (line,) = [u for u in chat.content()["unresolved"] if u["text"] == text]
    assert line["status"] == "ambiguous"


def _candidates(chat):
    (line,) = chat.content()["unresolved"]
    return {c["name"]: c["identity"]["state"] for c in line["candidates"]}


@then(
    P(
        'its candidates are "{a:Q}" in state "{sa:Q}" and "{b:Q}" in state "{sb:Q}"'
    )
)
def then_two_candidates(chat, a, sa, b, sb):
    assert _candidates(chat) == {a: sa, b: sb}


@then(P('its candidates are "{a:Q}" in state "{sa:Q}"'))
def then_one_candidate(chat, a, sa):
    assert _candidates(chat) == {a: sa}


@then(
    P(
        'the app says "{name:Q}" is a product made by "{maker:Q}", variant "{variant:Q}", '
        'in state "{state:Q}" as written'
    )
)
def then_app_identity(chat, name, maker, variant, state):
    resp = chat.web.get(f"/api/foods/{chat.foods[name]['id']}")
    identity = resp.json()["identity"]
    assert identity["kind"] == "product"
    assert identity["manufacturer"] == maker
    assert identity["variant"] == variant
    assert (identity["state"], identity["state_source"]) == (state, "declared")


@then(P('the app says I already have "{name:Q}", with its id'))
def then_app_same_product(chat, name):
    resp = chat.result["response"]
    assert resp.status_code == 409, resp.text
    detail = resp.json()["detail"]
    existing = chat.foods[name]["id"]
    assert detail["food"]["id"] == existing
    assert detail["food"]["name"] == name
    assert f"«{name}»" in detail["message"] and str(existing) in detail["message"]


@then("the app creates it")
def then_app_created(chat):
    resp = chat.result["response"]
    assert resp.status_code == 201, resp.text


@then(P('I have {count:d} food called "{name:Q}"'))
@then(P('I have {count:d} foods called "{name:Q}"'))
def then_mine_called(chat, count, name):
    resp = chat.web.get("/api/foods", params={"q": ""})
    assert resp.status_code == 200, resp.text
    assert sum(f["name"] == name for f in resp.json()) == count
