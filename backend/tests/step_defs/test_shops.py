"""Pasos de `shops.feature`: dónde compras (docs/super-cercanos.md)."""

from datetime import UTC, date, datetime, timedelta

from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../features/shops.feature")


def _lista(texto):
    return [t for t in texto.split(",")] if texto else []


def _perfil(client):
    resp = client.get("/targets")
    assert resp.status_code == 200, resp.text
    return resp.json()


@given(parsers.parse('I shop at "{shops}"'))
@when(parsers.parse('I say I shop at "{shops}"'))
def when_shops(client, shops):
    resp = client.patch("/targets", json={"shops": _lista(shops)})
    assert resp.status_code == 200, resp.text


@when("I say I shop nowhere in particular")
def when_no_shops(client):
    resp = client.patch("/targets", json={"shops": []})
    assert resp.status_code == 200, resp.text


@when("I change my height")
def when_height(client):
    assert client.patch("/targets", json={"height_cm": 180}).status_code == 200


@when("I say not now")
def when_not_now(client):
    resp = client.patch("/targets", json={"shops_asked": True})
    assert resp.status_code == 200, resp.text


@then("Fitit asks me where I shop")
def then_asks(client):
    assert _perfil(client)["ask_shops"] is True


@then("Fitit does not ask me where I shop")
def then_does_not_ask(client):
    assert _perfil(client)["ask_shops"] is False


@then(parsers.parse('my shops are "{shops}"'))
def then_shops(client, shops):
    assert _perfil(client)["shops"] == [s.strip() for s in shops.split(",")]


@then("I have no shops")
def then_none(client):
    assert _perfil(client)["shops"] == []


@then("Fitit knows them because I said so")
def then_said(client):
    assert _perfil(client)["shops_from_diary"] is False


@then("Fitit knows them from my diary")
def then_from_diary(client):
    assert _perfil(client)["shops_from_diary"] is True


def _food(client, name, brand=None):
    resp = client.post("/foods", json={"name": name, "brand": brand, "kcal_100g": 100, "protein_100g": 10})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


@given(parsers.parse('I have logged a "{brand}" product on {days:d} different days'))
def given_logged(client, brand, days):
    food_id = _food(client, "Queso batido", brand)
    ahora = datetime.now(UTC).replace(hour=12)
    for d in range(1, days + 1):
        # Dos veces el mismo día cuentan como un día.
        for hora in (0, 6):
            resp = client.post(
                "/food-log",
                json={
                    "food_id": food_id,
                    "grams": 100,
                    "meal_slot": "comida",
                    "logged_at": (ahora - timedelta(days=d, hours=-hora)).isoformat(),
                },
            )
            assert resp.status_code == 201, resp.text


@given(
    parsers.parse(
        'a planned week with "{plain}" without a brand, "{one}" from "{brand_one}" and "{two}" from "{brand_two}"'
    )
)
def given_week(client, plain, one, brand_one, two, brand_two):
    ids = [_food(client, plain), _food(client, one, brand_one), _food(client, two, brand_two)]
    for i in range(12):
        resp = client.post(
            "/dishes",
            json={
                "name": f"Plato {i}",
                "servings": 1,
                "ingredients": [{"food_id": f, "grams": 100} for f in ids],
            },
        )
        assert resp.status_code == 201, resp.text
    resp = client.post("/plans", json={"week_start": _lunes().isoformat()})
    assert resp.status_code == 201, resp.text


def _lunes():
    hoy = date.today()
    return hoy - timedelta(days=hoy.weekday())


@when("I ask for what to buy that week", target_fixture="compra")
def when_list(client):
    resp = client.get(f"/plans/{_lunes().isoformat()}/shopping")
    assert resp.status_code == 200, resp.text
    return {i["name"]: i["shop"] for a in resp.json()["aisles"] for i in a["items"]}


@then(parsers.parse('"{name}" is bought at "{shop}"'))
def then_bought(compra, name, shop):
    assert compra[name] == shop


@then("nothing on the list says where to buy it")
def then_nowhere(compra):
    assert compra and set(compra.values()) == {None}
