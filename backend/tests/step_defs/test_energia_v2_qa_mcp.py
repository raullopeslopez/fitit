"""QA independiente de Energy Engine V2 por el chat (#450): paridad REST/MCP y
fechas límite en `get_day`/`get_days`.

Arnés de `test_mcp_food.py` (el chat de verdad contra `/mcp`). Todo inventado:
usuario de prueba, nunca datos reales. Lo que destapa un fallo queda en
`xfail(strict=True, reason="QA #450: …")`; aquí no se arregla producción.
"""

from datetime import datetime, timedelta

import pytest
import time_machine

from app.models import ExternalIdentity
from app.nutrition import food_log_date
from test_mcp_food import (  # noqa: F401 — `chat` y `signing_key` son fixtures
    DIARY_TIMEZONE,
    ISSUER,
    SUBJECT,
    chat,
    signing_key,
)


@pytest.fixture()
def linked(chat):  # noqa: F811
    async def add(session):
        session.add(ExternalIdentity(issuer=ISSUER, subject=SUBJECT, user_id=chat.user_id))

    chat.db(add)
    chat.grant("claude", access="read")
    return chat


def _eat(chat, day, slots, kcal_each=700):  # noqa: F811
    if "Pan" not in chat.foods:
        chat.create_food("Pan", 100)
    for n, slot in enumerate(slots):
        moment = datetime(day.year, day.month, day.day, 9 + 4 * n, tzinfo=DIARY_TIMEZONE)
        chat.log_in_app("Pan", kcal_each, slot=slot, logged_at=moment.isoformat())


def test_get_days_and_rest_say_the_same_over_a_range(linked):
    """Paridad en rango: un día cerrado de 3 comidas, uno de 2, uno vacío y hoy."""
    c = linked
    today = food_log_date(datetime.now(DIARY_TIMEZONE))
    _eat(c, today - timedelta(days=3), ["desayuno", "comida", "cena"])
    _eat(c, today - timedelta(days=2), ["desayuno", "comida"])
    _eat(c, today, ["desayuno"])
    first = (today - timedelta(days=3)).isoformat()

    c.call("get_days", from_day=first, to_day=today.isoformat())
    by_chat = {d["date"]: d["energy"] for d in c.content()["days"]}
    r = c.web.get("/api/energy", params={"from": first, "to": today.isoformat()})
    assert r.status_code == 200, r.text
    by_app = {d["date"]: d["energy"] for d in r.json()}

    assert by_chat == by_app
    statuses = [by_app[k]["scenario"]["day_status"] for k in sorted(by_app)]
    assert statuses == ["closed", "closed", "closed", "open"]
    empty = by_app[(today - timedelta(days=1)).isoformat()]
    assert empty["intake_kcal"] is None and empty["scenario"]["unknown_reasons"][0] == "no_entries"


def test_get_day_for_a_civil_future_day_is_refused_not_a_crash(linked):
    c = linked
    tomorrow = food_log_date(datetime.now(DIARY_TIMEZONE)) + timedelta(days=2)
    c.call("get_day", day=tomorrow.isoformat())
    assert c.result["isError"]


@pytest.mark.xfail(
    strict=True,
    reason=(
        "QA #450: entre las 00:00 y las 04:00 de Madrid get_day acepta el día civil "
        "de hoy, que es un día alimentario que aún no ha empezado, y lo sirve como "
        "day_status 'open'; GET /api/energy lo rechaza (422). Paridad REST/MCP rota "
        "en esa ventana; el contrato (§6) pide rechazar el día futuro."
    ),
)
def test_at_two_am_get_day_refuses_the_food_day_that_has_not_started(linked):
    c = linked
    night = food_log_date(datetime.now(DIARY_TIMEZONE)) - timedelta(days=5)
    instant = datetime(night.year, night.month, night.day, 2, 0, tzinfo=DIARY_TIMEZONE)
    with time_machine.travel(instant, tick=False):
        r = c.web.get("/api/energy", params={"from": night.isoformat(), "to": night.isoformat()})
        assert r.status_code == 422  # la app: ese día alimentario es futuro
        c.call("get_day", day=night.isoformat())
    assert c.result["isError"], c.result["structuredContent"]["energy"]["scenario"]
