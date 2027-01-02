"""Pasos de `favorites.feature` (#561). Con autenticación de verdad, para que
«el favorito de otro no se ve» se pruebe con dos cuentas."""

import asyncio
from datetime import UTC, date, datetime, timedelta

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import select

from app import food_search
from app.mcp_food import find_foods
from app.models import Food, User
from app.naming import fold_exercise_name as fold

scenarios("../features/favorites.feature")


class Mundo:
    def __init__(self, client, sessionmaker):
        self.client = client
        self.sessionmaker = sessionmaker
        self.foods: dict[str, int] = {}
        self.eans: dict[str, str] = {}
        self.dishes: dict[str, int] = {}
        self.yo = self.registrar("yo")
        self.otro = self.registrar("otro")

    def registrar(self, username) -> dict:
        resp = self.client.post(
            "/auth/register", json={"username": username, "password": "s3cretpass"}
        )
        assert resp.status_code == 201, resp.text
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    def pide(self, method, url, status=200, quien=None, **kw):
        resp = self.client.request(method, url, headers=quien or self.yo, **kw)
        assert resp.status_code == status, resp.text
        return resp.json() if resp.content else None

    def food(self, name, quien=None, **fields) -> int:
        body = {"name": name, "kcal_100g": 100, "protein_100g": 10, "barcode": self.ean(name), **fields}
        self.foods[name] = self.pide("POST", "/foods", 201, quien, json=body)["id"]
        return self.foods[name]

    def dish(self, name, quien=None, **fields) -> int:
        """Un plato de dos ingredientes: sus tomas son siempre más que sus veces."""
        lineas = [
            {"food_id": self.food(f"{name}: {parte}", quien), "grams": 200}
            for parte in ("base", "aceite")
        ]
        body = {"name": name, "servings": 2, "ingredients": lineas, **fields}
        self.dishes[name] = self.pide("POST", "/dishes", 201, quien, json=body)["id"]
        return self.dishes[name]

    def ean(self, name) -> str:
        """Un EAN-13 de mentira por alimento, con su dígito de control."""
        cuerpo = f"84{len(self.eans):010d}"
        suma = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(cuerpo))
        self.eans[name] = f"{cuerpo}{-suma % 10}"
        return self.eans[name]

    def db(self, work):
        async def run():
            async with self.sessionmaker() as session:
                out = await work(session)
                await session.commit()
                return out

        return asyncio.run(run())

    def catalogo(self, name) -> int:
        """Una fila de `user_id IS NULL`: ninguna ruta la escribe, a propósito."""

        async def crear(session):
            food = Food(
                user_id=None, name=name, name_folded=fold(name), kcal_100g=70, barcode=self.ean(name)
            )
            session.add(food)
            await session.flush()
            return food.id

        self.foods[name] = self.db(crear)
        return self.foods[name]

    def fila(self, name) -> dict:
        async def leer(session):
            food = await session.get(Food, self.foods[name])
            return {c.name: getattr(food, c.key) for c in Food.__table__.columns}

        return self.db(leer)


@pytest.fixture()
def mundo(unauthed_stack):
    return Mundo(*unauthed_stack)


def _marcas_del_alimento(mundo, name, quien=None) -> set[bool]:
    """Lo que dice `favorite` en cada respuesta que devuelve el alimento."""
    food_id, ean = mundo.foods[name], mundo.eans[name]
    url = f"/foods/{food_id}"
    uno = mundo.pide("GET", url, quien=quien)
    leidos = [
        uno,
        mundo.pide("GET", f"/foods/barcode/{ean}", quien=quien)["food"],
        *(f for f in mundo.pide("GET", "/foods", quien=quien, params={"q": name}) if f["id"] == food_id),
    ]
    assert [f["id"] for f in leidos] == [food_id] * 3
    if uno["is_mine"]:
        leidos.append(mundo.pide("PATCH", url, quien=quien, json={"name": name}))
        leidos.append(mundo.pide("POST", f"{url}/confirm", quien=quien))
    return {f["favorite"] for f in leidos}


@given(parsers.parse('my food "{name}"'))
def given_my_food(mundo, name):
    mundo.food(name)


@when(parsers.parse('I mark the food "{name}"'))
def when_mark_food(mundo, name):
    assert mundo.pide("PUT", f"/foods/{mundo.foods[name]}/favorite", 204) is None


@when(parsers.parse('I unmark the food "{name}"'))
def when_unmark_food(mundo, name):
    assert mundo.pide("DELETE", f"/foods/{mundo.foods[name]}/favorite", 204) is None


@then(parsers.parse('the food "{name}" is a favourite wherever it is read'))
def then_food_favourite(mundo, name):
    assert _marcas_del_alimento(mundo, name) == {True}


@then(parsers.parse('the food "{name}" is not a favourite wherever it is read'))
def then_food_not_favourite(mundo, name):
    assert _marcas_del_alimento(mundo, name) == {False}


@given(parsers.parse('the shared catalogue has "{name}"'))
def given_catalogue(mundo, name):
    mundo.catalogo(name)
    mundo.antes = mundo.fila(name)


@given(parsers.parse('somebody else\'s food "{name}"'))
def given_foreign_food(mundo, name):
    mundo.food(name, quien=mundo.otro)


@when(parsers.parse('somebody else unmarks the food "{name}"'))
def when_other_unmarks(mundo, name):
    mundo.pide("DELETE", f"/foods/{mundo.foods[name]}/favorite", 204, mundo.otro)


@then(parsers.parse('the catalogue still says the same about "{name}"'))
def then_catalogue_untouched(mundo, name):
    assert mundo.fila(name) == mundo.antes


@then(parsers.parse('"{name}" is not a favourite of somebody else'))
def then_not_theirs(mundo, name):
    assert _marcas_del_alimento(mundo, name, mundo.otro) == {False}


def _no_existe(mundo, url):
    for method in ("PUT", "DELETE"):
        mundo.pide(method, url, 404)


@then(parsers.parse('marking or unmarking the food "{name}" answers that it does not exist'))
def then_foreign_food_404(mundo, name):
    _no_existe(mundo, f"/foods/{mundo.foods[name]}/favorite")


@then("marking or unmarking a food nobody has answers that it does not exist")
def then_missing_food_404(mundo):
    _no_existe(mundo, "/foods/999999/favorite")


def _orden_de_siempre(mundo, q) -> list[str]:
    """El orden de `app/food_search.py`, entero: el que comparte el chat."""

    async def buscar(session):
        yo = await session.scalar(select(User.id).where(User.username == "yo"))
        return [f.name for f, _ in await food_search.search(session, yo, q)]

    return mundo.db(buscar)


@given(parsers.parse('{n:d} foods of mine match "{word}"'))
def given_many_foods(mundo, n, word):
    for i in range(n):
        mundo.food(f"{word.capitalize()} {'x' * i}".strip())
    mundo.antes = _orden_de_siempre(mundo, word)
    assert len(mundo.antes) == n


@when("I mark the last of them and one in the middle")
def when_mark_two(mundo):
    mundo.marcados = [mundo.antes[15], mundo.antes[-1]]
    for name in reversed(mundo.marcados):
        when_mark_food(mundo, name)


@when(parsers.parse('I search "{word}"'))
def when_search(mundo, word):
    mundo.encontrados = mundo.pide("GET", "/foods", params={"q": word})


@then("my favourites come first, in the order they had")
def then_favourites_first(mundo):
    assert [f["name"] for f in mundo.encontrados if f["favorite"]] == mundo.marcados
    assert [f["name"] for f in mundo.encontrados[:2]] == mundo.marcados


@then(parsers.parse("the rest follow in the order they had, {n:d} foods in all"))
def then_rest(mundo, n):
    resto = [name for name in mundo.antes if name not in mundo.marcados]
    assert [f["name"] for f in mundo.encontrados[2:]] == resto[: n - 2]


@then(parsers.parse('the chat still finds "{word}" in the order it had'))
def then_chat_order(mundo, word):
    async def buscar(session):
        yo = await session.scalar(select(User.id).where(User.username == "yo"))
        return [f.name for f in (await find_foods(session, yo, word)).foods]

    del_chat = mundo.db(buscar)
    assert del_chat and del_chat == mundo.antes[: len(del_chat)]


@then(parsers.parse("the {n:d} foods come in the order they had"))
def then_same_order(mundo, n):
    assert [f["name"] for f in mundo.encontrados] == mundo.antes[:n]


@given(parsers.parse('I had "{a}" for breakfast on {n:d} days and "{b}" on {m:d}'))
def given_breakfasts(mundo, a, n, b, m):
    for name, dias in ((a, n), (b, m)):
        food_id = mundo.food(name)
        for atras in range(1, dias + 1):
            momento = datetime.now(UTC) - timedelta(days=atras)
            mundo.pide(
                "POST",
                "/food-log",
                201,
                json={
                    "food_id": food_id,
                    "grams": 150,
                    "meal_slot": "desayuno",
                    "logged_at": momento.isoformat(),
                },
            )


@when("I ask for my foods")
def when_ask_mine(mundo):
    mundo.lista = mundo.pide("GET", "/foods/mine")


@when(parsers.parse("I ask for my {which:w} foods"))
def when_ask_list(mundo, which):
    mundo.lista = mundo.pide("GET", f"/foods/{which}")


@then(parsers.parse('my foods are "{names}"'))
def then_my_foods(mundo, names):
    assert [f["name"] for f in mundo.lista] == names.split(", ")


@then(parsers.re(r'the favourites among them are "(?P<names>[^"]*)"'))
def then_favourites_among(mundo, names):
    assert [f["name"] for f in mundo.lista if f["favorite"]] == [n for n in names.split(", ") if n]


@then(parsers.parse('"{name}" is offered at {grams:g} g, {kcal:g} kcal, never logged'))
def then_offered(mundo, name, grams, kcal):
    (food,) = [f for f in mundo.lista if f["name"] == name]
    assert (food["grams"], food["kcal"], food["times"]) == (grams, kcal, 0)


def _plato_en_cada_lectura(mundo, name) -> list[dict]:
    """El plato en cada respuesta que lo devuelve."""
    dish_id = mundo.dishes[name]
    url = f"/dishes/{dish_id}"
    return [
        mundo.pide("GET", url),
        mundo.pide("PATCH", url, json={"name": name}),
        mundo.pide("PUT", f"{url}/not-here", json={"slot": "snack", "here": True}),
        *(d for d in mundo.pide("GET", "/dishes") if d["id"] == dish_id),
    ]


@given(parsers.parse('my dishes "{a}", "{b}" and "{c}"'))
def given_my_dishes(mundo, a, b, c):
    for name in (c, a, b):
        mundo.dish(name)


@given(parsers.parse('somebody else\'s dish "{name}"'))
def given_foreign_dish(mundo, name):
    mundo.dish(name, quien=mundo.otro)


@when(parsers.parse('I mark the dish "{name}"'))
def when_mark_dish(mundo, name):
    assert mundo.pide("PUT", f"/dishes/{mundo.dishes[name]}/favorite", 204) is None


@when(parsers.parse('I unmark the dish "{name}"'))
def when_unmark_dish(mundo, name):
    assert mundo.pide("DELETE", f"/dishes/{mundo.dishes[name]}/favorite", 204) is None


@then(parsers.parse('the dish "{name}" is a favourite wherever it is read'))
def then_dish_favourite(mundo, name):
    assert [d["favorite"] for d in _plato_en_cada_lectura(mundo, name)] == [True] * 4


@then(parsers.parse('the dish "{name}" is not a favourite wherever it is read'))
def then_dish_not_favourite(mundo, name):
    assert [d["favorite"] for d in _plato_en_cada_lectura(mundo, name)] == [False] * 4


@then(parsers.parse('my dishes are still listed as "{names}"'))
def then_dish_order(mundo, names):
    assert [d["name"] for d in mundo.pide("GET", "/dishes")] == names.split(", ")


@then(parsers.parse('marking or unmarking the dish "{name}" answers that it does not exist'))
def then_foreign_dish_404(mundo, name):
    _no_existe(mundo, f"/dishes/{mundo.dishes[name]}/favorite")


@then("marking or unmarking a dish nobody has answers that it does not exist")
def then_missing_dish_404(mundo):
    _no_existe(mundo, "/dishes/999999/favorite")


def _hace(dias) -> str:
    return (datetime.now(UTC) - timedelta(days=dias)).isoformat()


@when(parsers.re(r'I log the dish "(?P<name>[^"]+)" (?P<cuando>today|yesterday)'))
def when_log_dish(mundo, name, cuando):
    mundo.apuntado = mundo.pide(
        "POST",
        f"/dishes/{mundo.dishes[name]}/log",
        201,
        json={"meal_slot": "comida", "logged_at": _hace(0 if cuando == "today" else 1)},
    )
    assert len(mundo.apuntado) == 2


def _plato_sin_enlace(mundo, name, quien=None):
    """Como lo deja el chat al dictar o repetir un plato por su nombre: un
    grupo con nombre y sin `dish_id`."""
    partes = [mundo.food(f"parte {i} de {name}", quien) for i in range(2)]
    escrito = mundo.pide(
        "POST",
        "/food-log/groups",
        201,
        quien,
        json={"name": name, "meal_slot": "cena", "entries": [{"food_id": f, "grams": 90} for f in partes]},
    )
    assert [e["dish_id"] for e in escrito] == [None, None]


@when(parsers.parse('the diary gets a dish called "{name}" that says no dish of mine'))
def when_unlinked(mundo, name):
    _plato_sin_enlace(mundo, name)


@when(parsers.parse('somebody else logs a dish called "{name}"'))
def when_other_logs(mundo, name):
    _plato_sin_enlace(mundo, name, mundo.otro)


@when(parsers.parse('that meal is renamed in the diary to "{name}"'))
def when_renamed(mundo, name):
    mundo.pide("PATCH", f"/food-log/groups/{mundo.apuntado[0]['group_id']}", json={"name": name})


@given(parsers.parse("a week planned with {n:d} dishes"))
def given_planned_week(mundo, n):
    for i in range(n):
        mundo.dish(f"Plato {i}", servings=1)
    hoy = date.today()
    lunes = hoy - timedelta(days=hoy.weekday())
    plan = mundo.pide("POST", "/plans", 201, json={"week_start": lunes.isoformat()})
    mundo.hoy = {e["slot"]: e for e in plan["entries"] if e["log_date"] == hoy.isoformat()}


@when("I log the comida and the cena of today from the plan, the cena with half of everything")
def when_log_from_plan(mundo):
    comida, cena = mundo.hoy["comida"], mundo.hoy["cena"]
    assert comida["dish_id"] != cena["dish_id"]
    mundo.pide("PATCH", f"/plans/entries/{comida['id']}", json={"status": "done"})
    mitad = [
        {"food_id": i["food_id"], "grams": i["grams"] / 2}
        for i in mundo.pide("GET", f"/dishes/{cena['dish_id']}")["ingredients"]
    ]
    mundo.pide("PATCH", f"/plans/entries/{cena['id']}", json={"status": "done", "items": mitad})
    escrito = mundo.pide("GET", "/food-log")["entries"]
    assert {(e["dish_id"], e["group_id"] is None) for e in escrito} == {
        (comida["dish_id"], True),
        (cena["dish_id"], False),
    }
    assert len(escrito) == 4


@then(parsers.parse('the dish "{name}" has been logged {n:d} times wherever it is read'))
def then_times(mundo, name, n):
    assert [d["times"] for d in _plato_en_cada_lectura(mundo, name)] == [n] * 4


@then(parsers.parse("each of those two dishes has been logged {n:d} times wherever it is read"))
def then_planned_times(mundo, n):
    nombres = {id_: name for name, id_ in mundo.dishes.items()}
    for slot in ("comida", "cena"):
        then_times(mundo, nombres[mundo.hoy[slot]["dish_id"]], n)


@then("no other dish has been logged")
def then_no_other(mundo):
    comidos = {mundo.hoy["comida"]["dish_id"], mundo.hoy["cena"]["dish_id"]}
    assert {d["id"] for d in mundo.pide("GET", "/dishes") if d["times"]} == comidos
