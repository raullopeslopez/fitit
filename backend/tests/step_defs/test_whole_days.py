"""Qué días cuentan para el gasto medido."""

import asyncio
from datetime import UTC, date, datetime, timedelta

from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import select

from app.db import get_session
from app.main import app
from app.models import User, WeeklyReview
from app.routers.targets import VENTANA, _peso, dias_enteros, gasto_medio, hoy_comida

scenarios("../features/whole_days.feature")


def _perfil(client, **fields):
    resp = client.patch("/targets", json=fields)
    assert resp.status_code == 200, resp.text


COMIDAS = ("desayuno", "comida", "cena", "snack")


def _comer(client, kcal_dia, *, dias, desde, comidas=4):
    """Un alimento de 100 kcal/100 g, `dias` días seguidos desde hace `desde`
    hacia atrás (100 kcal/100 g ⇒ los gramos son las kcal), repartido en
    `comidas` comidas. Cuatro por defecto: un día del que se mide el gasto es un
    día entero, y con menos de tres comidas apuntadas no cuenta."""
    food = client.post(
        "/foods", json={"name": f"Comida {kcal_dia}-{desde}-{comidas}", "kcal_100g": 100}
    ).json()
    for atras in range(desde, desde + dias):
        momento = datetime.now(UTC).replace(hour=12) - timedelta(days=atras)
        for slot in COMIDAS[:comidas]:
            resp = client.post(
                "/food-log",
                json={"food_id": food["id"], "grams": kcal_dia / comidas,
                      "logged_at": momento.isoformat(), "meal_slot": slot},
            )
            assert resp.status_code == 201, resp.text


def _en_la_base(fn):
    """Ejecuta `fn(session)` sobre la misma base que ve `client`."""

    async def go():
        gen = app.dependency_overrides[get_session]()
        session = await gen.__anext__()
        try:
            return await fn(session)
        finally:
            await gen.aclose()

    return asyncio.run(go())


@given(parsers.parse('I once answered "{answer}" to having logged that last week'))
def given_answered(client, answer):
    user_id = client.get("/auth/me").json()["id"]

    async def escribir(session):
        session.add(WeeklyReview(user_id=user_id, review_date=date.today(), answer=answer))
        await session.commit()

    _en_la_base(escribir)


@given(parsers.parse("I am a {age:d} year old man, {cm:g} cm, weighing {kg:g} kg"))
def given_body(client, age, cm, kg):
    _perfil(client, height_cm=cm, birth_year=date.today().year - age, sex="male")
    for atras in (20, 19, 1, 0):  # dos pesadas por extremo: tendencia en cada mitad
        resp = client.post(
            "/body-weight",
            json={"measured_on": (date.today() - timedelta(days=atras)).isoformat(), "kg": kg},
        )
        assert resp.status_code == 201, resp.text


@given(
    parsers.parse(
        "I ate {antes:d} kcal a day in the two weeks before "
        "and {semana:d} in the last week"
    )
)
def given_two_weeks(client, antes, semana):
    # La semana revisada es [hoy−7, hoy−1]; las dos de antes, hasta hoy−21.
    _comer(client, semana, dias=7, desde=1)
    _comer(client, antes, dias=14, desde=8)


@when("my expenditure is worked out", target_fixture="medida")
def when_expenditure(client):
    async def leer(session):
        user = (await session.execute(select(User))).scalar_one()
        gasto = await gasto_medio(session, user, await _peso(session, user.id))
        _, a_medias = await dias_enteros(session, user.id, hoy_comida() - timedelta(days=VENTANA))
        return gasto, a_medias

    return _en_la_base(leer)


@then("it comes from my own data")
def then_measured(medida):
    assert medida[0].source == "measured"


@then(parsers.parse("it is {kcal:d} kcal"))
def then_is(medida, kcal):
    assert medida[0].kcal == kcal


@given(
    parsers.parse(
        "I ate {antes:d} kcal a day in the two weeks before "
        "and {semana:d} in {comidas:d} meals a day in the last week"
    )
)
def given_two_weeks_meals(client, antes, semana, comidas):
    _comer(client, semana, dias=7, desde=1, comidas=comidas)
    _comer(client, antes, dias=14, desde=8)


@then(parsers.parse("{n:d} days were left out as half-logged"))
def then_half_logged(medida, n):
    assert medida[1] == n


# --- registro sin huecos, fase 1 ---------------------------------------------
def _repertorio(client):
    food = client.post(
        "/foods",
        json={"name": "Pollo", "kcal_100g": 165, "protein_100g": 31, "fat_100g": 3.6,
              "carbs_100g": 0, "familia": "carne"},
    ).json()
    for i in range(1, 13):
        resp = client.post(
            "/dishes",
            json={"name": f"Plato {i}", "servings": 1,
                  "ingredients": [{"food_id": food["id"], "grams": 150}]},
        )
        assert resp.status_code == 201, resp.text


def _planes_de_la_semana_revisada(client):
    """Las filas del plan de los siete días revisados (de ayer hacia atrás), que
    pueden caer en dos semanas distintas."""
    _repertorio(client)
    dias = {(date.today() - timedelta(days=atras)).isoformat() for atras in range(1, 8)}
    lunes = {date.fromisoformat(d) - timedelta(days=date.fromisoformat(d).weekday()) for d in dias}
    filas = []
    for semana in sorted(lunes):
        resp = client.post("/plans", json={"week_start": semana.isoformat()})
        assert resp.status_code == 201, resp.text
        filas += [e for e in resp.json()["entries"] if e["log_date"] in dias]
    return filas


def _decir(client, filas):
    # Saltarse no escribe en el diario: lo que se comprueba es que el día quede
    # dicho, no qué se comió.
    for fila in filas:
        resp = client.patch(f"/plans/entries/{fila['id']}", json={"status": "skipped"})
        assert resp.status_code == 200, resp.text


@given("I said something about every planned meal of the last week")
def given_said_everything(client):
    _decir(client, _planes_de_la_semana_revisada(client))


@given("I said I don't know about every planned meal of the last week")
def given_dont_know(client):
    for fila in _planes_de_la_semana_revisada(client):
        resp = client.patch(f"/plans/entries/{fila['id']}", json={"status": "unknown"})
        assert resp.status_code == 200, resp.text
