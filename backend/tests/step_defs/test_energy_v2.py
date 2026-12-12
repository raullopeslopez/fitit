"""Pasos de `energy_v2.feature`: el escenario y el cierre del día en `energy` (#449).

El arnés (el chat que habla con `/mcp` por la app de verdad) es el de
`test_mcp_food.py`. Todo inventado: usuario de prueba de 80 kg
(`tests/sinteticos_energia.py`).

Los días de comida son días **alimentarios** (corte a las 04:00, `food_log_date`)
y los de pasos y pesadas, civiles: así el escenario no depende de la hora a la
que corra la suite.
"""

from datetime import datetime, timedelta

import time_machine
from pytest_bdd import given, scenarios, then, when

from app.activity import activity_date
from app.models import BodyWeight, ExternalIdentity, Plan, PlanEntry, User, WeeklyReview
from app.nutrition import food_log_date
from app.intake_completeness import intake_completeness
from tests.sinteticos_energia import ANTES_DE_CENAR, CIERRE
from test_mcp_food import (  # noqa: F401 — `chat` y `signing_key` son fixtures
    DIARY_TIMEZONE,
    ISSUER,
    SUBJECT,
    P,
    chat,
    signing_key,
)

scenarios("../features/energy_v2.feature")


def now():
    return datetime.now(DIARY_TIMEZONE)


def food_day(word):
    return food_log_date(now()) - timedelta(days={"yesterday": 1, "today": 0}[word])


def civil_day(word):
    return activity_date(now()) - timedelta(days={"yesterday": 1, "today": 0}[word])


def r10(x):
    return int(round(x / 10.0)) * 10


def energy(chat):
    return chat.single["energy"]


def scenario(chat):
    return energy(chat)["scenario"]


# --- Background -----------------------------------------------------------------


@given("my chat account is linked to my Fitit diary")
def given_linked(chat):
    async def add(session):
        session.add(ExternalIdentity(issuer=ISSUER, subject=SUBJECT, user_id=chat.user_id))

    chat.db(add)


@given(P('the chat calls as client "{client_id:Q}"'))
def given_client(chat, client_id):
    chat.client_id = client_id


@given(P('reading is granted to client "{client_id:Q}"'))
def given_read_grant(chat, client_id):
    chat.grant(client_id, access="read")


# --- Datos -----------------------------------------------------------------------


@given(P("my kcal target is {kcal:d}"))
def given_target(chat, kcal):
    async def put(session):
        (await session.get(User, chat.user_id)).objetivo_kcal = kcal

    chat.db(put)


@given(P("my profile is male, {cm:d} cm, born in {year:d}"))
def given_profile(chat, cm, year):
    r = chat.web.patch("/api/targets", json={"sex": "male", "height_cm": cm, "birth_year": year})
    assert r.status_code == 200, r.text


def weigh(chat, days_ago, kg):
    async def add(session):
        session.add(
            BodyWeight(user_id=chat.user_id, measured_on=civil_day("today") - timedelta(days=days_ago), kg=kg)
        )

    chat.db(add)


@given(P("I weighed {kg:d} kg yesterday"))
def given_weight(chat, kg):
    weigh(chat, 1, kg)


@given(P("the phone synced {steps:d} steps for {word}"))
def given_steps(chat, steps, word):
    r = chat.web.put("/api/steps", json={"days": [{"date": civil_day(word).isoformat(), "steps": steps}]})
    assert r.status_code == 200, r.text


HOURS = {"desayuno": 9, "comida": 14, "snack": 18, "cena": 21}
SLOTS = {"breakfast": "desayuno", "lunch": "comida", "snack": "snack", "dinner": "cena"}


def eat(chat, day, total, slots, *, at_now=False):
    """`total` kcal de un pan de 100 kcal/100 g, repartidas entre `slots`."""
    if "Pan" not in chat.foods:
        chat.create_food("Pan", 100)
    for n, slot in enumerate(slots):
        grams = total // len(slots) + (total % len(slots) if n == 0 else 0)
        if at_now:
            # Hoy se come ahora: el día alimentario en curso, sea la hora que sea.
            moment = now()
        else:
            moment = datetime(day.year, day.month, day.day, HOURS[slot], tzinfo=DIARY_TIMEZONE)
        chat.log_in_app("Pan", grams, slot=slot, logged_at=moment.isoformat())


@given(P("for the last {n:d} days I ate {kcal:d} kcal a day in three meals, weighing a steady {kg:d} kg"))
def given_history(chat, n, kcal, kg):
    # Peso constante: la corrección del medido es cero y el gasto medido es la
    # media de lo comido, exacta (`targets.gasto_medido`).
    today = food_day("today")
    for k in range(1, n + 1):
        eat(chat, today - timedelta(days=k), kcal, ["desayuno", "comida", "cena"])
    # Dos pesadas en cada mitad, separadas más de 14 días.
    for days_ago in (1, 2, n + 1, n + 2):
        weigh(chat, days_ago, kg)


@given(P("today I ate {kcal:d} kcal over breakfast and lunch"))
def given_today_two(chat, kcal):
    eat(chat, food_day("today"), kcal, ["desayuno", "comida"], at_now=True)


@given("today I also ate something whose kcal nobody knows")
def given_unknown(chat):
    chat.create_food("Misterio", None)
    chat.log_in_app("Misterio", 100, slot="snack")


@given(P("yesterday I ate {kcal:d} kcal over {meals}"))
def given_yesterday(chat, kcal, meals):
    words = meals.replace(" and ", ", ").split(", ")
    eat(chat, food_day("yesterday"), kcal, [SLOTS[w] for w in words])


def plan(chat, statuses):
    day = food_day("yesterday")

    async def add(session):
        p = Plan(user_id=chat.user_id, week_start=day - timedelta(days=day.weekday()), seed=1)
        session.add(p)
        await session.flush()
        for slot, status in statuses.items():
            session.add(PlanEntry(plan_id=p.id, log_date=day, slot=slot, dish_id=1, status=status))

    chat.db(add)


def matches(fixture, statuses):
    """El plan montado es el del fixture, y el fixture da lo que promete."""
    kw = CIERRE[fixture]["kwargs"]
    assert len(statuses) == kw["plan_meals"]
    assert sum(s is not None for s in statuses.values()) == kw["plan_said"]
    assert sum(s == "unknown" for s in statuses.values()) == kw["plan_unknown"]
    got = intake_completeness(**kw)
    want = CIERRE[fixture]["espera"]
    assert (got.completeness, got.closed_for_balance, got.reasons) == (
        want["intake_completeness"],
        want["closed"],
        want["reasons"],
    )


@given("yesterday's plan had breakfast and lunch, both said")
def given_plan_said(chat):
    statuses = {"desayuno": "done", "comida": "swapped"}
    matches("dos_comidas_dichas", statuses)
    plan(chat, statuses)


@given("yesterday's plan had four meals, one answered «no sé»")
def given_plan_unknown(chat):
    statuses = {"desayuno": "done", "comida": "done", "snack": "unknown", "cena": "done"}
    matches("cuatro_con_hueco", statuses)
    plan(chat, statuses)


@given("the weekly review covering yesterday was answered «No»")
def given_week_no(chat):
    async def add(session):
        session.add(
            WeeklyReview(user_id=chat.user_id, review_date=food_day("today"), answer="none")
        )

    chat.db(add)


# --- Leer ------------------------------------------------------------------------


@when(P("the chat reads {word}'s food day"))
def when_read(chat, word):
    chat.word = word
    chat.call("get_day", day=food_day(word).isoformat())
    chat.single = chat.content()


# --- El escenario ----------------------------------------------------------------


@then(P("the scenario is {kcal:d} kcal against a measured usual expenditure of {ref:d}"))
def then_scenario(chat, kcal, ref):
    s = scenario(chat)
    assert s["kind"] == "intake_minus_habitual"
    assert s["kcal"] == kcal == ANTES_DE_CENAR["espera"]["kcal"]
    assert s["intake_kcal"] == 1823
    assert s["reference_kcal"] == ref
    assert s["reference_source"] == "measured"
    assert s["reference_limitations"] == []
    assert s["day_status"] == "open"
    assert s["unknown_reasons"] == []
    assert s["assumptions"] == ["intake_as_recorded", "habitual_expenditure", "activity_not_added"]
    assert energy(chat)["mean_expenditure_kcal"] == ref
    assert energy(chat)["mean_expenditure_source"] == "measured"


@then(P("{kcal:d} kcal are left of the target"))
def then_remaining(chat, kcal):
    assert scenario(chat)["target_remaining_kcal"] == kcal
    assert energy(chat)["target_difference_kcal"] == -kcal


@then("nothing is said about what is left of the target")
def then_no_remaining(chat):
    assert scenario(chat)["target_remaining_kcal"] is None
    assert energy(chat)["target_difference_kcal"] is None


@then("the scenario does not add today's activity")
def then_no_activity(chat):
    e = energy(chat)
    # Los pasos de hoy salen al lado, como suelo, y el escenario no los toca.
    assert e["steps"] == 3000
    assert e["active_kcal"] is not None and e["active_kcal"][0] > 0
    assert e["active_coverage"] == "partial"
    assert e["scenario"]["kcal"] == r10(1823 - 2910)


@then("the balance is unknown, because the day is not over and two meals may not be all")
def then_open_balance(chat):
    e = energy(chat)
    assert e["balance_kcal"] is None and e["expenditure_kcal"] is None
    assert "food_day_not_finished" in e["warnings"]
    assert "too_few_meals" in e["warnings"]
    assert "intake_maybe_incomplete" not in e["warnings"]
    assert e["intake_completeness"] == "unknown"


@then(P("the usual expenditure comes with my {kg:d} kg trend weight of yesterday"))
def then_weight(chat, kg):
    assert energy(chat)["reference_weight"] == {
        "kg": kg,
        "basis": "trend",
        "date": civil_day("yesterday").isoformat(),
    }


@then(P('the energy method is "{method:Q}"'))
def then_method(chat, method):
    assert energy(chat)["method"] == method


@then(P('the scenario is unknown because "{reason:Q}"'))
def then_unknown(chat, reason):
    s = scenario(chat)
    assert s["kcal"] is None
    assert s["unknown_reasons"] == [reason]


@then("the usual expenditure is still shown, from the formula")
def then_formula(chat):
    s = scenario(chat)
    assert s["reference_source"] == "formula"
    assert s["reference_kcal"] is not None
    assert s["reference_kcal"] == energy(chat)["mean_expenditure_kcal"]
    assert s["intake_kcal"] is None and energy(chat)["intake_kcal"] is None
    assert energy(chat)["reference_weight"]["basis"] == "last"


@then("the scenario of the closed day is what I ate minus my usual expenditure")
def then_closed_scenario(chat):
    e = energy(chat)
    s = e["scenario"]
    assert s["day_status"] == "closed"
    assert s["reference_source"] == "formula"
    # Una sola vez a 10 kcal, sobre las cifras sin redondear: no se puede
    # rehacer exacto desde mean_expenditure_kcal, pero sí acotar.
    assert abs(s["kcal"] - (2500 - e["mean_expenditure_kcal"])) <= 10
    assert s["kcal"] % 10 == 0


# --- Cierre del día ----------------------------------------------------------------


@then(P('the balance is there, and the intake completeness is "{value:Q}"'))
def then_balance(chat, value):
    e = energy(chat)
    assert e["intake_completeness"] == value
    assert e["balance_kcal"] is not None
    low, high = e["expenditure_kcal"]
    assert e["balance_kcal"] == [r10(e["intake_kcal"] - high), r10(e["intake_kcal"] - low)]
    for code in ("food_day_not_finished", "too_few_meals", "plan_meal_unknown", "week_answered_no"):
        assert code not in e["warnings"]


@then(P('the balance is unknown because "{reason:Q}", and the intake completeness is "{value:Q}"'))
def then_no_balance(chat, reason, value):
    e = energy(chat)
    assert e["balance_kcal"] is None
    assert e["expenditure_kcal"] is not None
    assert reason in e["warnings"]
    assert e["intake_completeness"] == value


# --- Paridad REST / MCP ----------------------------------------------------------------


@then(P("the app reads the same energy for {word}"))
def then_app_same(chat, word):
    day = food_day(word).isoformat()
    as_of = datetime.fromisoformat(chat.single["energy"]["projection"]["window"]["as_of"])
    with time_machine.travel(as_of, tick=False):
        resp = chat.web.get("/api/energy", params={"from": day, "to": day})
    assert resp.status_code == 200, resp.text
    (read,) = resp.json()
    assert read["date"] == day
    assert read["energy"] == chat.single["energy"]


# --- Instrucciones -------------------------------------------------------------------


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


def rule_19(chat):
    instructions = chat.result["instructions"]
    start = instructions.index("19. Energy")
    return instructions[start : instructions.index("\n20. ", start)]


@then("Fitit tells it the scenario is not a forecast nor the balance")
def then_not_forecast(chat):
    rule = rule_19(chat)
    assert "`scenario`" in rule
    assert "if the day ended now" in rule
    assert "not a forecast" in rule and "not the real balance" in rule


@then("never to add today's activity to it nor to eat the activity back")
def then_no_activity_rule(chat):
    rule = rule_19(chat)
    assert "never add today's activity" in rule
    assert "never suggest eating the activity kcal back" in rule


@then("to say why it is unknown, and where the usual expenditure comes from")
def then_say_why(chat):
    rule = rule_19(chat)
    for field in ("`unknown_reasons`", "`reference_source`", "`reference_weight`", "`target_remaining_kcal`"):
        assert field in rule
