"""Pasos de `mcp_consultation.feature`: la primera consulta y el plan, desde el chat.

El arnés es el de `test_mcp_food.py` —el chat habla con `/mcp` por la app de
verdad, y lo que "hago en la app" va por la API REST contra la misma base—, y
se importa de allí en vez de copiarlo. Los pasos sí son de aquí: pytest-bdd los
registra por módulo.
"""

import re
import uuid
from datetime import date, datetime, time, timedelta

import pytest
import time_machine
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import func, select

from app.auth import hash_password
from app.models import (
    DailyTarget,
    Day,
    Dish,
    ExternalIdentity,
    Food,
    LogEntry,
    Pauta,
    PautaEntry,
    Plan,
    PlanEntry,
    ShoppingRun,
    User,
)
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


scenarios(FEATURE)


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


def make_dish(chat, name, food=None, grams=100, fixed=False, **band):
    if food is None:
        food = chat.foods.get("Huevo") or chat.create_food("Huevo", 143, 12.6)
    resp = chat.web.post(
        "/api/dishes",
        json={
            "name": name,
            "servings": 1,
            "is_block": fixed,
            "ingredients": [{"food_id": food["id"], "grams": grams, **band}],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- Foods ----------------------------------------------------------------------


@given(P('a food "{name:Q}" with {kcal:g} kcal per 100 g'))
@given(P('a food of mine "{name:Q}" with {kcal:g} kcal per 100 g'))
def given_food(chat, name, kcal):
    # Los platos de prueba ya pueden haber dado de alta el suyo («Huevo»): se
    # corrige ése, porque dos con el mismo nombre harían ambiguo lo que se dice.
    if name in chat.foods:
        resp = chat.web.patch(f"/api/foods/{chat.foods[name]['id']}", json={"kcal_100g": kcal})
        assert resp.status_code == 200, resp.text
        chat.foods[name] = resp.json()
    else:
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


@given(P('a plan in force with "{name:Q}" for the {slot} of every day'))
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


@then(P('the profile\'s plan has "{name:Q}" for the {slot} of every day'))
def then_profile_pauta_has(chat, name, slot):
    chat.call("get_profile")
    then_pauta_has(chat, name, slot)


@then(P('its plan has "{name:Q}" for the {slot} of every day'))
def then_pauta_has(chat, name, slot):
    meals = profile(chat)["plan"]["meals"]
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



# --- The plan -------------------------------------------------------------------

# Los gramos de cada plato de «uno para cada comida», con un solo alimento: así
# cada comida escala sin más a su parte de un día de 2.000 kcal (24/31/16/29 %),
# dentro de la holgura de la pauta, y el día cuadra al gramo.
EVERY_MEAL = {
    "desayuno": ("Huevos revueltos", 336),
    "comida": ("Huevos rellenos", 434),
    "snack": ("Huevo duro", 224),
    "cena": ("Huevos al plato", 406),
}
PAUTA_SLOTS = ["desayuno", "comida", "snack", "cena"]
EGG_PROTEIN_PER_KCAL = 12.6 / 143


@given(P("today is {weekday} {day}"))
def given_today_is(request, weekday, day):
    moment = datetime.combine(date.fromisoformat(day), time(12), tzinfo=DIARY_TIMEZONE)
    assert WEEKDAYS[moment.weekday()] == weekday.lower(), "the feature names the wrong weekday"
    traveller = time_machine.travel(moment, tick=True)
    traveller.start()
    request.addfinalizer(traveller.stop)


@given(P("my targets add up to {kcal:d} kcal a day"))
def given_targets_add_up(chat, kcal):
    # Kcal y proteína, en la proporción del huevo de los platos de prueba: un
    # día de huevo cuadra las dos a la vez. Grasa e hidratos sin fijar, para
    # que el ajustador no persiga lo que un solo alimento no puede dar.
    async def put(session):
        user = await session.get(User, chat.user_id)
        user.objetivo_kcal = kcal
        user.objetivo_proteina = kcal * EGG_PROTEIN_PER_KCAL

    chat.db(put)


@given("I have a dish for every meal I can scale")
def given_dish_every_meal(chat):
    chat.dishes = getattr(chat, "dishes", {})
    chat.meal_dishes = {}
    for slot, (name, grams) in EVERY_MEAL.items():
        chat.dishes[name] = make_dish(chat, name, grams=grams)
        chat.meal_dishes[slot] = chat.dishes[name]


@given(P('I have the dishes "{first:Q}" and "{second:Q}"'))
def given_dishes(chat, first, second):
    given_dish(chat, first)
    given_dish(chat, second)


INGREDIENT = re.compile(r'(\d+(?:\.\d+)?) g of "([^"]+)"( by its id| by name)?')


def _ingredients(chat, text):
    out = []
    for grams, name, how in INGREDIENT.findall(text):
        if how == " by its id":
            out.append({"food_id": chat.foods[name]["id"], "grams": float(grams)})
        else:
            out.append({"name": name, "grams": float(grams)})
    return out


def _slots(text):
    return [s.strip() for s in text.replace(" and ", ", ").split(", ")]


def _foreign_dish(chat):
    """Un plato de otra persona."""

    async def add(session):
        other = User(username="other", password_hash=hash_password("x"))
        session.add(other)
        await session.flush()
        dish = Dish(user_id=other.id, name="Ajeno", name_folded="ajeno", basis="raw", servings=1)
        session.add(dish)
        await session.flush()
        return dish.id

    return chat.db(add)


class _PautaSpec:
    """El plan de la frase del escenario, en los argumentos de la herramienta.

    La frase se lee cláusula a cláusula: «uno de mis platos para …», «un plato
    nuevo "X" de 80 g de "Y" para la comida de cada día», «"X" para la cena de
    cada día», «ambos para la comida del lunes»… y «cada otra comida» rellena
    lo que las anteriores no dijeron.
    """

    def __init__(self, chat):
        self.chat = chat
        self.dishes, self.meals, self.covered = [], [], set()
        self.request_id = uuid.uuid4().hex
        self.clauses = [
            (r"one of my dishes for every meal of every day but a cooking slot for the "
             r"(?P<slot>\w+) of (?P<weekday>[A-Z]\w+)", self.all_mine_but_cooking),
            (r"one of my dishes for every meal of every day", self.all_mine),
            (r"one of my dishes for every other meal", self.rest_mine),
            (r"one of my dishes for the (?P<slots>[\w, ]+?) of every day", self.mine_for),
            (r'a new dish "(?P<name>[^"]+)" and no ingredients', self.empty_dish),
            (r'a new (?P<fixed>fixed )?dish "(?P<name>[^"]+)" of (?P<ings>.+?) for the '
             r"(?P<slot>\w+) of every day", self.new_dish),
            (r'"(?P<name>[^"]+)" for the (?P<slot>\w+) of every day', self.named),
            (r'"(?P<name>[^"]+)" for the (?P<slot>\w+) of (?P<weekday>[A-Z]\w+)', self.named_on),
            (r"both for the (?P<slot>\w+) of (?P<weekday>\w+)", self.both),
            (r"a dish that is not mine", self.foreign),
            (r'with request id "(?P<rid>[^"]+)"', self.with_request_id),
        ]

    def read(self, spec):
        rest = spec
        while rest:
            m, action = next(
                ((m, a) for pattern, a in self.clauses if (m := re.match(pattern, rest))),
                (None, None),
            )
            assert m is not None, f"no clause reads: {rest!r}"
            action(m)
            rest = re.sub(r"^(, and |, | and )", "", rest[m.end():])
        return {"dishes": self.dishes, "meals": self.meals}, self.request_id

    def put(self, slot, dish, weekdays=None):
        meal = {"slot": slot, **dish}
        if weekdays is not None:
            meal["weekdays"] = weekdays
        self.meals.append(meal)
        self.covered |= {(w, slot) for w in weekdays or WEEKDAYS}

    def mine(self, slot):
        return {"dish_id": self.chat.meal_dishes[slot]["id"]}

    def all_mine(self, m):
        for slot in PAUTA_SLOTS:
            self.put(slot, self.mine(slot))

    def all_mine_but_cooking(self, m):
        cooking, weekday = m["slot"], m["weekday"].lower()
        for slot in PAUTA_SLOTS:
            if slot != cooking:
                self.put(slot, self.mine(slot))
        self.put(cooking, self.mine(cooking), [w for w in WEEKDAYS if w != weekday])
        self.put(cooking, {"cooking": True}, [weekday])

    def rest_mine(self, m):
        for slot in PAUTA_SLOTS:
            days = [w for w in WEEKDAYS if (w, slot) not in self.covered]
            if days:
                self.put(slot, self.mine(slot), None if len(days) == 7 else days)

    def mine_for(self, m):
        for slot in _slots(m["slots"]):
            self.put(slot, self.mine(slot))

    def empty_dish(self, m):
        self.dishes.append({"name": m["name"], "ingredients": []})
        for slot in PAUTA_SLOTS:
            self.put(slot, {"dish": m["name"]})

    def new_dish(self, m):
        dish = {"name": m["name"], "ingredients": _ingredients(self.chat, m["ings"])}
        if m["fixed"]:
            dish["fixed"] = True
        self.dishes.append(dish)
        self.put(m["slot"], {"dish": m["name"]})

    def named(self, m):
        self.put(m["slot"], {"dish_id": self.chat.dishes[m["name"]]["id"]})

    def named_on(self, m):
        self.put(m["slot"], {"dish_id": self.chat.dishes[m["name"]]["id"]}, [m["weekday"].lower()])

    def both(self, m):
        for dish in list(self.chat.dishes.values())[-2:]:
            self.put(m["slot"], {"dish_id": dish["id"]}, [m["weekday"].lower()])

    def foreign(self, m):
        dish_id = _foreign_dish(self.chat)
        for slot in PAUTA_SLOTS:
            self.put(slot, {"dish_id": dish_id})

    def with_request_id(self, m):
        self.request_id = m["rid"]


def pauta_args(chat, spec):
    return _PautaSpec(chat).read(spec)


def _count(chat, model, *where):
    async def count(session):
        return await session.scalar(select(func.count()).select_from(model).where(*where))

    return chat.db(count)


def _before_call(chat):
    chat.dishes_before = _count(chat, Dish, Dish.user_id == chat.user_id)


@when(P("the chat previews a plan with {spec}"))
def when_preview(chat, spec):
    args, _ = pauta_args(chat, spec)
    _before_call(chat)
    chat.call("preview_plan", **args)


@when(P("the chat saves, with my confirmation, a plan with {spec}"))
def when_save_confirmed(chat, spec):
    args, request_id = pauta_args(chat, spec)
    chat.save_args = {**args, "request_id": request_id, "user_confirmed": True}
    _before_call(chat)
    chat.first = chat.call("save_plan", **chat.save_args)


@when(P("the chat saves a plan with {spec}, without my confirmation"))
def when_save_unconfirmed(chat, spec):
    args, request_id = pauta_args(chat, spec)
    _before_call(chat)
    chat.call("save_plan", request_id=request_id, **args)


@when(P('the chat repeats that save with request id "{request_id:Q}"'))
def when_repeat_save(chat, request_id):
    assert chat.save_args["request_id"] == request_id
    chat.call("save_plan", **chat.save_args)


def preview_days(chat):
    return chat.content()["days"]


@then("every meal of the preview says its dish, the grams of each ingredient, its kcal and its protein")
def then_preview_meals(chat):
    days = preview_days(chat)
    assert [d["weekday"] for d in days] == WEEKDAYS
    for day in days:
        assert [m["slot"] for m in day["meals"]] == PAUTA_SLOTS
        for meal in day["meals"]:
            assert meal["dish"] == chat.meal_dishes[meal["slot"]]["name"]
            assert meal["ingredients"], meal
            assert all(i["grams"] > 0 and i["food_id"] for i in meal["ingredients"])
            assert meal["kcal"] > 0
            assert meal["protein"] > 0


@then(P("every day of the preview adds up to {kcal:d} kcal, give or take {pct:d}%"))
def then_preview_totals(chat, kcal, pct):
    for day in preview_days(chat):
        assert abs(day["kcal"] - kcal) <= kcal * pct / 100, day
        assert day["target_kcal"] == kcal


@then("nothing has been saved")
def then_nothing_saved(chat):
    assert _count(chat, Pauta) == 0
    assert _count(chat, Plan) == 0
    assert _count(chat, Dish, Dish.user_id == chat.user_id) == chat.dishes_before


@then(P("the preview starts on {weekday} {day}"))
def then_preview_starts(chat, weekday, day):
    preview = chat.content()
    assert preview["starts_on"] == day
    planned = [d for d in preview["days"] if d["planned"]]
    assert planned[0]["date"] == day
    assert planned[0]["weekday"] == weekday.lower()


@then(P('every {slot:w} of the preview is "{dish:Q}", with "{first:Q}" and "{second:Q}" by their food ids'))
def then_preview_new_dish(chat, slot, dish, first, second):
    for day in preview_days(chat):
        meal = next(m for m in day["meals"] if m["slot"] == slot)
        assert meal["dish"] == dish
        assert meal["new"] is True
        assert [i["food_id"] for i in meal["ingredients"]] == [
            chat.foods[first]["id"],
            chat.foods[second]["id"],
        ]
        assert meal["kcal"] > 0
    new = {d["name"]: d for d in chat.content()["new_dishes"]}
    assert [i["food_id"] for i in new[dish]["ingredients"]] == [
        chat.foods[first]["id"],
        chat.foods[second]["id"],
    ]


def _unresolved(chat, text):
    lines = [u for d in chat.content()["new_dishes"] for u in d["unresolved"]]
    found = [u for u in lines if u["text"] == text]
    assert found, lines
    return found[0]


@then(P('the preview says "{text:Q}" is ambiguous, with "{first:Q}" and "{second:Q}" as candidates'))
def then_preview_ambiguous(chat, text, first, second):
    line = _unresolved(chat, text)
    assert line["status"] == "ambiguous"
    assert {c["name"] for c in line["candidates"]} == {first, second}


@then(P('the preview says "{text:Q}" is missing'))
def then_preview_missing(chat, text):
    assert _unresolved(chat, text)["status"] == "missing"


@then(P("no {slot:w} of the preview is counted"))
def then_preview_not_counted(chat, slot):
    preview = chat.content()
    assert preview["complete"] is False
    for day in preview["days"]:
        meal = next(m for m in day["meals"] if m["slot"] == slot)
        assert meal["counted"] is False
        assert meal["kcal"] is None
        counted = [m["kcal"] for m in day["meals"] if m["counted"]]
        assert day["kcal"] == pytest.approx(sum(counted), abs=1)


@then("the chat is told the snack of every day has no dish and no cooking slot")
def then_told_missing_meal(chat):
    assert "the snack of every day has no dish and no cooking slot" in chat.error()


@then(P("the chat is told the {slot:w} of {weekday:w} has two dishes"))
def then_told_two_dishes(chat, slot, weekday):
    assert f"the {slot} of {weekday} has two dishes" in chat.error()


@then("the chat is told there is no such dish")
def then_told_no_such_dish(chat):
    assert "there is no such dish" in chat.error()


@then(P('the chat is told "{name:Q}" has no ingredients'))
def then_told_no_ingredients(chat, name):
    assert f'"{name}" has no ingredients' in chat.error()


@then("the chat is told the plan needs the user's yes")
def then_told_needs_yes(chat):
    assert "the plan needs the user's yes" in chat.error()


@then("the chat is told every ingredient needs its food id from the preview")
def then_told_needs_food_ids(chat):
    assert "every ingredient needs its food id from the preview" in chat.error()


@then("there is no plan in force")
def then_no_pauta(chat):
    assert _count(chat, Pauta) == 0


def _dish_names(chat):
    async def read(session):
        return list(await session.scalars(select(Dish.name).where(Dish.user_id == chat.user_id)))

    return chat.db(read)


@then(P('I have the dishes "{first:Q}" and "{second:Q}"'))
def then_have_dishes(chat, first, second):
    chat.content()
    names = _dish_names(chat)
    assert first in names and second in names, names


@then(P('I have no dish "{name:Q}"'))
def then_no_dish(chat, name):
    assert name not in _dish_names(chat)


@then(P('I have {count:d} dish named "{name:Q}"'))
def then_dish_count(chat, count, name):
    chat.content()
    assert [n.lower() for n in _dish_names(chat)].count(name.lower()) == count


def _planned(chat, day, slot=None):
    """Lo que el plan guardado dice ese día: `[(hueco, plato, estado)]`."""

    async def read(session):
        rows = await session.execute(
            select(PlanEntry.slot, Dish.name, PlanEntry.status)
            .join(Plan, Plan.id == PlanEntry.plan_id)
            .join(Dish, Dish.id == PlanEntry.dish_id)
            .where(Plan.user_id == chat.user_id, PlanEntry.log_date == date.fromisoformat(day))
        )
        return [tuple(r) for r in rows if slot is None or r.slot == slot]

    return chat.db(read)


@then(P('the {slot:w} of {day} is planned as "{dish:Q}"'))
def then_planned_as(chat, slot, day, dish):
    chat.content()
    assert [(s, d) for s, d, _ in _planned(chat, day, slot)] == [(slot, dish)]


@then(P("the answer says what is planned for {day}, meal by meal, with its grams"))
def then_answer_day(chat, day):
    days = {d["date"]: d for d in chat.content()["days"]}
    planned = days[day]
    assert planned["planned"] is True
    assert [m["slot"] for m in planned["meals"]] == PAUTA_SLOTS
    for meal in planned["meals"]:
        assert meal["dish_id"]
        assert meal["ingredients"] and all(i["grams"] > 0 for i in meal["ingredients"])


@given(P('this week has "{dish:Q}" planned for the {slot:w} of every day'))
def given_week_plan(chat, dish, slot):
    if dish not in getattr(chat, "dishes", {}):
        given_dish(chat, dish)
    dish_id = chat.dishes[dish]["id"]
    monday = this_monday()

    async def add(session):
        session.add(
            Plan(
                user_id=chat.user_id,
                week_start=monday,
                seed=0,
                entries=[
                    PlanEntry(
                        log_date=monday + timedelta(days=d),
                        slot=slot,
                        dish_id=dish_id,
                        grams_json="[100]",
                    )
                    for d in range(7)
                ],
            )
        )

    chat.db(add)


@given(P("I confirmed the {slot:w} of {day}"))
def given_confirmed(chat, slot, day):
    async def put(session):
        entry = await session.scalar(
            select(PlanEntry).where(
                PlanEntry.log_date == date.fromisoformat(day), PlanEntry.slot == slot
            )
        )
        entry.status = "done"

    chat.db(put)


@then(P('the {slot:w} of {day} is still "{dish:Q}", confirmed'))
def then_still_confirmed(chat, slot, day, dish):
    chat.content()
    assert _planned(chat, day, slot) == [(slot, dish, "done")]


@then(P('the {slot:w} of {day} is still "{dish:Q}"'))
def then_still(chat, slot, day, dish):
    assert [(s, d) for s, d, _ in _planned(chat, day, slot)] == [(slot, dish)]


@then(P("no meal of {first}, {second} or {third} is planned"))
def then_unplanned(chat, first, second, third):
    chat.content()
    for day in (first, second, third):
        assert _planned(chat, day) == []


@then(P("every meal from {first} to {last} is planned"))
def then_planned_range(chat, first, last):
    chat.content()
    day = date.fromisoformat(first)
    while day <= date.fromisoformat(last):
        assert sorted(s for s, _, _ in _planned(chat, day.isoformat())) == sorted(PAUTA_SLOTS), day
        day += timedelta(days=1)


@then(P("the plan is in force from {weekday} {day}"))
def then_pauta_from(chat, weekday, day):
    assert chat.content()["active_from"] == day
    chat.call("get_profile")
    assert profile(chat)["plan"]["active_from"] == day


@then(P("I have {count:d} plan"))
def then_pauta_count(chat, count):
    assert _count(chat, Pauta) == count


@then("both answers are the same")
def then_same_answers(chat):
    assert chat.content() == chat.first["structuredContent"]


# --- Tools, fixed dishes and plan_dish ------------------------------------------


def _names(text):
    return [n.strip() for n in text.replace(" and ", ", ").split(", ")]


@when("the chat lists the tools")
def when_list_tools(chat):
    chat.tools = {t["name"]: t for t in chat.rpc("tools/list", {})["tools"]}


@then(P("{names} are marked read-only"))
def then_read_only(chat, names):
    for name in _names(names):
        assert chat.tools[name]["annotations"]["readOnlyHint"] is True, name


@then(P("{names} are marked as writing, not destructive"))
def then_writing(chat, names):
    for name in _names(names):
        annotations = chat.tools[name]["annotations"]
        assert annotations["readOnlyHint"] is False, name
        assert annotations["destructiveHint"] is False, name


@given(P('a fixed dish "{name:Q}" of {kcal:d} kcal'))
def given_fixed_dish(chat, name, kcal):
    # Un guiso de 100 kcal por 100 g: los gramos de la receta son sus kcal.
    stew = chat.foods.get("Guiso") or chat.create_food("Guiso", 100, 100 * EGG_PROTEIN_PER_KCAL)
    chat.dishes = getattr(chat, "dishes", {})
    chat.dishes[name] = make_dish(chat, name, food=stew, grams=kcal, fixed=True)


@given(P('I have the dish "{name:Q}" I can scale'))
def given_scalable_dish(chat, name):
    chat.dishes = getattr(chat, "dishes", {})
    chat.dishes[name] = make_dish(chat, name, grams=300, min_grams=150, max_grams=600)


def _preview_meals(chat, slot):
    return [next(m for m in day["meals"] if m["slot"] == slot) for day in preview_days(chat)]


@then(P('every {slot:w} of the preview is "{dish:Q}" with the grams of its recipe'))
def then_recipe_grams(chat, slot, dish):
    recipe = [(i["food_id"], i["grams"]) for i in chat.dishes[dish]["ingredients"]]
    for meal in _preview_meals(chat, slot):
        assert meal["dish"] == dish
        assert meal["fixed"] is True
        assert [(i["food_id"], i["grams"]) for i in meal["ingredients"]] == recipe


@then(P('every {slot:w} of the preview is "{dish:Q}" with {grams:g} g of "{food:Q}"'))
def then_new_fixed_grams(chat, slot, dish, grams, food):
    for meal in _preview_meals(chat, slot):
        assert meal["dish"] == dish
        assert meal["fixed"] is True
        assert [(i["name"], i["grams"]) for i in meal["ingredients"]] == [(food, grams)]


def _preview_day(chat, weekday):
    return next(d for d in preview_days(chat) if d["weekday"] == weekday.lower())


@then(P("{weekday:w} in the preview adds up to {kcal:d} kcal, give or take {pct:d}%"))
def then_weekday_total(chat, weekday, kcal, pct):
    day = _preview_day(chat, weekday)
    assert abs(day["kcal"] - kcal) <= kcal * pct / 100, day


@then(P("{weekday:w} in the preview says it goes {kcal:d} kcal over its target, give or take {pct:d}%"))
def then_weekday_over(chat, weekday, kcal, pct):
    day = _preview_day(chat, weekday)
    assert abs(day["off_target_kcal"] - kcal) <= kcal * pct / 100, day


@when(P('the chat plans "{dish:Q}" for the {slot:w} of {day}'))
def when_plan_dish(chat, dish, slot, day):
    chat.call(
        "plan_dish",
        request_id=uuid.uuid4().hex,
        day=day,
        slot=slot,
        dish_id=chat.dishes[dish]["id"],
    )


@then(P('the {slot:w} of {day} is planned as "{dish:Q}", still to be confirmed'))
def then_planned_unconfirmed(chat, slot, day, dish):
    chat.content()
    assert _planned(chat, day, slot) == [(slot, dish, None)]


@then(P("the chat is told the {slot:w} of {day} has already passed"))
def then_told_passed(chat, slot, day):
    assert f"the {slot} of {day} has already passed" in chat.error()


@then(P("the chat is told the {slot:w} of {day} has already been said"))
def then_told_said(chat, slot, day):
    assert f"the {slot} of {day} has already been said" in chat.error()


# --- Cooking slots ----------------------------------------------------------------


def _week_plan(chat):
    """El plan de esta semana tal y como lo da la app, por día y hueco."""
    resp = chat.web.get(f"/api/plans/{this_monday().isoformat()}")
    assert resp.status_code == 200, resp.text
    return {(e["log_date"], e["slot"]): e for e in resp.json()["entries"]}


@then(P("the {slot:w} of {weekday:w} in the preview is a cooking slot of {kcal:d} kcal, "
        "give or take {pct:d}%, with its protein"))
def then_preview_cooking(chat, slot, weekday, kcal, pct):
    meal = next(m for m in _preview_day(chat, weekday)["meals"] if m["slot"] == slot)
    assert meal["cooking"] is True and meal["dish"] is None and meal["dish_id"] is None, meal
    assert meal["counted"] is True
    assert abs(meal["kcal"] - kcal) <= kcal * pct / 100, meal
    assert meal["protein"] > 0, meal


@then(P("the {slot:w} of {day} is planned as a cooking slot of {kcal:d} kcal, give or take {pct:d}%"))
def then_planned_cooking(chat, slot, day, kcal, pct):
    chat.content()
    entry = _week_plan_of(chat, day)[(day, slot)]
    assert entry["cooking"] is True, entry
    assert abs(entry["kcal"] - kcal) <= kcal * pct / 100, entry


def _week_plan_of(chat, day):
    monday = date.fromisoformat(day) - timedelta(days=date.fromisoformat(day).weekday())
    resp = chat.web.get(f"/api/plans/{monday.isoformat()}")
    assert resp.status_code == 200, resp.text
    return {(e["log_date"], e["slot"]): e for e in resp.json()["entries"]}


@then(P("the {slot:w} of {day} has no dish"))
def then_no_dish_planned(chat, slot, day):
    async def read(session):
        return await session.scalar(
            select(PlanEntry.dish_id)
            .join(Plan, Plan.id == PlanEntry.plan_id)
            .where(
                Plan.user_id == chat.user_id,
                PlanEntry.log_date == date.fromisoformat(day),
                PlanEntry.slot == slot,
            )
        )

    assert _planned(chat, day, slot) == []  # sin plato no casa con ningún plato
    assert _count(chat, PlanEntry, PlanEntry.log_date == date.fromisoformat(day),
                  PlanEntry.slot == slot) == 1
    assert chat.db(read) is None


@given(P("this week follows a plan with a cooking slot for the {slot:w} of {weekday:w}"))
def given_week_with_cooking_slot(chat, slot, weekday):
    """Un plan con un plato tuyo en cada comida y un hueco de cocina, y la semana
    generada por la app con él, como al abrir Semana."""
    given_dish_every_meal(chat)
    cooking = (WEEKDAYS.index(weekday.lower()), slot)

    async def add(session):
        session.add(
            Pauta(
                user_id=chat.user_id,
                active_from=this_monday(),
                entries=[
                    PautaEntry(
                        weekday=d,
                        slot=s,
                        dish_id=None if (d, s) == cooking else chat.meal_dishes[s]["id"],
                    )
                    for d in range(7)
                    for s in PAUTA_SLOTS
                ],
            )
        )

    chat.db(add)
    resp = chat.web.post("/api/plans", json={"week_start": this_monday().isoformat()})
    assert resp.status_code == 201, resp.text
    chat.week_before = _week_plan(chat)


@then(parsers.re(r"(?P<day>\d{4}-\d{2}-\d{2}) adds up to (?P<kcal>\d+) kcal, "
                 r"give or take (?P<pct>\d+)%"))
def then_day_adds_up(chat, day, kcal, pct):
    kcal, pct = int(kcal), int(pct)
    total = sum(e["kcal"] for (d, _), e in _week_plan(chat).items() if d == day)
    assert abs(total - kcal) <= kcal * pct / 100, total


@then(P("the answer shows {day} before and after"))
def then_before_after(chat, day):
    answer = chat.content()
    assert answer["before"]["date"] == answer["after"]["date"] == day
    before = {m["slot"]: m for m in answer["before"]["meals"]}
    after = {m["slot"]: m for m in answer["after"]["meals"]}
    assert before[answer["slot"]]["cooking"] is True
    assert after[answer["slot"]]["dish"] == answer["dish"]
    assert after[answer["slot"]]["cooking"] is False


@then("nothing was written in the food diary")
def then_no_diary(chat):
    assert _count(chat, LogEntry, LogEntry.user_id == chat.user_id) == 0


@then(P('the {slot:w} of {day} is "{dish:Q}" with the grams of its recipe'))
def then_planned_recipe(chat, slot, day, dish):
    chat.content()
    entry = _week_plan(chat)[(day, slot)]
    assert entry["dish_name"] == dish
    assert entry["grams"] == [i["grams"] for i in chat.dishes[dish]["ingredients"]]


@then(P("the other meals of {day} give way, so the day adds up to {kcal:d} kcal, "
        "give or take {pct:d}%"))
def then_others_give_way(chat, day, kcal, pct):
    after = _week_plan(chat)
    cooked = chat.content()["slot"]
    others = [s for s in PAUTA_SLOTS if s != cooked]
    for slot in others:
        assert after[(day, slot)]["kcal"] < chat.week_before[(day, slot)]["kcal"], slot
    total = sum(e["kcal"] for (d, _), e in after.items() if d == day)
    assert abs(total - kcal) <= kcal * pct / 100, total


@then(P("the meals of {first} and {second} do not move"))
def then_days_unmoved(chat, first, second):
    after = _week_plan(chat)
    for key, entry in chat.week_before.items():
        if key[0] in (first, second):
            assert after[key]["grams"] == entry["grams"], key


@when(parsers.re(r'the chat plans a new (?P<fixed>fixed )?dish "(?P<name>[^"]+)" of (?P<ings>.+) '
                 r"for the (?P<slot>\w+) of (?P<day>\d{4}-\d{2}-\d{2})"))
def when_plan_new_dish(chat, fixed, name, ings, slot, day):
    chat.call(
        "plan_dish",
        request_id=uuid.uuid4().hex,
        day=day,
        slot=slot,
        dish={"name": name, "ingredients": _ingredients(chat, ings), "fixed": bool(fixed)},
    )


@then(P('I have the dish "{name:Q}", fixed'))
def then_have_fixed_dish(chat, name):
    chat.content()

    async def read(session):
        return await session.scalar(
            select(Dish.is_block).where(Dish.user_id == chat.user_id, Dish.name == name)
        )

    assert chat.db(read) is True


@then(P('the chat is told "{text:Q}" is ambiguous, with "{first:Q}" and "{second:Q}" as candidates'))
def then_told_ambiguous(chat, text, first, second):
    message = chat.error()
    assert f'"{text}" is ambiguous' in message
    assert first in message and second in message


@then(P("the {slot:w} of {day} is still a cooking slot"))
def then_still_cooking(chat, slot, day):
    entry = _week_plan(chat)[(day, slot)]
    assert entry["cooking"] is True and entry["dish_id"] is None, entry


@when(P("I confirm the {slot:w} of {day} in the app"))
def when_confirm_in_app(chat, slot, day):
    entry = _week_plan(chat)[(day, slot)]
    chat.response = chat.web.patch(f"/api/plans/entries/{entry['id']}", json={"status": "done"})


@then("the app answers that the cooking slot needs a dish first")
def then_cooking_needs_dish(chat):
    assert chat.response.status_code == 422, chat.response.text
    assert chat.response.json()["detail"]["motivo"] == "un hueco de cocina se confirma con su plato"


@then(P("the plan in my profile has a cooking slot for the {slot:w} of {weekday:w}"))
def then_profile_cooking(chat, slot, weekday):
    chat.call("get_profile")
    meals = chat.content()["plan"]["meals"]
    meal = next(m for m in meals if m["weekday"] == weekday.lower() and m["slot"] == slot)
    assert meal["cooking"] is True and meal["dish"] is None and meal["dish_id"] is None, meal
    assert not any(m["cooking"] for m in meals if m is not meal)


# --- The shopping list ----------------------------------------------------------


@given(P('a food of mine "{name:Q}" from "{brand:Q}", sold in packs of {grams:d} g'))
def given_packed_food(chat, name, brand, grams):
    resp = chat.web.post("/api/foods", json={"name": name, "brand": brand, "kcal_100g": 110})
    assert resp.status_code == 201, resp.text
    chat.foods[name] = resp.json()

    # El envase no se teclea en la app: lo trae Open Food Facts con el código.
    async def put(session):
        (await session.get(Food, chat.foods[name]["id"])).package_grams = grams

    chat.db(put)


@given(P('the week of {monday} has {grams:d} g of "{food:Q}" planned for the {slot:w} of every day'))
def given_week_of(chat, monday, grams, food, slot):
    dish = make_dish(chat, f"Plato de {food}", food=chat.foods[food], grams=grams)
    start = date.fromisoformat(monday)

    async def add(session):
        session.add(
            Plan(
                user_id=chat.user_id,
                week_start=start,
                seed=0,
                entries=[
                    PlanEntry(
                        log_date=start + timedelta(days=d),
                        slot=slot,
                        dish_id=dish["id"],
                        grams_json=f"[{grams}]",
                    )
                    for d in range(7)
                ],
            )
        )

    chat.db(add)


@when(P("the chat reads the shopping list for the week of {monday}"))
def when_shopping_list(chat, monday):
    chat.call("get_shopping_list", week=monday)


@when("the chat reads the shopping list without saying the week")
def when_shopping_list_default(chat):
    chat.call("get_shopping_list")


@then(P("the chat's list is the app's list for the week of {monday}"))
def then_same_as_app(chat, monday):
    resp = chat.web.get(f"/api/plans/{monday}/shopping")
    assert resp.status_code == 200, resp.text
    app = [
        (aisle["name"], i["food_id"], i["name"], i["brand"], i["grams"], i["packs"])
        for aisle in resp.json()["aisles"]
        for i in aisle["items"]
    ]
    answer = chat.content()
    assert answer["planned"] is True
    assert [
        (i["aisle"], i["food_id"], i["name"], i["brand"], i["grams"], i["packages"])
        for i in answer["items"]
    ] == app


@then(P('the list has "{name:Q}" from "{brand:Q}": {grams:d} g in {packs:d} packs, in the aisle "{aisle:Q}"'))
def then_list_item(chat, name, brand, grams, packs, aisle):
    items = {i["name"]: i for i in chat.content()["items"]}
    item = items[name]
    assert (item["brand"], item["grams"], item["packages"], item["aisle"]) == (brand, grams, packs, aisle)


@then("nothing was sent to Taski")
def then_nothing_sent(chat):
    assert _count(chat, ShoppingRun) == 0


@then(P("the list is for the week of {monday}"))
def then_list_week(chat, monday):
    answer = chat.content()
    assert answer["week_start"] == monday
    assert answer["planned"] is True
    assert answer["items"]


@then(P("the chat is told there is no plan for the week of {monday}"))
def then_no_plan(chat, monday):
    answer = chat.content()
    assert answer["week_start"] == monday
    assert answer["planned"] is False
    assert answer["items"] == []
    assert "no plan" in answer["note"] and monday in answer["note"]


# --- Where I shop -----------------------------------------------------------------


@given(P('I shop at "{shops:Q}"'))
def given_shops(chat, shops):
    resp = chat.web.patch("/api/targets", json={"shops": shops.split(",")})
    assert resp.status_code == 200, resp.text


@then(P('the profile says I shop at "{shops:Q}"'))
def then_profile_shops(chat, shops):
    chat.call("get_profile")
    assert profile(chat)["shops"] == [s.strip() for s in shops.split(",")]
    assert profile(chat)["shops_from_diary"] is False


@then(P('the chat\'s list says to buy "{name:Q}" at "{shop:Q}"'))
def then_list_shop(chat, name, shop):
    chat.call("get_shopping_list", week="2026-12-07")
    items = chat.content()["items"]
    assert {i["name"]: i["shop"] for i in items}[name] == shop
