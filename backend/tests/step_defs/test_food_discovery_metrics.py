"""Pasos de food_discovery_metrics.feature: la línea de métricas del descubrimiento (#426).

La línea se lee con una expresión cerrada: cada clave está en una lista fija y
cada valor es un número o un código. Es la prueba de que no lleva nombres, ni
usuarios, ni texto del usuario: no hay sitio donde ponerlos.
"""

import logging
import re
import socket
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import event, select
from test_mcp_food import (  # noqa: F401 — `chat` y `signing_key` son fixtures
    ISSUER,
    SUBJECT,
    P,
    chat,
    signing_key,
    today,
)

from app.models import ExternalIdentity, Food, LogEntry
from app.naming import fold_exercise_name as fold

scenarios("../features/food_discovery_metrics.feature")

LOGGER = "app.discovery_metrics"
_CODE = r"[a-z0-9_+\-]+(?:,[a-z0-9_+\-]+)*"
LINE = re.compile(
    rf"^discovery surface=(?P<surface>[a-z_]+) questions=(?P<questions>\d+)"
    rf" mode=(?P<mode>{_CODE}) from=(?P<mode_from>{_CODE})"
    rf" pool=(?P<pool>{_CODE}) window=(?P<window>{_CODE}) passed=(?P<passed>{_CODE})"
    rf" returned=(?P<returned>{_CODE}) no_amount=(?P<no_amount>{_CODE})"
    rf" external=(?P<external>{_CODE}) reasons=(?P<reasons>{_CODE})"
    r" sql=(?P<sql>\d+) bytes=(?P<bytes>\d+) ms=(?P<ms>\d+\.\d)$"
)


@pytest.fixture(autouse=True)
def _metrics_logs(caplog):
    caplog.set_level(logging.INFO, logger=LOGGER)


def _lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == LOGGER]


# --- Given ---------------------------------------------------------------------------


@given("my chat account is linked to my Fitit diary")
def given_linked(chat):
    async def add(session):
        session.add(ExternalIdentity(issuer=ISSUER, subject=SUBJECT, user_id=chat.user_id))

    chat.db(add)


@given(P('reading is granted to client "{client_id:Q}"'))
def given_read_grant(chat, client_id):
    chat.grant(client_id, access="read")


@given(
    parsers.parse("the shared catalogue has {n:d} foods with {protein:g} g of protein per 100 g")
)
def given_catalogue(chat, n, protein):
    async def add(session):
        for i in range(n):
            name = f"Proteico {i:02d}"
            session.add(
                Food(
                    name=name,
                    name_folded=fold(name),
                    source="ciqual",
                    kcal_100g=150,
                    protein_100g=protein,
                    fat_100g=1.0,
                    carbs_100g=5.0,
                    fiber_100g=0.0,
                    package_grams=100,
                )
            )

    chat.db(add)


@given(P('I have eaten "{name:Q}" this week'))
def given_eaten(chat, name):
    async def add(session):
        food = (await session.execute(select(Food).where(Food.name == name))).scalar_one()
        for d in (2, 4):
            session.add(
                LogEntry(
                    user_id=chat.user_id,
                    logged_at=datetime.now(UTC) - timedelta(days=d),
                    log_date=today() - timedelta(days=d),
                    food_id=food.id,
                    food_name_snapshot=name,
                    grams=120,
                )
            )

    chat.db(add)


@given("the statements sent to the database are counted", target_fixture="statements")
def given_statements(chat):
    statements = []
    engine = chat.sessionmaker.kw["bind"].sync_engine

    def count(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", count)
    yield statements
    event.remove(engine, "before_cursor_execute", count)


@given("every call the backend makes outside Fitit is counted", target_fixture="outside")
def given_outside(monkeypatch):
    """Todo lo que el backend saca fuera va por `httpx.AsyncClient` (Gemini, Groq,
    Open Food Facts, recetas, Taski), y cualquier conexión a otra máquina empieza
    por resolver su nombre. El `TestClient` no hace ninguna de las dos cosas."""
    calls = []
    resolve = socket.getaddrinfo

    async def send(self, request, *args, **kwargs):
        calls.append("http")
        raise AssertionError("the discovery engine tried to reach the network")

    def getaddrinfo(*args, **kwargs):
        calls.append("dns")
        return resolve(*args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    return calls


# --- When ----------------------------------------------------------------------------


@when(
    P(
        'the chat asks for alternatives with at least 10 g of protein per 100 g, excluding "{term:Q}"'
    )
)
def when_chat_excluding(chat, term):
    chat.call("discover_foods", queries=[{"per_100g": {"protein": {"min": 10}}, "exclude": [term]}])
    chat.content()


@when("the chat asks for hibrido and habitual alternatives in one call")
def when_chat_two(chat):
    chat.call("discover_foods", queries=[{"mode": "hibrido", "k": 3}, {"mode": "habitual", "k": 3}])
    chat.content()


BODIES = {
    "/foods/discover": {"protein_per_100kcal_min": 8},
    "/foods/discover/batch": {"queries": [{"k": 3}, {"mode": "descubrimiento", "k": 3}]},
    "/foods/discover/alternatives": {"queries": [{"per_100g": {"protein": {"min": 10}}}]},
}


@when(P('the app asks "{endpoint:Q}"'), target_fixture="response")
def when_app(chat, endpoint, statements):
    statements.clear()
    resp = chat.web.post("/api" + endpoint, json=BODIES[endpoint])
    assert resp.status_code == 200, resp.text
    return resp


@when(P('the chat asks for {mode} alternatives with external "{external:Q}"'))
def when_chat_mode(chat, mode, external):
    chat.call("discover_foods", queries=[{"mode": mode, "external": external}])
    chat.content()


@when(parsers.parse("the app asks for {mode} candidates and alternatives"))
def when_app_mode(chat, mode):
    for path, body in (
        ("/api/foods/discover", {"mode": mode}),
        ("/api/foods/discover/batch", {"queries": [{"mode": mode}]}),
        ("/api/foods/discover/alternatives", {"queries": [{"mode": mode}]}),
    ):
        resp = chat.web.post(path, json=body)
        assert resp.status_code == 200, resp.text


# --- Then ----------------------------------------------------------------------------


@then(P('one discovery line is logged for "{surface:Q}"'), target_fixture="line")
def then_one_line(caplog, surface):
    lines = _lines(caplog)
    assert len(lines) == 1, lines
    match = LINE.match(lines[0])
    assert match, lines[0]
    assert match["surface"] == surface
    return match


@then(
    P(
        'it says mode "{mode:Q}" from "{origin:Q}", {pool:d} candidates in the pool '
        "and {returned:d} returned"
    )
)
def then_mode(line, mode, origin, pool, returned):
    assert (line["mode"], line["mode_from"]) == (mode, origin)
    assert (int(line["pool"]), int(line["returned"])) == (pool, returned)
    assert line["questions"] == "1"


@then(P('it says the chat may not look outside, because "{reason:Q}"'))
def then_external(line, reason):
    assert line["external"] == reason


@then("it gives the database statements, the bytes of the answer and the milliseconds")
def then_costs(line):
    assert int(line["sql"]) > 0
    assert int(line["bytes"]) > 0
    assert float(line["ms"]) >= 0


@then("it names no food, no user and nothing I typed")
def then_anonymous(line):
    text = line.string
    for secret in ("Proteico", "proteico", "sardinas", SUBJECT, "user", "claude"):
        assert secret not in text, (secret, text)
    # Lo demás lo garantiza `LINE`: claves fijas, valores numéricos o códigos.


@then(P('it says modes "{modes:Q}"'))
def then_modes(line, modes):
    assert line["mode"] == modes
    assert line["questions"] == str(len(modes.split(",")))


@then("its statement count is the number really sent to the database")
def then_sql(line, statements):
    assert int(line["sql"]) == len(statements), statements


@then("its byte count is the size of the answer")
def then_bytes(line, response):
    assert int(line["bytes"]) == len(response.content)


@then("the backend made 0 calls outside Fitit")
def then_no_outside(outside, caplog):
    assert outside == []
    # Y todas las llamadas dejaron su línea: cuatro superficies, cuatro líneas.
    assert len(_lines(caplog)) == 4
