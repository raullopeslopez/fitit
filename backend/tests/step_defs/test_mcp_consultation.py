"""Pasos de `mcp_consultation.feature`: la primera consulta y la pauta, desde el chat.

El arnés es el de `test_mcp_food.py` —el chat habla con `/mcp` por la app de
verdad, y lo que "hago en la app" va por la API REST contra la misma base—, y
se importa de allí en vez de copiarlo. Los pasos sí son de aquí: pytest-bdd los
registra por módulo.
"""

import uuid
from datetime import datetime, time, timedelta

from pytest_bdd import given, scenario, then, when
from sqlalchemy import func, select

from app.models import DailyTarget, Day, ExternalIdentity, Pauta, PautaEntry, User
from test_mcp_food import (  # noqa: F401 — `chat` y `signing_key` son fixtures
    DIARY_TIMEZONE,
    ISSUER,
    SUBJECT,
    P,
    chat,
    signing_key,
    today,
)

FEATURE = "../features/mcp_consultation.feature"
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
SLOTS = {"breakfast": "desayuno", "desayuno": "desayuno", "comida": "comida", "cena": "cena", "snack": "snack"}


# Se atan uno a uno mientras la feature se construye por fases; al terminar,
# `scenarios(FEATURE)`.
@scenario(FEATURE, "The profile says my targets and the days I train")
def test_profile_targets_and_training():
    pass


@scenario(FEATURE, "A single training day is not a training weekday")
def test_single_training_day():
    pass


@scenario(FEATURE, "The profile says what I usually eat at each meal")
def test_profile_habits():
    pass


@scenario(FEATURE, "Without a diary the profile says it has no habits, it does not guess them")
def test_profile_no_habits():
    pass


@scenario(FEATURE, "The profile lists my dishes and the pauta in force")
def test_profile_dishes_and_pauta():
    pass


@scenario(FEATURE, "Reading the profile freezes nothing")
def test_profile_freezes_nothing():
    pass


@scenario(FEATURE, "The chat keeps its notes about me, and another chat reads them")
def test_notes_shared():
    pass


@scenario(FEATURE, "Saving the notes replaces them")
def test_notes_replaced():
    pass


@scenario(FEATURE, "Notes that are too long are refused, not cut")
def test_notes_too_long():
    pass


@scenario(FEATURE, "Reading does not let the chat write the notes")
def test_notes_need_writing():
    pass


# --- Background -----------------------------------------------------------------


@given("my chat account is linked to my Fitit diary")
def given_linked(chat):
    async def add(session):
        session.add(ExternalIdentity(issuer=ISSUER, subject=SUBJECT, user_id=chat.user_id))

    chat.db(add)


@given(P('reading is granted to client "{client_id:Q}"'))
def given_read_grant(chat, client_id):
    chat.grant(client_id, access="read")


@given(P('writing is granted to client "{client_id:Q}"'))
def given_write_grant(chat, client_id):
    chat.grant(client_id)


@given(P('the chat calls as client "{client_id:Q}"'))
def given_client(chat, client_id):
    chat.client_id = client_id


@then(P('the chat is told writing is not granted to client "{client_id:Q}"'))
def then_not_granted(chat, client_id):
    message = chat.error()
    assert "writing is not granted" in message
    assert client_id in message


# --- Ayudas ---------------------------------------------------------------------


def at(day, hour):
    """Un instante de ese día alimentario, en la hora de Madrid."""
    return datetime.combine(day, time(hour, 0), tzinfo=DIARY_TIMEZONE).isoformat()


def this_monday():
    return today() - timedelta(days=today().weekday())


def profile(chat):
    return chat.content()


def make_dish(chat, name, food=None, grams=100):
    if food is None:
        food = chat.foods.get("Huevo") or chat.create_food("Huevo", 143, 12.6)
    resp = chat.web.post(
        "/api/dishes",
        json={"name": name, "servings": 1, "ingredients": [{"food_id": food["id"], "grams": grams}]},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- Foods ----------------------------------------------------------------------


@given(P('a food "{name:Q}" with {kcal:g} kcal per 100 g'))
@given(P('a food of mine "{name:Q}" with {kcal:g} kcal per 100 g'))
def given_food(chat, name, kcal):
    chat.create_food(name, kcal)


# --- The profile ----------------------------------------------------------------


@given(P("my targets are {kcal:d} kcal and {protein:d} g of protein a day"))
def given_targets(chat, kcal, protein):
    fat = 60
    resp = chat.web.patch(
        "/api/auth/me",
        json={
            "objetivo_proteina": protein,
            "objetivo_grasa": fat,
            "objetivo_hidratos": (kcal - protein * 4 - fat * 9) / 4,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["objetivo_kcal"] == kcal


def _trained_on(chat, days):
    async def add(session):
        for d in days:
            session.add(Day(user_id=chat.user_id, date=d))

    chat.db(add)


def _last_four(weekday):
    """Los cuatro últimos días de esa semana antes de hoy."""
    back = (today().weekday() - weekday) % 7 or 7
    first = today() - timedelta(days=back)
    return [first - timedelta(weeks=w) for w in range(4)]


@given(P("I trained on each of the last four {names}"))
def given_trained_each(chat, names):
    plural = names.replace(" and ", ", ").split(", ")
    days = []
    for name in plural:
        weekday = WEEKDAYS.index(name.lower().rstrip("s"))
        days += _last_four(weekday)
    _trained_on(chat, days)


@given(P("I trained on one {name} of the last four weeks"))
def given_trained_once(chat, name):
    _trained_on(chat, _last_four(WEEKDAYS.index(name.lower()))[:1])


@when("the chat reads my profile")
def when_read_profile(chat):
    chat.call("get_profile")


@when(P('the chat reads my profile as client "{client_id:Q}"'))
def when_read_profile_as(chat, client_id):
    chat.call("get_profile", client_id=client_id)


@then(P("it gets a target of {kcal:g} kcal and {protein:g} g of protein"))
def then_target(chat, kcal, protein):
    target = profile(chat)["target"]
    assert target["kcal"] == kcal
    assert target["protein"] == protein


@then(P("it gets that I train on {names}"))
def then_training(chat, names):
    expected = [n.lower() for n in names.replace(" and ", ", ").split(", ")]
    assert profile(chat)["training_days"] == expected


@given(P('I logged {grams:g} g of "{name:Q}" for {slot} on {count:d} days of the last 8 weeks'))
def given_logged_days(chat, grams, name, slot, count):
    chat.logged_days = [today() - timedelta(days=n) for n in range(1, count + 1)]
    for d in chat.logged_days:
        chat.log_in_app(name, grams, slot=SLOTS[slot], logged_at=at(d, 9))


@given(P('I logged {grams:g} g of "{name:Q}" for {slot} on {count:d} of those days'))
def given_logged_some(chat, grams, name, slot, count):
    for d in chat.logged_days[:count]:
        chat.log_in_app(name, grams, slot=SLOTS[slot], logged_at=at(d, 14))


@then(P('its usual {slot} has "{name:Q}", usually {grams:g} g, on {count:d} days'))
def then_usual(chat, slot, name, grams, count):
    usual = profile(chat)["habits"]["meals"][SLOTS[slot]]
    found = [u for u in usual if u["name"] == name]
    assert found, usual
    assert found[0]["usual_grams"] == grams
    assert found[0]["days"] == count
    assert found[0]["food_id"] == chat.foods[name]["id"]


@then(P("it says the habits come from {count:d} logged days of the last 8 weeks"))
def then_habit_days(chat, count):
    habits = profile(chat)["habits"]
    assert habits["weeks"] == 8
    assert habits["days_logged"] == count


@then("its usual meals are empty")
def then_no_habits(chat):
    assert all(not foods for foods in profile(chat)["habits"]["meals"].values())


@given(P('I have the dish "{name:Q}"'))
def given_dish(chat, name):
    chat.dishes = getattr(chat, "dishes", {})
    chat.dishes[name] = make_dish(chat, name)


@given(P('a pauta in force with "{name:Q}" for the {slot} of every day'))
def given_pauta(chat, name, slot):
    dish_id = chat.dishes[name]["id"]

    async def add(session):
        entries = [PautaEntry(weekday=d, slot=SLOTS[slot], dish_id=dish_id) for d in range(7)]
        session.add(Pauta(user_id=chat.user_id, active_from=this_monday(), entries=entries))

    chat.db(add)


@then(P('it lists the dish "{name:Q}" with its id'))
def then_lists_dish(chat, name):
    dishes = {d["name"]: d for d in profile(chat)["dishes"]}
    assert dishes[name]["id"] == chat.dishes[name]["id"]


@then(P('the profile\'s pauta has "{name:Q}" for the {slot} of every day'))
def then_profile_pauta_has(chat, name, slot):
    chat.call("get_profile")
    then_pauta_has(chat, name, slot)


@then(P('its pauta has "{name:Q}" for the {slot} of every day'))
def then_pauta_has(chat, name, slot):
    meals = profile(chat)["pauta"]["meals"]
    of_slot = [m for m in meals if m["slot"] == SLOTS[slot]]
    assert [m["weekday"] for m in of_slot] == WEEKDAYS
    assert all(m["dish"] == name for m in of_slot)


@given(P("my kcal target is {kcal:g} and today's target has not been frozen yet"))
def given_kcal_target(chat, kcal):
    async def put(session):
        user = await session.get(User, chat.user_id)
        user.objetivo_kcal = kcal

    chat.db(put)


@then("no daily target has been stored")
def then_no_frozen_target(chat):
    profile(chat)  # lo leyó de verdad: un error tampoco congelaría nada
    async def count(session):
        return await session.scalar(select(func.count()).select_from(DailyTarget))

    assert chat.db(count) == 0


# --- The notes ------------------------------------------------------------------


def save_notes(chat, notes):
    return chat.call("save_notes", request_id=uuid.uuid4().hex, notes=notes)


def stored_notes(chat):
    async def read(session):
        return (await session.get(User, chat.user_id)).profile_notes

    return chat.db(read)


@when(P('the chat saves the notes "{notes:Q}"'))
def when_save_notes(chat, notes):
    save_notes(chat, notes)


@given(P('the chat saved the notes "{notes:Q}"'))
def given_saved_notes(chat, notes):
    save_notes(chat, notes)
    chat.content()


@when(P("the chat saves notes of {length:d} characters"))
def when_save_long_notes(chat, length):
    save_notes(chat, "x" * length)


@then(P('its notes are "{notes:Q}"'))
def then_profile_notes(chat, notes):
    assert profile(chat)["notes"] == notes


@then(P('my notes are "{notes:Q}"'))
def then_stored_notes(chat, notes):
    assert stored_notes(chat) == notes


@then(P("the chat is told the notes are longer than {limit:d} characters"))
def then_notes_too_long(chat, limit):
    message = chat.error()
    assert f"longer than {limit} characters" in message


@then("I have no notes")
def then_no_notes(chat):
    assert stored_notes(chat) is None

