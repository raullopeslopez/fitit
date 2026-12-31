"""Pasos de `mcp_food.feature`: un chat que habla con `/mcp` por la app de verdad.

Las claves de Neon se sustituyen por unas efímeras, como en `tests/test_mcp.py`.
Lo que "hago en la app" va por la API REST (`/api/...`) del mismo `create_web`,
contra la misma base, para que lo que lee el chat sea lo que escribió la app.
"""

import asyncio
import re
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import func, select

from app.auth import get_current_user, hash_password
from app.main import app
from app.mcp_server import DIARY_TIMEZONE
from app.models import (
    ExternalIdentity,
    Food,
    LogEntry,
    McpFeedback,
    McpOperation,
    DailyTarget,
    McpGrant,
    Plan,
    Portion as PortionRow,
    PlanEntry,
    Portion,
    User,
)
from app.naming import fold_exercise_name
from app.nutrition import food_log_date
from app.web import create_web

scenarios("../features/mcp_food.feature")


def _quoted(text):
    return text


# Lo que va entre comillas no lleva comillas: sin esto, `"{name}"` casaría
# también con `"Leche" as client "other"` y dos pasos se pisarían.
_quoted.pattern = r'[^"]+'


def P(fmt):
    return parsers.parse(fmt, extra_types={"Q": _quoted})


ORIGIN = "https://fitit.test"
RESOURCE = ORIGIN + "/mcp"
ISSUER = "https://issuer.test/neondb/auth"
SUBJECT = "neon-me"
SLOTS = {"breakfast": "desayuno", "dinner": "cena"}


def today() -> date:
    return food_log_date(datetime.now(DIARY_TIMEZONE))


def now_iso() -> str:
    return datetime.now(DIARY_TIMEZONE).isoformat()


class Chat:
    """Lo que el escenario va sabiendo: la app, la base, el usuario y lo último que contestó el chat."""

    def __init__(self, web, sessionmaker, user_id, key):
        self.web = web
        self.sessionmaker = sessionmaker
        self.user_id = user_id
        self.key = key
        self.client_id = "claude"
        self.foods: dict[str, dict] = {}
        self.result: dict | None = None
        self.first: dict | None = None
        self.entry_id: int | None = None
        self.logged_ids: list[int] = []
        self.amount: str | None = None
        self.new_food_id: int | None = None

    # --- la base ---------------------------------------------------------------

    def db(self, fn):
        async def run():
            async with self.sessionmaker() as session:
                out = await fn(session)
                await session.commit()
                return out

        return asyncio.run(run())

    def entries(self):
        async def read(session):
            rows = await session.scalars(select(LogEntry).where(LogEntry.user_id == self.user_id))
            return list(rows)

        return self.db(read)

    def feedback(self):
        async def read(session):
            return list(await session.scalars(select(McpFeedback).order_by(McpFeedback.id)))

        return self.db(read)

    # --- la app ----------------------------------------------------------------

    def create_food(self, name, kcal=None, protein=None):
        resp = self.web.post(
            "/api/foods", json={"name": name, "kcal_100g": kcal, "protein_100g": protein}
        )
        assert resp.status_code == 201, resp.text
        self.foods[name] = resp.json()
        return resp.json()

    def log_in_app(self, name, grams, slot=None, logged_at=None):
        body = {
            "food_id": self.foods[name]["id"],
            "grams": grams,
            "logged_at": logged_at or now_iso(),
        }
        if slot:
            body["meal_slot"] = slot
        resp = self.web.post("/api/food-log", json=body)
        assert resp.status_code == 201, resp.text
        self.entry_id = resp.json()["id"]
        return resp.json()

    # --- el chat ---------------------------------------------------------------

    def rpc(self, method, params, client_id=None):
        claims = dict(
            iss=ISSUER,
            aud=[RESOURCE],
            sub=SUBJECT,
            exp=int(time.time()) + 600,
            client_id=client_id or self.client_id,
            scope="openid",
        )
        token = jwt.encode(claims, self.key, algorithm="EdDSA", headers={"kid": "test"})
        resp = self.web.post(
            "/mcp",
            headers={
                "Accept": "application/json, text/event-stream",
                "Authorization": "Bearer " + token,
            },
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        )
        assert resp.status_code == 200, resp.text
        return resp.json()["result"]

    def call(self, tool_name, client_id=None, **arguments):
        self.result = self.rpc("tools/call", {"name": tool_name, "arguments": arguments}, client_id)
        return self.result

    def content(self):
        assert not self.result["isError"], self.result["content"][0]["text"]
        return self.result["structuredContent"]

    def error(self):
        assert self.result["isError"], self.result
        return self.result["content"][0]["text"]

    def log(self, items, client_id=None, request_id=None, meal_slot=None):
        args = {"request_id": request_id or uuid.uuid4().hex, "items": items}
        if meal_slot:
            args["meal_slot"] = meal_slot
        return self.call("log_food", client_id=client_id, **args)

    def undo(self, ids, request_id=None, client_id=None):
        return self.call(
            "undo_entries",
            client_id=client_id,
            request_id=request_id or uuid.uuid4().hex,
            entry_ids=ids,
        )

    def grant(self, client_id, access="write"):
        async def put(session):
            await session.merge(
                McpGrant(issuer=ISSUER, subject=SUBJECT, client_id=client_id, access=access)
            )

        self.db(put)

    def report(self, kind, tool, intent, example):
        return self.call("report_feedback", kind=kind, tool=tool, intent=intent, example=example)


@pytest.fixture()
def signing_key():
    key = Ed25519PrivateKey.generate()
    jwk = jwt.algorithms.OKPAlgorithm.to_jwk(key.public_key(), as_dict=True)
    jwk.update(kid="test", use="sig", alg="EdDSA")
    with patch.object(jwt.PyJWKClient, "fetch_data", return_value={"keys": [jwk]}):
        yield key


@pytest.fixture()
def chat(unauthed_stack, signing_key):
    _, sessionmaker = unauthed_stack

    async def seed(session):
        user = User(username="me", password_hash=hash_password("x"))
        session.add(user)
        await session.flush()
        return user.id

    async def run():
        async with sessionmaker() as session:
            uid = await seed(session)
            await session.commit()
            return uid

    user_id = asyncio.run(run())
    # Lo que hago "en la app" entra como ese mismo usuario.
    app.dependency_overrides[get_current_user] = lambda: user_id
    with TestClient(create_web(ISSUER, ORIGIN, sessionmaker), base_url=ORIGIN) as web:
        yield Chat(web, sessionmaker, user_id, signing_key)


# --- Background -----------------------------------------------------------------


@given("my chat account is linked to my Fitit diary")
def given_linked(chat):
    async def add(session):
        session.add(ExternalIdentity(issuer=ISSUER, subject=SUBJECT, user_id=chat.user_id))

    chat.db(add)


@given(P('reading is granted to client "{client_id:Q}"'))
def given_read_grant(chat, client_id):
    chat.grant(client_id, access="read")


@given(P('the chat calls as client "{client_id:Q}"'))
def given_client(chat, client_id):
    chat.client_id = client_id


# --- Foods ----------------------------------------------------------------------


@given(P('a food "{name:Q}" with {kcal:g} kcal and {protein:g} g of protein per 100 g'))
def given_food_protein(chat, name, kcal, protein):
    chat.create_food(name, kcal, protein)


@given(P('a food "{name:Q}" with {kcal:g} kcal per 100 g'))
@given(P('a food of mine "{name:Q}" with {kcal:g} kcal per 100 g'))
def given_food(chat, name, kcal):
    chat.create_food(name, kcal)


@given(P('a food "{name:Q}" with no kcal on record'))
@given(P('a food "{name:Q}" never logged before'))
def given_food_bare(chat, name):
    chat.create_food(name)


@given(P('a catalogue food "{name:Q}" with {kcal:g} kcal per 100 g'))
def given_catalogue_food(chat, name, kcal):
    async def add(session):
        session.add(
            Food(
                user_id=None,
                name=name,
                name_folded=fold_exercise_name(name),
                source="ciqual",
                kcal_100g=kcal,
            )
        )

    chat.db(add)


@given(P('foods "{first:Q}" and "{second:Q}", and I usually log {grams:g} g of "{usual:Q}"'))
def given_foods_with_habit(chat, first, second, grams, usual):
    chat.create_food(first, 60)
    chat.create_food(second, 35)
    chat.log_in_app(usual, grams)
    chat.log_in_app(usual, grams)


@given(P('foods "{a:Q}", "{b:Q}" and "{c:Q}", none of them logged before'))
def given_three_foods(chat, a, b, c):
    for name in (a, b, c):
        chat.create_food(name, 100)


# --- In the app -----------------------------------------------------------------


@given(P('I logged {grams:g} g of "{name:Q}" for breakfast today in the app'))
def given_logged_breakfast(chat, grams, name):
    chat.log_in_app(name, grams, slot="desayuno")


@given(P('I logged {grams:g} g of "{name:Q}" today in the app'))
def given_logged_today(chat, grams, name):
    chat.log_in_app(name, grams)


@given(P('I logged {grams:g} g of "{name:Q}" on {day} in the app'))
def given_logged_on(chat, grams, name, day):
    chat.log_in_app(name, grams, logged_at=f"{day}T12:00:00+01:00")


@given("today's breakfast in the plan has no answer yet")
def given_plan_breakfast(chat):
    async def add(session):
        monday = today() - timedelta(days=today().weekday())
        plan = Plan(user_id=chat.user_id, week_start=monday, seed=1)
        session.add(plan)
        await session.flush()
        session.add(PlanEntry(plan_id=plan.id, log_date=today(), slot="desayuno", dish_id=1))

    chat.db(add)


def _breakfast_row(chat):
    async def read(session):
        return await session.scalar(select(PlanEntry).where(PlanEntry.slot == "desayuno"))

    return chat.db(read)


# --- Reading --------------------------------------------------------------------


@when("the chat reads today")
def when_read_today(chat):
    chat.call("get_day")


@when(P("the chat reads {day:d}-{month:d}-{dom:d}"))
def when_read_day(chat, day, month, dom):
    chat.call("get_day", day=date(day, month, dom).isoformat())


@then(P('it gets 1 entry: {grams:g} g of "{name:Q}" for breakfast, {kcal:g} kcal, with its id'))
def then_one_entry(chat, grams, name, kcal):
    (entry,) = chat.content()["entries"]
    assert (entry["food"], entry["grams"], entry["meal"], entry["kcal"]) == (
        name,
        grams,
        "desayuno",
        kcal,
    )
    assert entry["id"] == chat.entry_id


@then(P('the day totals {kcal:g} kcal and {protein:g} g of protein, status "{status:Q}"'))
def then_totals_protein(chat, kcal, protein, status):
    day = chat.content()
    assert day["totals"]["kcal"] == pytest.approx(kcal)
    assert day["totals"]["protein"] == pytest.approx(protein)
    assert day["status"] == status


@then(P('the day\'s kcal is unknown, not zero, status "{status:Q}"'))
def then_unknown(chat, status):
    day = chat.content()
    assert day["totals"]["kcal"] is None
    assert day["status"] == status


@then(P("the day totals {kcal:g} kcal"))
def then_totals(chat, kcal):
    assert chat.content()["totals"]["kcal"] == pytest.approx(kcal)


@when(P('the chat searches foods for "{text:Q}"'))
def when_search(chat, text):
    chat.call("search_foods", text=text)


@then(P('the first result is "{name:Q}", marked as mine'))
def then_first_mine(chat, name):
    first = chat.content()["foods"][0]
    assert first["name"] == name
    assert first["mine"] is True


@then("every result says its id and its kcal per 100 g")
def then_every_result(chat):
    foods = chat.content()["foods"]
    assert len(foods) >= 2
    assert all(isinstance(f["id"], int) and f["kcal_100g"] is not None for f in foods)


@when("the chat lists the tools")
def when_list_tools(chat):
    chat.result = chat.rpc("tools/list", {})


@then("get_day, get_days, search_foods and preview_food are marked read-only")
def then_read_only(chat):
    tools = {t["name"]: t for t in chat.result["tools"]}
    for name in ("get_day", "get_days", "search_foods", "preview_food"):
        assert tools[name]["annotations"]["readOnlyHint"] is True


@then(
    "log_food, edit_entry, create_food, correct_food, log_weight and report_feedback are marked "
    "as writing, undo_entries as destructive"
)
def then_writing(chat):
    tools = {t["name"]: t["annotations"] for t in chat.result["tools"]}
    writing = ("log_food", "edit_entry", "create_food", "correct_food", "log_weight", "report_feedback")
    # Las de la consulta y la pauta las comprueba mcp_consultation.feature.
    assert set(tools) >= {"get_day", "search_foods", "preview_food", "undo_entries", *writing}
    for name in writing:
        assert tools[name]["readOnlyHint"] is False
        assert tools[name]["destructiveHint"] is False
    # Corregir dos veces lo mismo deja lo mismo: se puede reintentar.
    assert tools["correct_food"]["idempotentHint"] is True
    assert tools["undo_entries"]["destructiveHint"] is True


# --- Grants ---------------------------------------------------------------------


@given(P('writing is granted to client "{client_id:Q}"'))
def given_grant(chat, client_id):
    chat.grant(client_id)


@given(P('writing is granted to clients "{first:Q}" and "{second:Q}"'))
def given_grants(chat, first, second):
    chat.grant(first)
    chat.grant(second)


@given(P('the grant to client "{client_id:Q}" is revoked'))
def given_revoked(chat, client_id):
    async def drop(session):
        grant = await session.get(McpGrant, (ISSUER, SUBJECT, client_id))
        await session.delete(grant)

    chat.db(drop)


@then(P('the chat is told writing is not granted to client "{client_id:Q}"'))
def then_not_granted(chat, client_id):
    message = chat.error()
    assert "writing is not granted" in message
    assert client_id in message


@then("nothing is logged")
def then_nothing_logged(chat):
    assert chat.entries() == []


# --- Logging --------------------------------------------------------------------


@when(P('the chat logs {grams:g} g of "{name:Q}"'))
def when_log_grams(chat, grams, name):
    chat.log([{"name": name, "grams": grams}])


@when(P('the chat logs {grams:g} g of "{name:Q}" as client "{client_id:Q}"'))
def when_log_as(chat, grams, name, client_id):
    chat.log([{"name": name, "grams": grams}], client_id=client_id)


@when(P('the chat logs {grams:g} g of "{name:Q}" for breakfast'))
def when_log_breakfast(chat, grams, name):
    chat.log([{"name": name, "grams": grams}], meal_slot="desayuno")
    chat.entry_id = chat.content()["logged"][0]["id"]
    chat.logged_ids.append(chat.entry_id)


@given(P('the chat logged {grams:g} g of "{name:Q}" for breakfast'))
def given_chat_logged_breakfast(chat, grams, name):
    when_log_breakfast(chat, grams, name)


@then(
    P(
        'the diary has {grams:g} g of "{name:Q}" for breakfast today, {kcal:g} kcal, logged from the chat'
    )
)
def then_diary_breakfast(chat, grams, name, kcal):
    (entry,) = chat.entries()
    assert (entry.food_name_snapshot, entry.grams, entry.meal_slot) == (name, grams, "desayuno")
    assert entry.kcal == pytest.approx(kcal)
    assert entry.log_date == today()
    assert entry.entry_source == "mcp"


@then("the chat gets that entry's id back")
def then_id_back(chat):
    (entry,) = chat.entries()
    assert chat.content()["logged"][0]["id"] == entry.id


@when(P('the chat logs "{name:Q}" with no amount'))
def when_log_no_amount(chat, name):
    chat.log([{"name": name}])


@then(P('the diary has {grams:g} g of "{name:Q}"'))
def then_diary_has(chat, grams, name):
    mine = [e for e in chat.entries() if e.entry_source == "mcp"]
    assert [(e.food_name_snapshot, e.grams) for e in mine] == [(name, grams)]


@when(P('the chat logs {grams:g} g of "{first:Q}", {pan:g} g of "{second:Q}" and 1 "{third:Q}"'))
def when_log_three(chat, grams, first, pan, second, third):
    chat.log(
        [
            {"name": first, "grams": grams},
            {"name": second, "grams": pan},
            {"name": third, "pieces": 1},
        ]
    )


@then(P('the diary has only the "{name:Q}"'))
def then_only(chat, name):
    assert [e.food_name_snapshot for e in chat.entries()] == [name]
    assert [x["food"] for x in chat.content()["logged"]] == [name]


def _unresolved(chat, text):
    return next(u for u in chat.content()["unresolved"] if u["text"] == text)


@then(P('"{text:Q}" comes back as ambiguous with "{a:Q}" and "{b:Q}" as candidates'))
def then_ambiguous(chat, text, a, b):
    line = _unresolved(chat, text)
    assert line["status"] == "ambiguous"
    assert {c["name"] for c in line["candidates"]} == {a, b}


@then(P('"{text:Q}" comes back as missing'))
def then_missing(chat, text):
    assert _unresolved(chat, text)["status"] == "missing"


@then(P('the chat can log "{text:Q}" in a new call by the id of the candidate it picks'))
def then_log_by_id(chat, text):
    picked = _unresolved(chat, text)["candidates"][0]
    chat.log([{"food_id": picked["id"], "grams": 60}])
    assert [x["food"] for x in chat.content()["logged"]] == [picked["name"]]


@then(P('nothing is logged and "{text:Q}" comes back asking for an amount'))
def then_asks_amount(chat, text):
    assert chat.entries() == []
    assert _unresolved(chat, text)["status"] == "needs_amount"


@when(P('the chat logs "{name:Q}" by its id with no amount'))
def when_log_by_id_no_amount(chat, name):
    chat.log([{"food_id": chat.foods[name]["id"]}])


@when(P('the chat logs {pieces:g} pieces of "{name:Q}"'))
def when_log_pieces(chat, pieces, name):
    chat.amount = f"{pieces:g}"
    chat.log([{"name": name, "pieces": pieces}])


@when(P('the chat logs {grams:g} g of "{name:Q}" that is not among my foods'))
def when_log_unknown(chat, grams, name):
    chat.amount = f"{grams:g}"
    chat.log([{"name": name, "grams": grams}])


@then("nothing is logged and no food is created")
def then_no_food(chat):
    assert chat.entries() == []

    async def count(session):
        return await session.scalar(select(func.count()).select_from(Food))

    assert chat.db(count) == 0


@given(P('the chat logged {grams:g} g of "{name:Q}" with request id "{rid:Q}"'))
def given_logged_rid(chat, grams, name, rid):
    chat.log([{"name": name, "grams": grams}], request_id=rid)
    chat.first = chat.content()


@when(P('the chat logs {grams:g} g of "{name:Q}" with request id "{rid:Q}" again'))
@when(P('the chat logs {grams:g} g of "{name:Q}" with request id "{rid:Q}"'))
def when_log_rid(chat, grams, name, rid):
    chat.log([{"name": name, "grams": grams}], request_id=rid)


@then(P('the diary has {grams:g} g of "{name:Q}" once'))
def then_once(chat, grams, name):
    assert [(e.food_name_snapshot, e.grams) for e in chat.entries()] == [(name, grams)]


@then("the chat gets the same entry id as the first time")
def then_same_id(chat):
    assert chat.content()["logged"][0]["id"] == chat.first["logged"][0]["id"]


@then(P('the chat is told request id "{rid:Q}" was already used for another request'))
def then_rid_used(chat, rid):
    message = chat.error()
    assert rid in message and "another request" in message


@then("today's breakfast in the plan is answered with that entry")
def then_plan_answered(chat):
    row = _breakfast_row(chat)
    assert (row.status, row.log_entry_id) == ("swapped", chat.entry_id)


# --- Undo -----------------------------------------------------------------------


@given(P('the chat logged {grams:g} g of "{name:Q}"'))
def given_chat_logged(chat, grams, name):
    chat.log([{"name": name, "grams": grams}])
    chat.entry_id = chat.content()["logged"][0]["id"]


@given(P('client "{client_id:Q}" logged {grams:g} g of "{name:Q}"'))
def given_other_logged(chat, client_id, grams, name):
    chat.log([{"name": name, "grams": grams}], client_id=client_id)
    chat.entry_id = chat.content()["logged"][0]["id"]


@given(P('I in the app logged {grams:g} g of "{name:Q}"'))
def given_app_logged(chat, grams, name):
    chat.log_in_app(name, grams)


@when("the chat undoes that entry")
@when("the chat tries to undo that entry")
def when_undo(chat):
    chat.undo([chat.entry_id])


@given(P('the chat undid that entry with request id "{rid:Q}"'))
def given_undid(chat, rid):
    chat.undo([chat.entry_id], request_id=rid)
    chat.first = chat.content()


@when(P('the chat undoes that entry with request id "{rid:Q}" again'))
def when_undo_again(chat, rid):
    chat.undo([chat.entry_id], request_id=rid)


@then("the chat gets the same answer as the first time")
def then_same_answer(chat):
    assert chat.content() == chat.first


@then("the diary no longer has it")
def then_gone(chat):
    assert chat.content()["undone"] == [chat.entry_id]
    assert chat.entries() == []


@then("today's breakfast in the plan has no answer again")
def then_plan_unanswered(chat):
    row = _breakfast_row(chat)
    assert (row.status, row.log_entry_id) == (None, None)


@then("the chat is told it can only undo what it logged")
def then_only_own(chat):
    assert "only undo what this chat logged" in chat.error()


@then("the entry is still in the diary")
def then_still_there(chat):
    assert [e.id for e in chat.entries()] == [chat.entry_id]


# --- Feedback -------------------------------------------------------------------


@when(P('the chat reports a {kind} on {tool} wanting "{intent:Q}" with the example "{example:Q}"'))
def when_report(chat, kind, tool, intent, example):
    chat.report(kind, tool, intent, example)


@then(P("a new {kind} is kept with that example, the tool and the client it came from"))
def then_kept_full(chat, kind):
    (note,) = chat.feedback()
    assert (note.kind, note.status, note.client_id) == (kind, "new", "claude")
    assert note.tool in ("log_food", "get_day")
    assert note.example
    assert chat.content()["id"] == note.id


@then(P("a new {kind} is kept"))
def then_kept(chat, kind):
    (note,) = chat.feedback()
    assert (note.kind, note.status) == (kind, "new")


@when(P("the chat reports a gap with an example of {length:d} characters"))
def when_report_long(chat, length):
    chat.report("gap", "log_food", "log a meal", "x" * length)


@then("the chat is told the example is too long")
def then_too_long(chat):
    message = chat.error()
    assert "example" in message and "300" in message


@then("no note is kept")
def then_no_note(chat):
    assert chat.feedback() == []


@given(P('the chat reported a gap on {tool} wanting "{intent:Q}"'))
def given_reported(chat, tool, intent):
    chat.report("gap", tool, intent, "first time")


@when(P('the chat reports a gap on {tool} wanting "{intent:Q}" again'))
def when_report_again(chat, tool, intent):
    chat.report("gap", tool, intent, "second time")


@then(P("there is 1 gap about it, seen {times:d} times"))
def then_one_gap(chat, times):
    (note,) = chat.feedback()
    assert (note.kind, note.occurrences) == ("gap", times)


@then(P('a signal on {tool} is kept saying "{name:Q}" was missing'))
def then_signal(chat, tool, name):
    (note,) = chat.feedback()
    assert (note.kind, note.tool, note.client_id) == ("signal", tool, "claude")
    assert name in note.detail and "missing" in note.detail


@then(P('a signal on {tool} is kept saying "{name:Q}" has no weight per piece'))
def then_signal_no_portion(chat, tool, name):
    (note,) = chat.feedback()
    assert (note.kind, note.tool) == ("signal", tool)
    assert note.detail == f'no weight per piece: "{name}"'


@then("the signal does not keep the amount")
def then_no_amount(chat):
    (note,) = chat.feedback()
    texts = " ".join(t for t in (note.intent, note.detail, note.example) if t)
    assert chat.amount not in texts


@when(P('the chat logs {grams:g} g of "{name:Q}" twice with different request ids'))
def when_log_twice(chat, grams, name):
    chat.log([{"name": name, "grams": grams}])
    chat.log([{"name": name, "grams": grams}])


@then(P('there is 1 signal about "{name:Q}", seen {times:d} times'))
def then_one_signal(chat, name, times):
    (note,) = chat.feedback()
    assert (note.kind, note.occurrences) == ("signal", times)


@given(P("a gap rejected {old:d} days ago and a gap still new from {older:d} days ago"))
def given_old_notes(chat, old, older):
    now = datetime.now(UTC)

    async def add(session):
        common = dict(user_id=chat.user_id, client_id="claude", kind="gap", tool="log_food")
        session.add(
            McpFeedback(
                **common,
                intent="rejected one",
                fingerprint="a",
                status="rejected",
                resolution="not worth it",
                resolved_at=now - timedelta(days=old),
            )
        )
        session.add(
            McpFeedback(
                **common,
                intent="still new",
                fingerprint="b",
                created_at=now - timedelta(days=older),
                last_seen_at=now - timedelta(days=older),
            )
        )

    chat.db(add)


@when("the chat reports any note")
def when_any_note(chat):
    chat.report("idea", "get_day", "something else", "an example")


@then("the rejected gap is gone and the new one is kept")
def then_retention(chat):
    intents = [n.intent for n in chat.feedback()]
    assert "rejected one" not in intents
    assert "still new" in intents


# --- Grants for reading, and reading that writes nothing --------------------------


@given(P("my kcal target is {kcal:g} and today's target has not been frozen yet"))
def given_target(chat, kcal):
    async def put(session):
        user = await session.get(User, chat.user_id)
        user.objetivo_kcal = kcal

    chat.db(put)


@then(P("the day's target is {kcal:g} kcal"))
def then_target(chat, kcal):
    assert chat.content()["target_kcal"] == kcal


@then("no daily target has been stored")
def then_no_frozen_target(chat):
    async def count(session):
        return await session.scalar(select(func.count()).select_from(DailyTarget))

    assert chat.db(count) == 0


@when(P('the chat reads today as client "{client_id:Q}"'))
def when_read_as(chat, client_id):
    chat.call("get_day", client_id=client_id)


@when(P('the chat searches foods for "{text:Q}" as client "{client_id:Q}"'))
def when_search_as(chat, text, client_id):
    chat.call("search_foods", client_id=client_id, text=text)


@when(P('the chat reports a gap as client "{client_id:Q}"'))
def when_report_as(chat, client_id):
    chat.call(
        "report_feedback",
        client_id=client_id,
        kind="gap",
        tool="get_day",
        intent="read my day",
        example="no grant",
    )


@then(P('the chat is told reading is not granted to client "{client_id:Q}"'))
def then_read_not_granted(chat, client_id):
    message = chat.error()
    assert "reading is not granted" in message and client_id in message


@when("the chat undoes each of them with its own request id")
def when_undo_each(chat):
    for entry_id in chat.logged_ids:
        chat.undo([entry_id])
        assert chat.content()["undone"] == [entry_id]


# --- Daily use --------------------------------------------------------------------


@when("the chat connects")
def when_connects(chat):
    chat.result = chat.rpc(
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    )


@then("Fitit tells it to announce what it will log before logging")
def then_announce(chat):
    instructions = chat.result["instructions"]
    assert "preview_food" in instructions
    assert "announce" in instructions.lower()


@then("to keep its replies short enough to be heard")
def then_short(chat):
    assert "heard" in chat.result["instructions"]


@when(P('the chat previews {grams:g} g of "{name:Q}" for breakfast'))
def when_preview(chat, grams, name):
    chat.call("preview_food", items=[{"name": name, "grams": grams}], meal_slot="desayuno")


@then(P('the preview has {grams:g} g of "{name:Q}" for breakfast, {kcal:g} kcal, with its food id'))
def then_preview_line(chat, grams, name, kcal):
    (line,) = chat.content()["lines"]
    assert (line["food"], line["grams"], line["meal"]) == (name, grams, "desayuno")
    assert line["kcal"] == pytest.approx(kcal)
    assert line["food_id"] == chat.foods[name]["id"]


def _day_so_far(chat, kcal, left):
    day = chat.content()["day"]
    assert day["date"] == today().isoformat()
    assert day["kcal"] == pytest.approx(kcal)
    assert day["remaining_kcal"] == pytest.approx(left)


@then(P("with it today would total {kcal:g} kcal, {left:g} kcal left"))
def then_preview_day(chat, kcal, left):
    _day_so_far(chat, kcal, left)


@then(P("the chat is told today totals {kcal:g} kcal, {left:g} kcal left"))
def then_logged_day(chat, kcal, left):
    _day_so_far(chat, kcal, left)


@when(P('the chat logs {grams:g} g of "{name:Q}" for {slot} {days:d} day ago'))
def when_log_past(chat, grams, name, slot, days):
    chat.call(
        "log_food",
        request_id=uuid.uuid4().hex,
        items=[{"name": name, "grams": grams}],
        meal_slot=SLOTS[slot],
        day=(today() - timedelta(days=days)).isoformat(),
    )


@then(P('the diary has {grams:g} g of "{name:Q}" for {slot} {days:d} day ago'))
def then_diary_past(chat, grams, name, slot, days):
    (entry,) = chat.entries()
    assert (entry.food_name_snapshot, entry.grams, entry.meal_slot) == (name, grams, SLOTS[slot])
    assert entry.log_date == today() - timedelta(days=days)


@then(P("the chat is told it can only log from {days:d} days ago to today"))
def then_day_refused(chat, days):
    assert f"from {days} days ago to today" in chat.error()


@given(P('I shop at "{shops:Q}"'))
def given_shops(chat, shops):
    resp = chat.web.patch("/api/targets", json={"shops": shops.split(",")})
    assert resp.status_code == 200, resp.text


@then(P('nothing is logged and "{text:Q}" comes back as ambiguous'))
def then_nothing_ambiguous(chat, text):
    assert chat.entries() == []
    (line,) = [u for u in chat.content()["unresolved"] if u["text"] == text]
    assert line["status"] == "ambiguous"


@given(P('catalogue foods "{name:Q}" from "{first:Q}" and from "{second:Q}"'))
def given_branded(chat, name, first, second):
    async def add(session):
        for brand in (first, second):
            session.add(
                Food(
                    user_id=None,
                    name=name,
                    name_folded=fold_exercise_name(name),
                    brand=brand,
                    brand_folded=fold_exercise_name(brand),
                    source="off",
                    source_ref=f"ean-{brand}",
                    kcal_100g=46,
                )
            )

    chat.db(add)


@when(P('the chat logs {grams:g} g of "{name:Q}" of the brand "{brand:Q}"'))
def when_log_brand(chat, grams, name, brand):
    chat.log([{"name": name, "brand": brand, "grams": grams}])


@then(P('the diary has {grams:g} g of the "{brand:Q}" one'))
def then_diary_brand(chat, grams, brand):
    (entry,) = chat.entries()
    assert entry.grams == grams

    async def brand_of(session):
        return (await session.get(Food, entry.food_id)).brand

    assert chat.db(brand_of) == brand


@then(P('nothing is logged and "{text:Q}" comes back as missing'))
def then_nothing_missing(chat, text):
    assert chat.entries() == []
    assert _unresolved(chat, text)["status"] == "missing"


@then(P('its candidates say their brands "{first:Q}" and "{second:Q}"'))
def then_candidate_brands(chat, first, second):
    (line,) = chat.content()["unresolved"]
    assert {c["brand"] for c in line["candidates"]} == {first, second}


# --- Estimated amounts ------------------------------------------------------------


@then("Fitit tells it to mark an amount it estimated and not to ask for it")
def then_estimate_instructions(chat):
    instructions = chat.result["instructions"]
    assert "estimated" in instructions
    assert "≈" in instructions
    assert "an amount you had to estimate" not in instructions


@when(P('the chat logs an estimated {grams:g} g of "{name:Q}"'))
def when_log_estimated(chat, grams, name):
    chat.log([{"name": name, "grams": grams, "estimated": True}])
    chat.entry_id = chat.content()["logged"][0]["id"]


@then(P('the diary has {grams:g} g of "{name:Q}" marked as estimated'))
def then_diary_estimated(chat, grams, name):
    (entry,) = chat.entries()
    assert (entry.food_name_snapshot, entry.grams) == (name, grams)
    # La misma marca que lo comido fuera: la app lo pinta «~300 g · estimado».
    assert entry.entry_source == "estimated"
    assert entry.mcp_operation_id is not None


@then("reading today, that entry says it is estimated and logged from the chat")
def then_read_estimated(chat):
    chat.call("get_day")
    (entry,) = chat.content()["entries"]
    assert (entry["estimated"], entry["from_chat"]) == (True, True)


@then("reading today, that entry is not estimated")
def then_read_not_estimated(chat):
    chat.call("get_day")
    (entry,) = chat.content()["entries"]
    assert entry["estimated"] is False


@then("the chat can undo it")
def then_can_undo(chat):
    chat.undo([chat.entry_id])
    assert chat.content()["undone"] == [chat.entry_id]
    assert chat.entries() == []


@when(P('the chat previews an estimated {grams:g} g of "{name:Q}"'))
def when_preview_estimated(chat, grams, name):
    chat.call("preview_food", items=[{"name": name, "grams": grams, "estimated": True}])


@then(P('the preview line for "{name:Q}" says it is estimated'))
def then_preview_estimated(chat, name):
    (line,) = chat.content()["lines"]
    assert (line["food"], line["estimated"]) == (name, True)


@when(P('the chat logs "{name:Q}" marked estimated with no amount'))
def when_log_estimated_no_amount(chat, name):
    chat.log([{"name": name, "estimated": True}])


@then("the chat is told an estimate needs grams or pieces")
def then_estimate_needs_amount(chat):
    assert "estimated needs grams or pieces" in chat.error()


# --- Correcting an entry ----------------------------------------------------------


@then("Fitit tells it to correct an entry with edit_entry")
def then_edit_instructions(chat):
    assert "edit_entry" in chat.result["instructions"]


@given(P('the chat logged an estimated {grams:g} g of "{name:Q}"'))
def given_logged_estimated(chat, grams, name):
    when_log_estimated(chat, grams, name)


@given(P('I logged {grams:g} g of "{name:Q}" {days:d} days ago in the app'))
def given_logged_days_ago(chat, grams, name, days):
    day = today() - timedelta(days=days)
    chat.log_in_app(name, grams, logged_at=f"{day.isoformat()}T12:00:00+01:00")


@given(P('"{name:Q}" is corrected in the app to {kcal:g} kcal per 100 g'))
def given_food_corrected(chat, name, kcal):
    resp = chat.web.patch(f"/api/foods/{chat.foods[name]['id']}", json={"kcal_100g": kcal})
    assert resp.status_code == 200, resp.text


@given(P('a food "{name:Q}" with {kcal:g} kcal per 100 g and a piece of {grams:g} g'))
def given_food_piece(chat, name, kcal, grams):
    resp = chat.web.post(
        "/api/foods",
        json={"name": name, "kcal_100g": kcal, "portions": [{"label": "unidad", "grams": grams}]},
    )
    assert resp.status_code == 201, resp.text
    chat.foods[name] = resp.json()


def _edit(chat, entry_id=None, request_id=None, **change):
    return chat.call(
        "edit_entry",
        request_id=request_id or uuid.uuid4().hex,
        entry_id=entry_id if entry_id is not None else chat.entry_id,
        **change,
    )


@when(P("the chat corrects that entry to {grams:g} g"))
def when_edit_grams(chat, grams):
    _edit(chat, grams=grams)


@when(P("the chat corrects that entry to {pieces:g} pieces"))
def when_edit_pieces(chat, pieces):
    _edit(chat, pieces=pieces)


@given(P('I logged {count:g} "{measure:Q}" of "{name:Q}" today in the app'))
def given_logged_measure_in_app(chat, count, measure, name):
    resp = chat.web.post(
        "/api/food-log",
        json={
            "food_id": chat.foods[name]["id"],
            "measure": measure,
            "quantity": count,
            "logged_at": now_iso(),
        },
    )
    assert resp.status_code == 201, resp.text
    chat.entry_id = resp.json()["id"]


@when(P("the chat corrects that entry to {count:g} of its measure"))
def when_edit_count(chat, count):
    _edit(chat, measure_count=count)


@when(P('the chat corrects that entry to the "{size:Q}" size'))
def when_edit_size(chat, size):
    _edit(chat, measure_size=size)


@when(P("the chat corrects that entry to {grams:g} g and {count:g} of its measure at once"))
def when_edit_grams_and_count(chat, grams, count):
    _edit(chat, grams=grams, measure_count=count)


@then(P('the chat is told the entry is {count:g} "{measure:Q}" and was {before:g} "{was:Q}" before'))
def then_told_measure_before(chat, count, measure, before, was):
    content = chat.content()
    assert (content["entry"]["measure"], content["entry"]["measure_count"]) == (measure, count)
    assert (content["before"]["measure"], content["before"]["measure_count"]) == (was, before)


@then(P('the chat is told the entry is {count:g} "{measure:Q}", {size}'))
def then_told_measure_size(chat, count, measure, size):
    entry = chat.content()["entry"]
    assert (entry["measure"], entry["measure_count"], entry["measure_size"]) == (
        measure,
        count,
        size,
    )


@then("the chat is told the entry has no measure to count")
def then_no_measure_to_count(chat):
    assert "no measure" in chat.error()


@then("the chat is told to give one amount")
def then_one_amount(chat):
    assert "only one" in chat.error()


@when(P("the chat corrects entry {entry_id:d} to {grams:g} g"))
def when_edit_other(chat, entry_id, grams):
    _edit(chat, entry_id=entry_id, grams=grams)


@when(P("the chat moves that entry to {slot} {days:d} day ago"))
@when(P("the chat moves that entry to {slot} {days:d} days ago"))
def when_move(chat, slot, days):
    _edit(chat, meal_slot=SLOTS[slot], day=(today() - timedelta(days=days)).isoformat())


@when("the chat takes that entry out of its meal")
def when_unslot(chat):
    _edit(chat, clear_meal_slot=True)


@when("the chat moves that entry to dinner and out of its meal at once")
def when_slot_and_unslot(chat):
    _edit(chat, meal_slot="cena", clear_meal_slot=True)


@then(P('the diary has {grams:g} g of "{name:Q}" in no meal'))
def then_no_meal(chat, grams, name):
    (entry,) = chat.entries()
    assert (entry.food_name_snapshot, entry.grams, entry.meal_slot) == (name, grams, None)
    assert chat.content()["entry"]["meal"] is None


@then("the chat is told it was for breakfast before")
def then_was_breakfast(chat):
    assert chat.content()["before"]["meal"] == "desayuno"


@then("the chat is told to give a meal or no meal, not both")
def then_slot_or_not(chat):
    assert "meal_slot or clear_meal_slot, not both" in chat.error()


@given(P('the chat corrected that entry to {grams:g} g with request id "{rid:Q}"'))
def given_edited_rid(chat, grams, rid):
    _edit(chat, request_id=rid, grams=grams)
    chat.first = chat.content()


@when(P('the chat corrects that entry to {grams:g} g with request id "{rid:Q}" again'))
def when_edit_rid(chat, grams, rid):
    _edit(chat, request_id=rid, grams=grams)


@when("the chat corrects that entry with nothing to change")
def when_edit_nothing(chat):
    _edit(chat)


@then(P('the diary has {grams:g} g of "{name:Q}" at {kcal:g} kcal, not estimated'))
def then_diary_corrected(chat, grams, name, kcal):
    (entry,) = chat.entries()
    assert (entry.food_name_snapshot, entry.grams) == (name, grams)
    assert entry.kcal == pytest.approx(kcal)
    assert entry.entry_source != "estimated"
    read = chat.content()["entry"]
    assert (read["grams"], read["estimated"]) == (grams, False)


@then(P('the diary still has {grams:g} g of "{name:Q}"'))
def then_diary_still(chat, grams, name):
    assert [(e.food_name_snapshot, e.grams) for e in chat.entries()] == [(name, grams)]


@then(P("the chat is told it was {grams:g} g before"))
def then_before(chat, grams):
    assert chat.content()["before"]["grams"] == grams


@then(P("the chat is told today totals {kcal:g} kcal"))
def then_day_total(chat, kcal):
    assert chat.content()["day"]["kcal"] == pytest.approx(kcal)


@then(P('the chat is told "{name:Q}" has no weight per piece'))
def then_no_piece(chat, name):
    error = chat.error()
    assert "no weight per piece" in error and name in error


@then(P("the chat is told it can only correct from {days:d} days ago to today"))
def then_edit_window(chat, days):
    assert f"can only correct entries from {days} days ago to today" in chat.error()


@then("the chat is told there is nothing to change")
def then_nothing_to_change(chat):
    assert "nothing to change" in chat.error()


@then(P("the chat is told entry {entry_id:d} is not in this diary"))
def then_not_in_diary(chat, entry_id):
    assert f"entry {entry_id} is not in this diary" in chat.error()


# --- New foods from the chat ------------------------------------------------------


@then("Fitit tells it to create a missing food with create_food and its source")
def then_create_instructions(chat):
    instructions = chat.result["instructions"]
    assert "create_food" in instructions and "source" in instructions


def _create(chat, name, kcal, source, *, brand=None, protein=None, fat=None, carbs=None,
            piece=None, request_id=None, confirmed=False, package=None):
    args = {
        "request_id": request_id or uuid.uuid4().hex,
        "name": name,
        "kcal_100g": kcal,
        "source": source,
        # Los escenarios de antes del paso 3 no hablan de la clase de fuente:
        # una URL es la web del súper y lo demás, la etiqueta.
        "source_kind": "supermarket" if source.startswith("http") else "label",
    }
    if confirmed:
        args["user_confirmed"] = True
    for key, value in (
        ("brand", brand),
        ("protein_100g", protein),
        ("fat_100g", fat),
        ("carbs_100g", carbs),
        ("piece_grams", piece),
        ("package_grams", package),
    ):
        if value is not None:
            args[key] = value
    chat.call("create_food", **args)
    if not chat.result["isError"]:
        chat.new_food_id = chat.content()["id"]


@when(
    P(
        'the chat creates "{name:Q}" by "{brand:Q}" with {kcal:g} kcal, {protein:g} g protein, '
        '{fat:g} g fat and {carbs:g} g carbs per 100 g from "{source:Q}"'
    )
)
def when_create_full(chat, name, brand, kcal, protein, fat, carbs, source):
    _create(chat, name, kcal, source, brand=brand, protein=protein, fat=fat, carbs=carbs)


@given(P('the chat created "{name:Q}" by "{brand:Q}" with {kcal:g} kcal per 100 g from "{source:Q}"'))
@when(P('the chat creates "{name:Q}" by "{brand:Q}" with {kcal:g} kcal per 100 g from "{source:Q}"'))
def when_create(chat, name, brand, kcal, source):
    _create(chat, name, kcal, source, brand=brand)


@given(
    P(
        'the chat created "{name:Q}" by "{brand:Q}" with {kcal:g} kcal per 100 g '
        'from "{source:Q}", confirmed by me'
    )
)
@when(
    P(
        'the chat creates "{name:Q}" by "{brand:Q}" with {kcal:g} kcal per 100 g '
        'from "{source:Q}", confirmed by me'
    )
)
def when_create_confirmed(chat, name, brand, kcal, source):
    _create(chat, name, kcal, source, brand=brand, confirmed=True)


@then("Fitit tells it to show the figures and their source and wait for the user's OK before create_food")
def then_ask_before_create(chat):
    instructions = chat.result["instructions"]
    assert "user_confirmed" in instructions
    assert "wait for" in instructions.lower()


@then("the chat gets the new food's id, not provisional")
def then_new_food_reviewed(chat):
    food = chat.content()
    assert isinstance(food["id"], int)
    assert food["provisional"] is False


@then(P('in the app "{name:Q}" says it came from "{source:Q}"'))
def then_app_source(chat, name, source):
    assert _app_food(chat, name)["source_note"] == source


@given(
    P(
        'the chat created "{name:Q}" by "{brand:Q}" with {kcal:g} kcal per 100 g '
        'from "{source:Q}" with request id "{rid:Q}"'
    )
)
def given_created_with_id(chat, name, brand, kcal, source, rid):
    _create(chat, name, kcal, source, brand=brand, request_id=rid)
    chat.first = chat.content()


@when(
    P(
        'the chat creates "{name:Q}" by "{brand:Q}" with {kcal:g} kcal per 100 g '
        'from "{source:Q}" with request id "{rid:Q}" again'
    )
)
def when_create_again(chat, name, brand, kcal, source, rid):
    _create(chat, name, kcal, source, brand=brand, request_id=rid)


@when(
    P(
        'the chat creates "{name:Q}" with {kcal:g} kcal per 100 g and a piece of {piece:g} g '
        'from "{source:Q}"'
    )
)
def when_create_piece(chat, name, kcal, piece, source):
    _create(chat, name, kcal, source, piece=piece)


@then("the chat gets the new food's id, marked provisional")
def then_new_food(chat):
    food = chat.content()
    assert isinstance(food["id"], int)
    assert food["provisional"] is True


def _app_food(chat, name):
    resp = chat.web.get("/api/foods", params={"q": name})
    assert resp.status_code == 200, resp.text
    (food,) = [f for f in resp.json() if f["name"] == name]
    return food


@then(
    P('in the app "{name:Q}" is mine, needs review and says it came from "{source:Q}"')
)
def then_app_provisional(chat, name, source):
    food = _app_food(chat, name)
    assert food["is_mine"] is True
    assert food["needs_review"] is True
    assert food["source_note"] == source


@then(P('in the app "{name:Q}" has {kcal:g} kcal and unknown protein, fat and carbs'))
def then_app_unknown(chat, name, kcal):
    food = _app_food(chat, name)
    assert food["kcal_100g"] == kcal
    assert (food["protein_100g"], food["fat_100g"], food["carbs_100g"]) == (None, None, None)


@when(P("the chat logs {grams:g} g of the new food by its id"))
def when_log_new(chat, grams):
    chat.log([{"food_id": chat.new_food_id, "grams": grams}])


@when(P("the chat logs {pieces:g} pieces of the new food by its id"))
def when_log_new_pieces(chat, pieces):
    chat.log([{"food_id": chat.new_food_id, "pieces": pieces}])


@then(P('the diary has {grams:g} g of the new food "{name:Q}" at {kcal:g} kcal'))
def then_diary_new(chat, grams, name, kcal):
    (logged,) = chat.content()["logged"]
    assert (logged["food"], logged["grams"]) == (name, grams)
    assert logged["kcal"] == pytest.approx(kcal)
    (entry,) = chat.entries()
    assert entry.food_id == chat.new_food_id


@then(P('the first result is "{name:Q}", marked as mine and provisional'))
def then_first_provisional(chat, name):
    first = chat.content()["foods"][0]
    assert (first["name"], first["mine"], first["provisional"]) == (name, True, True)


@then(P('the first result is "{name:Q}", marked as mine and not provisional'))
def then_first_not_provisional(chat, name):
    first = chat.content()["foods"][0]
    assert (first["name"], first["mine"], first["provisional"]) == (name, True, False)


@then("the chat is told the kcal do not match the macros")
def then_kcal_mismatch(chat):
    assert "do not match the macros" in chat.error()


def _foods_named(chat, name):
    async def read(session):
        rows = await session.scalars(
            select(Food).where(
                Food.user_id == chat.user_id, Food.name_folded == fold_exercise_name(name)
            )
        )
        return list(rows)

    return chat.db(read)


@then("no food has been created")
def then_no_food_created(chat):
    async def count(session):
        return await session.scalar(
            select(func.count()).select_from(Food).where(Food.user_id == chat.user_id)
        )

    assert chat.db(count) == 0


@then("the chat is told it already exists, with its food id")
def then_exists(chat):
    error = chat.error()
    assert "already" in error and str(chat.new_food_id) in error


@then(P('there is {count:d} food "{name:Q}"'))
def then_count_foods(chat, count, name):
    assert len(_foods_named(chat, name)) == count


@given(P('I confirm "{name:Q}" in the app'))
@when(P('I confirm "{name:Q}" in the app'))
def when_confirm(chat, name):
    resp = chat.web.post(f"/api/foods/{chat.new_food_id}/confirm")
    assert resp.status_code == 200, resp.text


@when(P('I correct the kcal to {kcal:g} of "{name:Q}" in the app'))
def when_correct_kcal(chat, kcal, name):
    resp = chat.web.patch(f"/api/foods/{chat.new_food_id}", json={"kcal_100g": kcal})
    assert resp.status_code == 200, resp.text
    chat.app_result = resp.json()


@given(P("the chat logged {grams:g} g of the new food today"))
def given_logged_new_today(chat, grams):
    chat.log([{"food_id": chat.new_food_id, "grams": grams}])
    chat.content()


@given(P("the chat logged {grams:g} g of the new food {days:d} days ago"))
def given_logged_new_days_ago(chat, grams, days):
    chat.call(
        "log_food",
        request_id=uuid.uuid4().hex,
        items=[{"food_id": chat.new_food_id, "grams": grams}],
        day=(today() - timedelta(days=days)).isoformat(),
    )
    chat.content()


@when("I read today in the app")
def when_read_today_app(chat):
    resp = chat.web.get("/api/food-log", params={"date": today().isoformat()})
    assert resp.status_code == 200, resp.text
    chat.app_result = resp.json()


@then(P('the day marks "{name:Q}" as provisional'))
def then_day_marks(chat, name):
    assert chat.app_result["provisional_food_ids"] == [chat.new_food_id]
    (entry,) = chat.app_result["entries"]
    assert (entry["food_name"], entry["food_id"]) == (name, chat.new_food_id)


@then("the day marks no food as provisional")
def then_day_marks_none(chat):
    assert chat.app_result["provisional_food_ids"] == []


@then(P("the app is told {count:d} entries were redone"))
def then_redone(chat, count):
    assert chat.app_result["recomputed"] == count


@then("the app is told no entries were redone")
def then_none_redone(chat):
    assert chat.app_result["recomputed"] is None


def _kcal_on(chat, name, day):
    (entry,) = [
        e for e in chat.entries() if e.food_name_snapshot == name and e.log_date == day
    ]
    return entry.kcal


@then(P('the diary has "{name:Q}" at {a:g} kcal today and {b:g} kcal {days:d} days ago'))
def then_diary_kcal_two(chat, name, a, b, days):
    assert _kcal_on(chat, name, today()) == pytest.approx(a)
    assert _kcal_on(chat, name, today() - timedelta(days=days)) == pytest.approx(b)


@then(P('the diary has "{name:Q}" at {kcal:g} kcal today'))
def then_diary_kcal_today(chat, name, kcal):
    assert _kcal_on(chat, name, today()) == pytest.approx(kcal)


@then(P('the diary has "{name:Q}" at {kcal:g} kcal {days:d} days ago'))
def then_diary_kcal_ago(chat, name, kcal, days):
    assert _kcal_on(chat, name, today() - timedelta(days=days)) == pytest.approx(kcal)


@then(P('in the app "{name:Q}" no longer needs review'))
def then_reviewed(chat, name):
    assert _app_food(chat, name)["needs_review"] is False


@then(P('the chat finds "{name:Q}" no longer provisional'))
def then_chat_reviewed(chat, name):
    chat.call("search_foods", text=name)
    first = chat.content()["foods"][0]
    assert (first["name"], first["provisional"]) == (name, False)


# --- House measures -----------------------------------------------------------------


@then(
    "Fitit tells it to log house measures with measure and never to ask the user to weigh "
    "or take photos"
)
def then_measure_instructions(chat):
    instructions = chat.result["instructions"]
    assert "measure_grams" in instructions
    assert "never ask the user to weigh" in instructions.lower()
    assert "photo" in instructions.lower()


def _measure_item(name, count, measure, each=None):
    item = {"name": name, "measure": measure, "count": count}
    if each is not None:
        item["measure_grams"] = each
    return item


@when(P('the chat logs {count:g} "{measure:Q}" of "{name:Q}"'))
def when_log_measure(chat, count, measure, name):
    chat.log([_measure_item(name, count, measure)])


@given(P('the chat logged {count:g} "{measure:Q}" of "{name:Q}", estimating {each:g} g each'))
@when(P('the chat logs {count:g} "{measure:Q}" of "{name:Q}", estimating {each:g} g each'))
def when_log_measure_estimating(chat, count, measure, name, each):
    chat.log([_measure_item(name, count, measure, each)])
    logged = chat.content()["logged"]
    if logged:
        chat.entry_id = logged[0]["id"]


@when(P('the chat previews {count:g} "{measure:Q}" of "{name:Q}", estimating {each:g} g each'))
def when_preview_measure(chat, count, measure, name, each):
    chat.call("preview_food", items=[_measure_item(name, count, measure, each)])


def _last_entry(chat):
    return max(chat.entries(), key=lambda e: e.id)


@then(P('the last entry is {grams:g} g of "{name:Q}", not estimated'))
def then_last_not_estimated(chat, grams, name):
    entry = _last_entry(chat)
    assert (entry.food_name_snapshot, entry.grams) == (name, grams)
    assert entry.entry_source != "estimated"


@then(P('the last entry is {grams:g} g of "{name:Q}", estimated'))
def then_last_estimated(chat, grams, name):
    entry = _last_entry(chat)
    assert (entry.food_name_snapshot, entry.grams, entry.entry_source) == (
        name,
        grams,
        "estimated",
    )


@then(P('the chat is told "{measure:Q}" of "{name:Q}" was kept as {grams:g} g'))
def then_measure_kept(chat, measure, name, grams):
    (logged,) = chat.content()["logged"]
    assert logged["food"] == name
    assert logged["kept_measure"] == {"label": measure, "grams": grams}


def _my_portions(chat, name):
    resp = chat.web.get(f"/api/foods/{chat.foods[name]['id']}")
    assert resp.status_code == 200, resp.text
    return {p["label"]: p["grams"] for p in resp.json()["portions"]}


@then(P('in the app "{name:Q}" has my portion "{label:Q}" of {grams:g} g'))
def then_app_portion(chat, name, label, grams):
    assert _my_portions(chat, name).get(label) == grams


@then(P('in the app "{name:Q}" has no portion "{label:Q}"'))
def then_app_no_portion(chat, name, label):
    assert label not in _my_portions(chat, name)


@given(P('I set my portion "{label:Q}" of "{name:Q}" to {grams:g} g in the app'))
def given_app_portion(chat, label, name, grams):
    resp = chat.web.post(
        f"/api/foods/{chat.foods[name]['id']}/portions", json={"label": label, "grams": grams}
    )
    assert resp.status_code == 201, resp.text


@then(P('the chat is told to estimate one "{measure:Q}" of "{name:Q}"'))
def then_estimate_measure(chat, measure, name):
    (unresolved,) = chat.content()["unresolved"]
    assert (unresolved["text"], unresolved["status"]) == (name, "needs_amount")
    assert f'one "{measure}"' in unresolved["hint"] and "measure_grams" in unresolved["hint"]


@then(P('the preview has an estimated {grams:g} g of "{name:Q}" that would keep "{measure:Q}"'))
def then_preview_keeps(chat, grams, name, measure):
    (line,) = chat.content()["lines"]
    assert (line["food"], line["grams"], line["estimated"]) == (name, grams, True)
    assert line["kept_measure"] == {"label": measure, "grams": grams}


# --- Correcting my house measures (#410) ---------------------------------------------


def _food_id(chat, name):
    """El id de un alimento del escenario: el mío por la app o uno del catálogo."""
    if name in chat.foods:
        return chat.foods[name]["id"]

    async def read(session):
        return await session.scalar(
            select(Food.id).where(Food.user_id.is_(None), Food.name == name)
        )

    return chat.db(read)


@given(P('a food "{name:Q}" with {kcal:g} kcal per 100 g and a portion "{label:Q}" of {grams:g} g'))
def given_food_with_portion(chat, name, kcal, label, grams):
    resp = chat.web.post(
        "/api/foods",
        json={"name": name, "kcal_100g": kcal, "portions": [{"label": label, "grams": grams}]},
    )
    assert resp.status_code == 201, resp.text
    chat.foods[name] = resp.json()


def _correct_measure(chat, measure, name, request_id=None, **change):
    return chat.call(
        "correct_measure",
        request_id=request_id or uuid.uuid4().hex,
        food_id=_food_id(chat, name),
        measure=measure,
        **change,
    )


@given(P('the chat corrected my "{measure:Q}" of "{name:Q}" to {grams:g} g'))
@when(P('the chat corrects my "{measure:Q}" of "{name:Q}" to {grams:g} g'))
def when_correct_measure(chat, measure, name, grams):
    _correct_measure(chat, measure, name, grams=grams)


@when(P('the chat corrects my "{measure:Q}" of "{name:Q}" to {grams:g} g twice with the same request_id'))
def when_correct_measure_twice(chat, measure, name, grams):
    rid = uuid.uuid4().hex
    first = _correct_measure(chat, measure, name, request_id=rid, grams=grams)
    second = _correct_measure(chat, measure, name, request_id=rid, grams=grams)
    assert first["structuredContent"] == second["structuredContent"]


@when(P('the chat forgets my "{measure:Q}" of "{name:Q}"'))
def when_forget_measure(chat, measure, name):
    _correct_measure(chat, measure, name, forget=True)


@when(P('the chat previews {count:g} "{measure:Q}" of "{name:Q}"'))
@when(P('the chat previews {count:g} "{measure:Q}" of "{name:Q}" without an estimate'))
def when_preview_kept_measure(chat, count, measure, name):
    # Por id, como anuncia el chat lo que va a apuntar: así vale también para
    # un alimento del catálogo, que por nombre podría casar con otro.
    item = {"food_id": _food_id(chat, name), "measure": measure, "count": count}
    chat.call("preview_food", items=[item])


@then(P('the preview has {grams:g} g of "{name:Q}", not estimated'))
def then_preview_not_estimated(chat, grams, name):
    (line,) = chat.content()["lines"]
    assert (line["food"], line["grams"], line["estimated"]) == (name, grams, False)
    assert line["kept_measure"] is None


def _says_ignored(line, each, measure, mine):
    assert line["grams"] == mine
    assert line["ignored_measure_grams"] == each
    note = line["measure_note"]
    assert f'"{measure}"' in note and "correct_measure" in note and "grams" in note
    assert f"{mine:g} g" in note


@then(P('the preview line says {each:g} g for one "{measure:Q}" was ignored for my {mine:g} g'))
def then_preview_ignored(chat, each, measure, mine):
    (line,) = chat.content()["lines"]
    _says_ignored(line, each, measure, mine)


@then(P('the logged line says {each:g} g for one "{measure:Q}" was ignored for my {mine:g} g'))
def then_logged_ignored(chat, each, measure, mine):
    (line,) = chat.content()["logged"]
    _says_ignored(line, each, measure, mine)


@then("the preview line ignored nothing")
def then_preview_ignored_nothing(chat):
    (line,) = chat.content()["lines"]
    assert line["ignored_measure_grams"] is None
    assert line["measure_note"] is None


@then(P('the preview has {grams:g} g of "{name:Q}", still estimated'))
def then_preview_still_estimated(chat, grams, name):
    (line,) = chat.content()["lines"]
    assert (line["food"], line["grams"], line["estimated"]) == (name, grams, True)
    assert line["kept_measure"] is None


@then(P('the chat is told my "{measure:Q}" of "{name:Q}" went from {before:g} g to {after:g} g'))
def then_measure_went(chat, measure, name, before, after):
    out = chat.content()
    assert (out["food"], out["measure"]) == (name, measure)
    assert (out["before"], out["grams"], out["mine"]) == (before, after, True)


@then(P('the chat is told my "{measure:Q}" of "{name:Q}" was {before:g} g and now has no weight'))
def then_measure_forgotten(chat, measure, name, before):
    out = chat.content()
    assert (out["food"], out["measure"]) == (name, measure)
    assert (out["before"], out["grams"], out["mine"]) == (before, None, False)


@then(P('the chat is told my "{measure:Q}" of "{name:Q}" was not kept and has no weight'))
def then_measure_not_kept(chat, measure, name):
    out = chat.content()
    assert (out["food"], out["measure"]) == (name, measure)
    assert (out["before"], out["grams"], out["mine"]) == (None, None, False)


@then(P('the chat is told "{measure:Q}" of "{name:Q}" now weighs the food\'s own {grams:g} g'))
def then_measure_falls_back(chat, measure, name, grams):
    out = chat.content()
    assert (out["food"], out["measure"]) == (name, measure)
    assert (out["before"], out["grams"], out["mine"]) == (350, grams, False)


@then(P('the chat is told "{measure:Q}" has a standard size'))
def then_measure_standard(chat, measure):
    error = chat.error()
    assert f'"{measure}"' in error and "standard size" in error


def _portion_rows(chat, name, owner):
    food_id = _food_id(chat, name)

    async def read(session):
        rows = await session.scalars(
            select(PortionRow).where(PortionRow.food_id == food_id, PortionRow.user_id == owner)
        )
        return [(p.label, p.grams) for p in rows]

    return chat.db(read)


@then(P('"{name:Q}" has {n:d} portion "{label:Q}" of mine, of {grams:g} g'))
def then_portion_rows(chat, name, n, label, grams):
    assert _portion_rows(chat, name, chat.user_id) == [(label, grams)] * n


@given(P('someone else keeps a "{label:Q}" of "{name:Q}" of {grams:g} g'))
def given_someone_else_portion(chat, label, name, grams):
    food_id = _food_id(chat, name)

    async def add(session):
        other = User(username="otra", password_hash=hash_password("x"))
        session.add(other)
        await session.flush()
        session.add(PortionRow(food_id=food_id, label=label, grams=grams, user_id=other.id))
        return other.id

    chat.other_user_id = chat.db(add)


@then(P('someone else\'s "{label:Q}" of "{name:Q}" still weighs {grams:g} g'))
def then_someone_else_portion(chat, label, name, grams):
    assert _portion_rows(chat, name, chat.other_user_id) == [(label, grams)]


@then(
    "Fitit tells it to correct a usual measure with correct_measure and to log a one-off in grams"
)
def then_correct_measure_instructions(chat):
    instructions = chat.result["instructions"]
    assert "correct_measure" in instructions
    assert "one-off" in instructions.lower() and "grams" in instructions


# --- The same as yesterday ----------------------------------------------------------


@then("Fitit tells it to repeat a meal by reading that day and logging the same food ids")
def then_repeat_instructions(chat):
    instructions = chat.result["instructions"]
    assert "same as yesterday" in instructions.lower()
    assert "food_id" in instructions


@given(P('I logged {grams:g} g of "{name:Q}" for breakfast {days:d} day ago in the app'))
def given_logged_breakfast_ago(chat, grams, name, days):
    moment = datetime.now(DIARY_TIMEZONE).replace(hour=9) - timedelta(days=days)
    chat.log_in_app(name, grams, slot="desayuno", logged_at=moment.isoformat())


@when("the chat reads yesterday and logs its breakfast again today")
def when_repeat_breakfast(chat):
    chat.call("get_day", day=(today() - timedelta(days=1)).isoformat())
    breakfast = [e for e in chat.content()["entries"] if e["meal"] == "desayuno"]
    chat.log(
        [{"food_id": e["food_id"], "grams": e["grams"]} for e in breakfast],
        meal_slot="desayuno",
    )


def _breakfast_on(chat, day):
    return [e for e in chat.entries() if e.log_date == day and e.meal_slot == "desayuno"]


@then(P('today\'s breakfast has {grams:g} g of "{name:Q}" at {kcal:g} kcal, logged from the chat'))
def then_today_breakfast(chat, grams, name, kcal):
    (entry,) = _breakfast_on(chat, today())
    assert (entry.food_name_snapshot, entry.grams, entry.entry_source) == (name, grams, "mcp")
    assert entry.kcal == pytest.approx(kcal)


@then(P('yesterday\'s breakfast still has {grams:g} g of "{name:Q}"'))
def then_yesterday_breakfast(chat, grams, name):
    (entry,) = _breakfast_on(chat, today() - timedelta(days=1))
    assert (entry.food_name_snapshot, entry.grams) == (name, grams)


# --- My weight ----------------------------------------------------------------------


@then("Fitit tells it to log the user's weight with log_weight and answer with the trend")
def then_weight_instructions(chat):
    instructions = chat.result["instructions"]
    assert "log_weight" in instructions and "trend" in instructions


def _civil_today():
    return datetime.now(DIARY_TIMEZONE).date()


@given(P("I weighed {kg:g} kg {days:d} days ago in the app"))
def given_weighed(chat, kg, days):
    day = _civil_today() - timedelta(days=days)
    resp = chat.web.post("/api/body-weight", json={"measured_on": day.isoformat(), "kg": kg})
    assert resp.status_code == 201, resp.text


@given(P("the chat logged my weight as {kg:g} kg"))
@when(P("the chat logs my weight as {kg:g} kg"))
def when_log_weight(chat, kg):
    chat.call("log_weight", request_id=uuid.uuid4().hex, kg=kg)


@when(P("the chat logs my weight as {kg:g} kg {days:d} days ago"))
def when_log_weight_ago(chat, kg, days):
    day = _civil_today() - timedelta(days=days)
    chat.call("log_weight", request_id=uuid.uuid4().hex, kg=kg, day=day.isoformat())


def _weigh_ins(chat):
    resp = chat.web.get("/api/body-weight")
    assert resp.status_code == 200, resp.text
    return {w["measured_on"]: w["kg"] for w in resp.json()}


@then(P("the app has a weigh-in of {kg:g} kg today"))
def then_weigh_in_today(chat, kg):
    assert _weigh_ins(chat)[_civil_today().isoformat()] == kg


@then(P("the app has a weigh-in of {kg:g} kg today and no other"))
def then_weigh_in_only(chat, kg):
    assert _weigh_ins(chat) == {_civil_today().isoformat(): kg}


@then(P("the app has a weigh-in of {kg:g} kg {days:d} days ago"))
def then_weigh_in_ago(chat, kg, days):
    day = _civil_today() - timedelta(days=days)
    assert _weigh_ins(chat) == {day.isoformat(): kg}


@then("the app has no weigh-ins")
def then_no_weigh_ins(chat):
    assert _weigh_ins(chat) == {}


@then(P("the chat is told the trend is {kg:g} kg over {n:d} weigh-ins"))
def then_weight_trend(chat, kg, n):
    out = chat.content()
    assert out["trend_kg"] == pytest.approx(kg)
    assert out["weigh_ins"] == n


@then("the chat is told the weight is not believable")
def then_weight_unbelievable(chat):
    assert "body weight" in chat.error()


# --- Barcode --------------------------------------------------------------------
# Ningún escenario sale a la red: `openfoodfacts.fetch` se sustituye por una
# ficha a medida, igual que en `test_scan_barcode.py`.


@pytest.fixture()
def off(monkeypatch):
    """Lo que Open Food Facts sabe en este escenario, y cuántas veces se le preguntó."""
    state = {"known": {}, "asked": 0}

    async def fetch(ean: str, **_) -> dict:
        state["asked"] += 1
        return state["known"].get(ean, {"status": 0})

    monkeypatch.setattr("app.openfoodfacts.fetch", fetch)
    return state


@given(
    P(
        'Open Food Facts knows "{ean:Q}" as "{name:Q}" by "{brand:Q}" with {kcal:g} kcal per 100 g'
    )
)
def given_off_knows(off, ean, name, brand, kcal):
    off["known"][ean] = {
        "status": 1,
        "product": {
            "product_name": name,
            "brands": brand,
            "nutrition_data_per": "100g",
            "nutriments": {"energy-kcal_100g": kcal},
        },
    }


@given(P('Open Food Facts does not know "{ean:Q}"'))
def given_off_unknown(off, ean):
    off["known"].pop(ean, None)


@given(P('a food "{name:Q}" with {kcal:g} kcal per 100 g and barcode "{ean:Q}"'))
def given_food_with_barcode(chat, off, name, kcal, ean):
    resp = chat.web.post("/api/foods", json={"name": name, "kcal_100g": kcal, "barcode": ean})
    assert resp.status_code == 201, resp.text
    chat.foods[name] = resp.json()
    chat.new_food_id = resp.json()["id"]


@when(P('the chat looks up barcode "{ean:Q}"'))
def when_lookup(chat, off, ean):
    chat.call("find_barcode", barcode=ean)


@then(P('the chat gets "{name:Q}" with its food id'))
def then_lookup_mine(chat, name):
    found = chat.content()
    assert found["food"]["name"] == name
    assert found["food"]["id"] == chat.foods[name]["id"]


@then("Open Food Facts was not asked")
def then_off_not_asked(off):
    assert off["asked"] == 0


@then(
    P(
        "the chat gets Open Food Facts' \"{name:Q}\" by \"{brand:Q}\" with {kcal:g} kcal "
        "per 100 g, without a food id"
    )
)
def then_lookup_off(chat, name, brand, kcal):
    found = chat.content()
    assert found["food"] is None
    assert (found["name"], found["brand"], found["kcal_100g"]) == (name, brand, kcal)


@then("the chat is told Open Food Facts does not have it")
def then_lookup_unknown(chat):
    found = chat.content()
    assert found["food"] is None
    assert found["refusal"] == "unknown"


@then("the chat is told that is not a barcode")
def then_not_a_barcode(chat):
    assert "barcode" in chat.error()


def _create_by_barcode(chat, name, ean, kcal=None, source=None, confirmed=False, package=None):
    args = {"request_id": uuid.uuid4().hex, "name": name, "barcode": ean}
    if package is not None:
        args["package_grams"] = package
    if kcal is not None:
        args["kcal_100g"] = kcal
    if source is not None:
        args["source"] = source
        args["source_kind"] = "label"
    if confirmed:
        args["user_confirmed"] = True
    chat.call("create_food", **args)
    if not chat.result["isError"]:
        chat.new_food_id = chat.content()["id"]


@when(P('the chat creates "{name:Q}" with barcode "{ean:Q}"'))
def when_create_by_barcode(chat, off, name, ean):
    _create_by_barcode(chat, name, ean)


@when(
    P(
        'the chat creates "{name:Q}" with barcode "{ean:Q}" and {kcal:g} kcal per 100 g '
        'from "{source:Q}"'
    )
)
def when_create_by_barcode_figures(chat, off, name, ean, kcal, source):
    _create_by_barcode(chat, name, ean, kcal, source)


@when(
    P(
        'the chat creates "{name:Q}" with barcode "{ean:Q}" and {kcal:g} kcal per 100 g '
        'from "{source:Q}", confirmed by me'
    )
)
def when_create_by_barcode_confirmed(chat, off, name, ean, kcal, source):
    _create_by_barcode(chat, name, ean, kcal, source, confirmed=True)


@when(P('the chat creates "{name:Q}" with no figures'))
def when_create_bare(chat, name):
    chat.call("create_food", request_id=uuid.uuid4().hex, name=name)


@then(P('in the app "{name:Q}" has {kcal:g} kcal, brand "{brand:Q}" and barcode "{ean:Q}"'))
def then_app_barcode(chat, name, kcal, brand, ean):
    assert _app_food(chat, name)["brand"] == brand
    then_app_barcode_only(chat, name, kcal, ean)


@then(P('in the app "{name:Q}" has {kcal:g} kcal and barcode "{ean:Q}"'))
def then_app_barcode_only(chat, name, kcal, ean):
    food = _app_food(chat, name)
    assert food["kcal_100g"] == kcal
    assert food["barcode"] == ean
    assert food["needs_review"] is False


@then("the chat is told the figures come from Open Food Facts")
def then_figures_from_off(chat):
    assert "Open Food Facts" in chat.error()


@then("the chat is told to read the label")
def then_read_label(chat):
    assert "label" in chat.error()


@then("the chat is told to give the kcal and their source, or the barcode")
def then_need_figures(chat):
    error = chat.error()
    assert "kcal_100g" in error and "source" in error and "barcode" in error


@then("Fitit tells it to try the barcode with find_barcode before any other source")
def then_barcode_first(chat):
    instructions = chat.result["instructions"]
    assert "find_barcode" in instructions
    assert instructions.index("find_barcode") < instructions.index("brand's or the supermarket's")


@then("Fitit tells it it may ask for a photo of the label when the barcode does not resolve")
def then_photo_allowed(chat):
    assert "photo of the label" in chat.result["instructions"]


@then("Fitit tells it never to take figures from calorie-counting sites")
def then_no_aggregators(chat):
    assert "calorie-counting" in chat.result["instructions"]


# --- Kind of source -------------------------------------------------------------


@then("Fitit tells it to give the kind of source with create_food")
def then_kind_instructions(chat):
    assert "source_kind" in chat.result["instructions"]


@when(
    P(
        'the chat creates "{name:Q}" with {kcal:g} kcal per 100 g from "{source:Q}" '
        'of kind "{kind:Q}"'
    )
)
def when_create_kind(chat, name, kcal, source, kind):
    chat.call(
        "create_food",
        request_id=uuid.uuid4().hex,
        name=name,
        kcal_100g=kcal,
        source=source,
        source_kind=kind,
        user_confirmed=True,
    )


@when(
    P('the chat creates "{name:Q}" with {kcal:g} kcal per 100 g from "{source:Q}" without its kind')
)
def when_create_no_kind(chat, name, kcal, source):
    chat.call("create_food", request_id=uuid.uuid4().hex, name=name, kcal_100g=kcal, source=source)


@then(P('in the app "{name:Q}" came from a source of kind "{kind:Q}"'))
def then_app_kind(chat, name, kind):
    assert _app_food(chat, name)["source_kind"] == kind


@then(P('in the app "{name:Q}" came from no kind of source'))
def then_app_no_kind(chat, name):
    assert _app_food(chat, name)["source_kind"] is None


@then("the chat is told to say what kind of source it is")
def then_need_kind(chat):
    assert "source_kind" in chat.error()


@then("the chat is told calorie-counting sites are not a source")
def then_no_aggregator(chat):
    assert "calorie-counting" in chat.error()


# --- Buscar por marca, y una semana de una vez ----------------------------------------


@then("Fitit tells it to filter search_foods by brand and to read a week with get_days")
def then_brand_days_instructions(chat):
    instructions = chat.result["instructions"]
    assert "get_days" in instructions
    assert "search_foods" in instructions and "brand" in instructions


@given(P('a catalogue food "{name:Q}" from "{brand:Q}"'))
def given_catalogue_branded(chat, name, brand):
    async def add(session):
        session.add(
            Food(
                user_id=None,
                name=name,
                name_folded=fold_exercise_name(name),
                brand=brand,
                brand_folded=fold_exercise_name(brand),
                source="off",
                source_ref=f"ean-{name}",
                kcal_100g=46,
            )
        )

    chat.db(add)


@when(P('the chat searches foods for "{text:Q}" of the brand "{brand:Q}"'))
def when_search_brand(chat, text, brand):
    chat.call("search_foods", text=text, brand=brand)


@when(P('the chat searches foods of the brand "{brand:Q}"'))
def when_search_brand_only(chat, brand):
    chat.call("search_foods", brand=brand)


@when("the chat searches foods with neither text nor brand")
def when_search_nothing(chat):
    chat.call("search_foods")


@then(P('it finds {count:d} food, from "{brand:Q}"'))
@then(P('it finds {count:d} foods, from "{brand:Q}"'))
def then_finds_brand(chat, count, brand):
    foods = chat.content()["foods"]
    assert len(foods) == count
    assert {f["brand"] for f in foods} == {brand}


@then(P("it finds {count:d} foods"))
def then_finds(chat, count):
    assert len(chat.content()["foods"]) == count


@then("the chat is told to give a text or a brand")
def then_text_or_brand(chat):
    error = chat.error()
    assert "text" in error and "brand" in error


def _days_ago(days: int) -> str:
    return (today() - timedelta(days=days)).isoformat()


@when(P("the chat reads from {first:d} days ago to today"))
def when_read_range_today(chat, first):
    chat.call("get_days", from_day=_days_ago(first), to_day=_days_ago(0))


@when(P("the chat reads from {first:d} days ago to {last:d} days ago"))
def when_read_range(chat, first, last):
    chat.call("get_days", from_day=_days_ago(first), to_day=_days_ago(last))


@when(P("the chat reads from {first:d} days ago"))
def when_read_from(chat, first):
    chat.call("get_days", from_day=_days_ago(first))


@then(P("it gets {count:d} days, oldest first"))
def then_days(chat, count):
    days = [d["date"] for d in chat.content()["days"]]
    assert len(days) == count
    assert days == sorted(days)
    assert days[-1] == today().isoformat()


def _day_ago(chat, days: int) -> dict:
    (day,) = [d for d in chat.content()["days"] if d["date"] == _days_ago(days)]
    return day


@then(P('the day {days:d} days ago totals {kcal:g} kcal, status "{status:Q}"'))
def then_day_ago_totals(chat, days, kcal, status):
    day = _day_ago(chat, days)
    assert day["totals"]["kcal"] == pytest.approx(kcal)
    assert day["status"] == status


@then(P('the day {days:d} days ago has unknown kcal, not zero, status "{status:Q}"'))
def then_day_ago_unknown(chat, days, status):
    day = _day_ago(chat, days)
    assert day["totals"]["kcal"] is None
    assert day["unknown"]["kcal"] == 1
    assert day["status"] == status


@then(P('the chat is told "{why:Q}"'))
def then_told(chat, why):
    assert why in chat.error()

# --- El envase ------------------------------------------------------------------


def _package(text):
    """«500 g» → 500.0; «unknown» → None."""
    return None if text == "unknown" else float(text.removesuffix(" g"))


@given(P('Open Food Facts says "{ean:Q}" comes in "{quantity:Q}"'))
def given_off_quantity(off, ean, quantity):
    off["known"][ean]["product"]["quantity"] = quantity


@when(
    P(
        'the chat creates "{name:Q}" with {kcal:g} kcal per 100 g from "{source:Q}", '
        "in packages of {grams:g} g"
    )
)
def when_create_with_package(chat, name, kcal, source, grams):
    _create(chat, name, kcal, source, confirmed=True, package=grams)


@when(P('the chat creates "{name:Q}" with barcode "{ean:Q}", in packages of {grams:g} g'))
def when_create_by_barcode_with_package(chat, off, name, ean, grams):
    _create_by_barcode(chat, name, ean, package=grams)


@then(P("the chat is told the package is {package}"))
def then_chat_package(chat, package):
    assert chat.content()["package_grams"] == _package(package)


@then(P('in the app "{name:Q}" is sold in packages of {package}'))
def then_app_package(chat, name, package):
    # La app aún no enseña el envase de un alimento; lo lee la lista de la
    # compra, así que se mira en la base.
    food_id = _app_food(chat, name)["id"]

    async def read(session):
        return await session.scalar(select(Food.package_grams).where(Food.id == food_id))

    assert chat.db(read) == _package(package)


# --- Corregir un alimento desde el chat -------------------------------------------


@then(
    "Fitit tells it to show the old and new figures and their source and wait for the "
    "user's OK before correct_food"
)
def then_correct_instructions(chat):
    instructions = chat.result["instructions"]
    rule = next(line for line in instructions.splitlines() if "correct_food" in line)
    assert "wait for" in rule.lower() and "source" in rule
    # Corregir, no dar de alta otro igual.
    assert "never create" in rule.lower()


def _food_id(chat, name):
    """El alimento por su nombre, mío o del catálogo."""

    async def read(session):
        return await session.scalar(
            select(Food.id).where(
                (Food.user_id == chat.user_id) | Food.user_id.is_(None),
                Food.name_folded == fold_exercise_name(name),
            )
        )

    food_id = chat.db(read)
    assert food_id is not None, name
    return food_id


def _correct(chat, food_id, *, request_id=None, **fields):
    chat.call(
        "correct_food", request_id=request_id or uuid.uuid4().hex, food_id=food_id, **fields
    )


def _with_source(source):
    # Como en `_create`: una URL es una web (aquí, la de la marca); lo demás, la etiqueta.
    return {"source": source, "source_kind": "brand" if source.startswith("http") else "label"}


@when(P('the chat corrects the new food to {kcal:g} kcal per 100 g from "{source:Q}"'))
def when_correct_new(chat, kcal, source):
    _correct(chat, chat.new_food_id, kcal_100g=kcal, **_with_source(source))


@when(P('the chat corrects "{name:Q}" to {kcal:g} kcal per 100 g from "{source:Q}"'))
def when_correct_named(chat, name, kcal, source):
    _correct(chat, _food_id(chat, name), kcal_100g=kcal, **_with_source(source))


@when(
    P(
        'the chat corrects "{name:Q}" to {kcal:g} kcal, {protein:g} g protein, {fat:g} g fat '
        'and {carbs:g} g carbs per 100 g from "{source:Q}"'
    )
)
def when_correct_full(chat, name, kcal, protein, fat, carbs, source):
    _correct(
        chat,
        _food_id(chat, name),
        kcal_100g=kcal,
        protein_100g=protein,
        fat_100g=fat,
        carbs_100g=carbs,
        **_with_source(source),
    )


@when(P('the chat corrects "{name:Q}" to {kcal:g} kcal per 100 g without a source'))
def when_correct_no_source(chat, name, kcal):
    _correct(chat, _food_id(chat, name), kcal_100g=kcal)


@given(
    P(
        'the chat corrected "{name:Q}" to {kcal:g} kcal per 100 g from "{source:Q}" '
        'with request id "{rid:Q}"'
    )
)
def given_corrected_with_id(chat, name, kcal, source, rid):
    _correct(chat, _food_id(chat, name), request_id=rid, kcal_100g=kcal, **_with_source(source))
    chat.first = chat.content()


@when(
    P(
        'the chat corrects "{name:Q}" to {kcal:g} kcal per 100 g from "{source:Q}" '
        'with request id "{rid:Q}" again'
    )
)
def when_correct_again(chat, name, kcal, source, rid):
    _correct(chat, _food_id(chat, name), request_id=rid, kcal_100g=kcal, **_with_source(source))


@when(P('the chat renames "{old:Q}" to "{new:Q}"'))
def when_rename(chat, old, new):
    _correct(chat, _food_id(chat, old), name=new)
    chat.content()


@when(P('the chat gives "{name:Q}" the barcode "{ean:Q}"'))
def when_give_barcode(chat, name, ean):
    _correct(chat, _food_id(chat, name), barcode=ean)


@then(P("the chat is told the kcal went from {old:g} to {new:g} and {count:d} entries were redone"))
def then_corrected_redone(chat, old, new, count):
    result = chat.content()
    assert (result["before"]["kcal_100g"], result["food"]["kcal_100g"]) == (old, new)
    assert result["food"]["provisional"] is False
    assert result["redone_entries"] == count


@then(P("the chat is told the kcal went from {old:g} to {new:g} and no entries were redone"))
def then_corrected_frozen(chat, old, new):
    result = chat.content()
    assert (result["before"]["kcal_100g"], result["food"]["kcal_100g"]) == (old, new)
    assert result["redone_entries"] is None


@then(P('in the app "{name:Q}" has {kcal:g} kcal'))
def then_app_kcal(chat, name, kcal):
    assert _app_food(chat, name)["kcal_100g"] == kcal


@then("the chat is told only the user's own foods can be corrected")
def then_catalogue_refused(chat):
    error = chat.error()
    assert "shared catalogue" in error and "only the user's own foods" in error


@then(P('the catalogue food "{name:Q}" still has {kcal:g} kcal'))
def then_catalogue_kcal(chat, name, kcal):
    async def read(session):
        return await session.scalar(
            select(Food.kcal_100g).where(
                Food.user_id.is_(None), Food.name_folded == fold_exercise_name(name)
            )
        )

    assert chat.db(read) == kcal


@then("the chat is told to give the source of the new figures")
def then_needs_source(chat):
    error = chat.error()
    assert "source" in error and "source_kind" in error


@then(P('the chat is told the barcode is already "{name:Q}", with its food id'))
def then_barcode_clash(chat, name):
    error = chat.error()
    assert f'"{name}"' in error and str(chat.foods[name]["id"]) in error


@then(P('in the app "{name:Q}" has no barcode'))
def then_app_no_barcode(chat, name):
    assert _app_food(chat, name)["barcode"] is None


# --- Where an amount comes from (#411) ------------------------------------------------

_ROW = re.compile(
    r'^(?:(?P<estimated>an estimated )?(?P<grams>[\d.]+) g of "(?P<name>[^"]+)"'
    r'|(?P<count>[\d.]+) "(?P<measure>[^"]+)" of "(?P<mname>[^"]+)"(?:, (?P<each>[\d.]+) g each)?)$'
)


def _item_from(text):
    m = _ROW.match(text.strip())
    assert m, text
    if m["grams"]:
        item = {"name": m["name"], "grams": float(m["grams"])}
        if m["estimated"]:
            item["estimated"] = True
        return item
    each = float(m["each"]) if m["each"] else None
    return _measure_item(m["mname"], float(m["count"]), m["measure"], each)


def _table(datatable):
    return [[cell.strip() for cell in row] for row in datatable[1:]]


@when("the chat logs these in one call:")
def when_log_table(chat, datatable):
    chat.log([_item_from(row[0]) for row in _table(datatable)])
    chat.content()


def _bool(text):
    return {"true": True, "false": False, "null": None}[text]


@then("reading today, the entries' amounts come from:")
def then_read_sources(chat, datatable):
    expected = [(r[0], float(r[1]), r[2], _bool(r[3])) for r in _table(datatable)]
    chat.call("get_day")
    entries = chat.content()["entries"]
    got = [
        (e["food"], e["grams"], e["quantity_source"], e["quantity_estimated"]) for e in entries
    ]
    assert sorted(got, key=str) == sorted(expected, key=str)
    # `estimated` de siempre dice lo mismo, para quien no lee los campos nuevos.
    for e in entries:
        assert e["estimated"] is (e["quantity_estimated"] is True)


@then(P('the preview line for "{name:Q}" is {grams:g} g from my measure, estimated'))
def then_preview_from_measure(chat, name, grams):
    (line,) = chat.content()["lines"]
    assert (line["food"], line["grams"]) == (name, grams)
    assert (line["estimated"], line["quantity_source"], line["quantity_estimated"]) == (
        True,
        "portion",
        True,
    )
    # Nada que guardar: la medida ya era tuya.
    assert line["kept_measure"] is None


@then(P("there is {n:d} entry in the diary"))
def then_n_entries(chat, n):
    assert len(chat.entries()) == n


_CERTAINTY = {"estimated": True, "not estimated": False, "of unknown certainty": None}
_FROM = {"my measure": "portion", "my usual amount": "usual"}


@then(P('the last entry is {grams:g} g of "{name:Q}" from {origin}, {certainty}'))
def then_last_from(chat, grams, name, origin, certainty):
    entry = _last_entry(chat)
    expected = _CERTAINTY[certainty]
    assert (entry.food_name_snapshot, entry.grams) == (name, grams)
    assert (entry.quantity_source, entry.quantity_estimated) == (_FROM[origin], expected)
    assert (entry.entry_source == "estimated") is (expected is True)


@then("reading today, the last entry says it is estimated")
def then_read_last_estimated(chat):
    chat.call("get_day")
    last = max(chat.content()["entries"], key=lambda e: e["id"])
    assert (last["estimated"], last["quantity_estimated"]) == (True, True)


@then(P('the found "{name:Q}" has my measure "{label:Q}" of {grams:g} g, estimated'))
def then_found_measure_estimated(chat, name, label, grams):
    (food,) = [f for f in chat.content()["foods"] if f["name"] == name]
    (portion,) = [p for p in food["portions"] if p["label"] == label]
    assert (portion["grams"], portion["estimated"]) == (grams, True)


@then("that entry's amount was declared")
def then_entry_declared(chat):
    (entry,) = chat.entries()
    assert (entry.quantity_source, entry.quantity_estimated) == ("declared", False)
    read = chat.content()["entry"]
    assert (read["quantity_source"], read["quantity_estimated"]) == ("declared", False)


@then("the first entry is still estimated")
def then_first_still_estimated(chat):
    first = min(chat.entries(), key=lambda e: e.id)
    assert (first.entry_source, first.quantity_estimated) == ("estimated", True)


def _my_portion_id(chat, name, label):
    resp = chat.web.get(f"/api/foods/{chat.foods[name]['id']}")
    assert resp.status_code == 200, resp.text
    (portion,) = [p for p in resp.json()["portions"] if p["label"] == label]
    return portion["id"]


@when(P('I log {count:g} of my portion "{label:Q}" of "{name:Q}" in the app'))
def when_log_portion_in_app(chat, count, label, name):
    resp = chat.web.post(
        "/api/food-log",
        json={
            "food_id": chat.foods[name]["id"],
            "portion_id": _my_portion_id(chat, name, label),
            "quantity": count,
            "logged_at": now_iso(),
        },
    )
    assert resp.status_code == 201, resp.text
    chat.result = {"app": resp.json()}


@then(P("the app says that entry is {grams:g} g from my measure, estimated"))
def then_app_entry_estimated(chat, grams):
    out = chat.result["app"]
    assert out["grams"] == grams
    # La app ya pinta «~300 g · estimado» con `entry_source`.
    assert out["entry_source"] == "estimated"
    assert (out["quantity_source"], out["quantity_estimated"]) == ("portion", True)


@given(
    P('"{name:Q}" has my portion "{label:Q}" of {grams:g} g from before anyone recorded its origin')
)
def given_legacy_portion(chat, name, label, grams):
    async def add(session):
        session.add(
            Portion(food_id=chat.foods[name]["id"], label=label, grams=grams, user_id=chat.user_id)
        )

    chat.db(add)


@then("that entry has no kcal on record, not zero")
def then_entry_no_kcal(chat):
    entry = _last_entry(chat)
    assert entry.kcal is None
    (logged,) = chat.content()["logged"]
    assert logged["kcal"] is None


# --- Cooking and added fat (#414) ---------------------------------------------------
# El aceite sintético de #415 (`tests/sinteticos.py`, V27–V30): 0,91 g/ml.


@given(P('my olive oil "{name:Q}"'))
def given_olive_oil(chat, name):
    resp = chat.web.post(
        "/api/foods",
        json={
            "name": name,
            "kcal_100g": 900,
            "protein_100g": 0,
            "fat_100g": 100,
            "carbs_100g": 0,
        },
    )
    assert resp.status_code == 201, resp.text
    chat.foods[name] = resp.json()


@given(P('the chat logged {count:g} "{measure:Q}" of "{name:Q}"'))
def given_logged_measure(chat, count, measure, name):
    chat.log([_measure_item(name, count, measure)])
    assert chat.content()["logged"], chat.result


@when(P('the chat logs {ml:g} ml of "{name:Q}"'))
def when_log_ml(chat, ml, name):
    chat.log([{"name": name, "ml": ml}])


@when(P('the chat logs {ml:g} ml of "{name:Q}" split between {servings:g} servings'))
def when_log_ml_split(chat, ml, name, servings):
    chat.log([{"name": name, "ml": ml, "split_servings": servings}])


def _cooked_in(grams, food, ml, oil, scope):
    return [
        {"name": food, "grams": grams},
        {"name": oil, "ml": ml, "fat_for": [0], "fat_scope": scope},
    ]


@when(P('the chat logs {grams:g} g of "{food:Q}" cooked in {ml:g} ml of "{oil:Q}"'))
def when_log_cooked_in(chat, grams, food, ml, oil):
    chat.log(_cooked_in(grams, food, ml, oil, "cooking"))


@when(P('the chat previews {grams:g} g of "{food:Q}" cooked in {ml:g} ml of "{oil:Q}"'))
def when_preview_cooked_in(chat, grams, food, ml, oil):
    chat.before = _counts(chat)
    chat.call("preview_food", items=_cooked_in(grams, food, ml, oil, "cooking"))


@when(P('the chat logs {grams:g} g of "{food:Q}" with {ml:g} ml of "{oil:Q}" as extra'))
def when_log_extra(chat, grams, food, ml, oil):
    chat.log(_cooked_in(grams, food, ml, oil, "extra"))


@when(P('the chat logs {grams:g} g of "{name:Q}" weighed {basis}'))
def when_log_weighed(chat, grams, name, basis):
    chat.log([{"food_id": _food_id(chat, name), "grams": grams, "weighed": basis}])


@when(P('the chat logs {grams:g} g of "{name:Q}" without saying how it was weighed'))
def when_log_unweighed(chat, grams, name):
    chat.log([{"food_id": _food_id(chat, name), "grams": grams}])


def _counts(chat):
    async def read(session):
        return {
            model.__name__: await session.scalar(select(func.count()).select_from(model))
            for model in (Food, Portion, LogEntry, McpOperation)
        }

    return chat.db(read)


@then("Fitit wrote nothing")
def then_wrote_nothing(chat):
    assert _counts(chat) == chat.before


@then(P('the last entry is {grams:g} g of "{name:Q}", from {ml:g} ml, declared'))
def then_last_from_ml(chat, grams, name, ml):
    entry = _last_entry(chat)
    assert (entry.food_name_snapshot, entry.grams, entry.volume_ml) == (name, grams, ml)
    assert (entry.quantity_source, entry.quantity_estimated) == ("declared", False)


@then(P('the chat is told {ml:g} ml became {grams:g} g at {density:g} g/ml, with the density\'s source'))
def then_told_volume(chat, ml, grams, density):
    line = chat.content()["logged"][-1]
    assert line["grams"] == grams
    assert line["volume"]["ml"] == ml
    assert line["volume"]["density_g_ml"] == density
    assert "INFOODS" in line["volume"]["density_source"]


@then(P('the chat is told Fitit has no documented density for "{name:Q}"'))
def then_no_density(chat, name):
    (unresolved,) = chat.content()["unresolved"]
    assert (unresolved["text"], unresolved["status"]) == (name, "needs_amount")
    assert "density" in unresolved["hint"]


@then(P('the preview has an oil line of {grams:g} g of "{name:Q}", estimated'))
def then_preview_oil(chat, grams, name):
    line = chat.content()["lines"][-1]
    assert (line["food"], line["grams"], line["estimated"]) == (name, grams, True)
    assert line["added_fat"]["scope"] == "cooking"


@then(P('the chat is told the frying fat of "{name:Q}" is already in its figures'))
def then_fat_in_profile(chat, name):
    (unresolved,) = chat.content()["unresolved"]
    assert unresolved["status"] == "fat_in_profile"
    assert name in unresolved["hint"] and "twice" in unresolved["hint"]
    assert '"extra"' in unresolved["hint"]


@then(P('the oil line says it is extra on top of the frying fat of "{name:Q}"'))
def then_extra_scope(chat, name):
    line = chat.content()["logged"][-1]
    assert line["added_fat"]["scope"] == "extra"
    assert line["added_fat"]["for_foods"] == [name]
    assert "on top of" in line["added_fat"]["note"]


@then("the oil line says Fitit does not assume it was all absorbed")
def then_not_all_absorbed(chat):
    line = chat.content()["logged"][-1]
    assert line["added_fat"]["scope"] == "cooking"
    assert "absorbed" in line["added_fat"]["note"]


@then(P("the chat is told {grams:g} g were split between {servings:g} servings and {eaten:g} was eaten"))
def then_told_split(chat, grams, servings, eaten):
    line = chat.content()["logged"][-1]
    assert line["split"] == {"total_grams": grams, "servings": servings, "eaten": eaten}


@then("the chat is told Fitit does not convert with cooking factors")
def then_no_cooking_factors(chat):
    (unresolved,) = chat.content()["unresolved"]
    assert unresolved["status"] == "basis_mismatch"
    assert "cooking factors" in unresolved["hint"]


@then(P('the last entry is {grams:g} g of "{name:Q}", weighed {basis}'))
def then_last_weighed(chat, grams, name, basis):
    entry = _last_entry(chat)
    assert (entry.food_name_snapshot, entry.grams, entry.weight_basis) == (name, grams, basis)


@then("the line's raw or cooked check is pending")
def then_basis_pending(chat):
    line = chat.content()["logged"][-1]
    assert line["basis_check"] == "pending"
    assert line["basis_note"]


@then("Fitit tells it not to add oil to a fried food and to declare cooking fat with fat_for")
def then_fat_instructions(chat):
    instructions = chat.result["instructions"]
    assert "fat_in_profile" in instructions
    assert "fat_for" in instructions
