"""QA independiente de Energy Engine V2 (#450, épica #443).

Pruebas adversarias escritas por quien no escribió el código: casos que el
contrato (`docs/energia-v2.md`) fija y que las suites de cada track no cubrían
de punta a punta. Todo inventado: usuarios de prueba, 80 kg, nunca datos reales.

Si una prueba destapa un fallo, se queda marcada
`xfail(strict=True, reason="QA #450: …")` y el código de producción no se toca
desde aquí (`docs/energia-v2-validacion.md`).
"""

from __future__ import annotations

import asyncio
import itertools
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
import time_machine
from sqlalchemy import event

from app.activity import ACTIVITY_TIMEZONE, ActivitySessionIn
from app.activity_log import log_session
from app.auth import hash_password
from app.energy import KCAL_PASO_KG, blocks_energy
from app.energy_balance import FoodDay, balance_days
from app.energy_read import read_energy
from app.models import (
    BodyWeight,
    DailySteps,
    Day,
    Exercise,
    LogEntry,
    Plan,
    PlanEntry,
    SetEntry,
    User,
    WeeklyReview,
    Workout,
)
from app.nutrition import food_log_date

MADRID = ZoneInfo("Europe/Madrid")
KG = 80.0


# --- Arnés -----------------------------------------------------------------------


def run(sm, fn):
    async def go():
        async with sm() as session:
            out = await fn(session)
            await session.commit()
            return out

    return asyncio.run(go())


def new_user(sm, name):
    async def add(session):
        user = User(username=name, password_hash=hash_password("x"))
        session.add(user)
        await session.flush()
        return user.id

    return run(sm, add)


def entry(sm, user, day, kcal, slot):
    async def add(session):
        session.add(
            LogEntry(
                user_id=user,
                logged_at=datetime.combine(day, time(12), tzinfo=UTC),
                log_date=day,
                meal_slot=slot,
                food_name_snapshot="Pan sintético",
                grams=100.0,
                kcal=kcal,
            )
        )

    run(sm, add)


def weigh(sm, user, day, kg=KG):
    async def add(session):
        session.add(BodyWeight(user_id=user, measured_on=day, kg=kg))

    run(sm, add)


def steps(sm, user, day, n):
    async def add(session):
        session.add(DailySteps(user_id=user, date=day, steps=n))

    run(sm, add)


def profile(sm, user):
    async def put(session):
        u = await session.get(User, user)
        u.sex, u.height_cm, u.birth_year = "male", 180, 1990

    run(sm, put)


def plan(sm, user, day, statuses):
    async def add(session):
        p = Plan(user_id=user, week_start=day - timedelta(days=day.weekday()), seed=1)
        session.add(p)
        await session.flush()
        for slot, status in statuses.items():
            session.add(PlanEntry(plan_id=p.id, log_date=day, slot=slot, dish_id=1, status=status))

    run(sm, add)


def review_no(sm, user, review_date):
    async def add(session):
        session.add(WeeklyReview(user_id=user, review_date=review_date, answer="none"))

    run(sm, add)


def food(day, kcal, meals, *, finished=True, unknown=0, has_entries=True, target=None):
    return FoodDay(
        date=day,
        intake_kcal=kcal,
        unknown_kcal=unknown,
        meals=meals,
        target_kcal=target,
        finished=finished,
        has_entries=has_entries,
    )


def balances(sm, user, foods, today):
    as_of = datetime.combine(today, time(12), tzinfo=ACTIVITY_TIMEZONE)
    return run(sm, lambda s: balance_days(s, user, foods, as_of=as_of))


def login(client, sm, name):
    new_user(sm, name)
    r = client.post("/auth/login", json={"username": name, "password": "x"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def uid(sm, name):
    async def get(session):
        from sqlalchemy import select

        return (await session.execute(select(User.id).where(User.username == name))).scalar_one()

    return run(sm, get)


@pytest.fixture()
def sm(db_sessionmaker):
    return db_sessionmaker


@pytest.fixture()
def me(sm):
    return new_user(sm, "qa-me")


# --- 1. Seguridad: /api/energy exige sesión, y cada uno ve lo suyo -------------------


def test_energy_requires_a_token(unauthed_client):
    for path in ("/energy",):
        r = unauthed_client.get(path, params={"from": date.today().isoformat()})
        assert r.status_code == 401, (path, r.status_code)


def test_energy_rejects_a_forged_token(unauthed_client):
    r = unauthed_client.get(
        "/energy",
        params={"from": date.today().isoformat()},
        headers={"Authorization": "Bearer x.y.z"},
    )
    assert r.status_code == 401


def test_another_users_plan_never_closes_my_day(sm):
    """`_plan_dicho` lo lee `energy_balance`: el plan todo dicho de A no puede
    declarar completo el día de B (dos comidas, sin plan)."""
    today = date(2026, 12, 10)
    yday = today - timedelta(days=1)
    a, b = new_user(sm, "qa-a"), new_user(sm, "qa-b")
    plan(sm, a, yday, {"desayuno": "done", "comida": "done"})
    (got,) = balances(sm, b, [food(yday, 1500.0, 2)], today).values()
    assert got.intake_completeness == "unknown"
    assert "too_few_meals" in got.warnings
    assert got.balance_kcal is None
    # Y A, con el mismo día, sí queda declarado: el plan existe y es suyo.
    (mine,) = balances(sm, a, [food(yday, 1500.0, 2)], today).values()
    assert mine.intake_completeness == "declared"


def test_another_users_plan_unknown_never_opens_my_day(sm):
    today = date(2026, 12, 10)
    yday = today - timedelta(days=1)
    a, b = new_user(sm, "qa-a"), new_user(sm, "qa-b")
    plan(sm, a, yday, {"desayuno": "unknown", "comida": "done", "cena": "done"})
    (got,) = balances(sm, b, [food(yday, 2500.0, 3)], today).values()
    assert got.intake_completeness == "inferred_from_meals"
    assert "plan_meal_unknown" not in got.warnings


def test_another_users_week_answered_no_never_reaches_me(sm):
    """`_dias_sin_apuntar`: la revisión «No» de A no saca días de B."""
    today = date(2026, 12, 10)
    yday = today - timedelta(days=1)
    a, b = new_user(sm, "qa-a"), new_user(sm, "qa-b")
    review_no(sm, a, today)
    (got,) = balances(sm, b, [food(yday, 2500.0, 3)], today).values()
    assert got.intake_completeness == "inferred_from_meals"
    assert "week_answered_no" not in got.warnings
    (theirs,) = balances(sm, a, [food(yday, 2500.0, 3)], today).values()
    assert "week_answered_no" in theirs.warnings


def test_rest_energy_reads_only_my_diary(unauthed_stack):
    client, sm_ = unauthed_stack
    alice = login(client, sm_, "qa-alice")
    login(client, sm_, "qa-bob")
    bob_id = uid(sm_, "qa-bob")
    day = food_log_date(datetime.now(MADRID)) - timedelta(days=1)
    for slot in ("desayuno", "comida", "cena"):
        entry(sm_, bob_id, day, 900.0, slot)
    r = client.get("/energy", params={"from": day.isoformat(), "to": day.isoformat()}, headers=alice)
    assert r.status_code == 200, r.text
    (d,) = r.json()
    assert d["energy"]["intake_kcal"] is None
    assert d["energy"]["scenario"]["unknown_reasons"][0] == "no_entries"


# --- 2. Desconocido no es cero ---------------------------------------------------------


def test_an_empty_day_is_unknown_everywhere_not_zero(client):
    day = food_log_date(datetime.now(MADRID)) - timedelta(days=1)
    r = client.get("/energy", params={"from": day.isoformat(), "to": day.isoformat()})
    assert r.status_code == 200, r.text
    e = r.json()[0]["energy"]
    assert e["intake_kcal"] is None
    assert e["target_difference_kcal"] is None
    assert e["balance_kcal"] is None
    assert e["scenario"]["kcal"] is None and e["scenario"]["intake_kcal"] is None
    assert e["scenario"]["target_remaining_kcal"] is None
    assert "no_entries" in e["warnings"]


def test_entries_without_meal_slot_are_entries_but_not_meals(sm, me):
    """Tres entradas sin `meal_slot`: hay ingesta (escenario sale), pero no son
    tres comidas, así que el día no se infiere completo ni cierra el balance."""
    today = date(2026, 12, 10)
    yday = today - timedelta(days=1)
    profile(sm, me)
    weigh(sm, me, yday)
    steps(sm, me, yday, 8000)
    (got,) = balances(sm, me, [food(yday, 2400.0, 0)], today).values()
    assert got.balance_kcal is None
    assert got.intake_completeness == "unknown"
    assert "too_few_meals" in got.warnings and "no_entries" not in got.warnings
    assert got.scenario.kcal is not None and got.scenario.unknown_reasons == []


def test_rest_day_with_only_slotless_entries(client):
    """Lo mismo de punta a punta: `with_energy` cuenta comidas con `meal_slot`."""
    from app.db import get_session
    from app.main import app

    day = food_log_date(datetime.now(MADRID)) - timedelta(days=1)
    gen = app.dependency_overrides[get_session]()

    async def add():
        session = await gen.__anext__()
        from app.auth import get_current_user

        user = app.dependency_overrides[get_current_user]()
        for _ in range(3):
            session.add(
                LogEntry(
                    user_id=user,
                    logged_at=datetime.combine(day, time(12), tzinfo=UTC),
                    log_date=day,
                    meal_slot=None,
                    food_name_snapshot="Pan sintético",
                    grams=100.0,
                    kcal=800.0,
                )
            )
        await session.commit()
        await gen.aclose()

    asyncio.run(add())
    r = client.get("/energy", params={"from": day.isoformat(), "to": day.isoformat()})
    e = r.json()[0]["energy"]
    assert e["intake_kcal"] == 2400
    assert e["intake_completeness"] == "unknown"
    assert "too_few_meals" in e["warnings"] and "no_entries" not in e["warnings"]


# --- 3. Día alimentario frente a día civil: 03:59 / 04:00 y cambios de hora -----------

# Noches de cambio de hora de 2026 en Madrid y un día normal.
CORTES = [
    date(2026, 3, 29),  # 02:00 → 03:00 (CET → CEST)
    date(2026, 10, 25),  # 03:00 → 02:00 (CEST → CET): la hora 02:xx pasa dos veces
    date(2026, 6, 15),
]


@pytest.mark.parametrize("night", CORTES, ids=str)
@pytest.mark.parametrize(("hhmm", "status"), [((3, 59), "open"), ((4, 0), "closed")])
def test_scenario_day_status_flips_at_four_madrid(client, night, hhmm, status):
    """El día alimentario D−1 sigue abierto a las 03:59 de D y cierra a las 04:00,
    también las dos noches de cambio de hora. Y sus pasos son los del día
    **civil** D−1, no los de D (que ya ha empezado)."""
    prev = night - timedelta(days=1)
    r = client.put(
        "/steps",
        json={"days": [{"date": prev.isoformat(), "steps": 1111}, {"date": night.isoformat(), "steps": 2222}]},
    )
    assert r.status_code == 200, r.text
    instant = datetime(night.year, night.month, night.day, *hhmm, tzinfo=MADRID)
    with time_machine.travel(instant, tick=False):
        assert food_log_date(datetime.now(MADRID)) == (prev if status == "open" else night)
        r = client.get("/energy", params={"from": prev.isoformat(), "to": prev.isoformat()})
    assert r.status_code == 200, r.text
    e = r.json()[0]["energy"]
    assert e["scenario"]["day_status"] == status
    assert ("food_day_not_finished" in e["warnings"]) == (status == "open")
    assert e["steps"] == 1111


def test_at_0359_today_is_still_yesterday_and_tomorrow_is_refused(client):
    night = date(2026, 3, 29)
    instant = datetime(2026, 3, 29, 3, 59, tzinfo=MADRID)
    with time_machine.travel(instant, tick=False):
        # El día civil 29 ya empezó, pero el alimentario 29 aún no: pedirlo es futuro.
        r = client.get("/energy", params={"from": night.isoformat(), "to": night.isoformat()})
        assert r.status_code == 422
        r = client.get("/energy", params={"from": (night - timedelta(days=1)).isoformat()})
        assert r.status_code == 200 and len(r.json()) == 1


# --- 4. Rangos: 31 días en el límite, y una lectura para todos ------------------------


def test_31_days_read_32_refused(client):
    today = food_log_date(datetime.now(MADRID))
    r = client.get("/energy", params={"from": (today - timedelta(days=30)).isoformat()})
    assert r.status_code == 200 and len(r.json()) == 31
    assert all(d["energy"]["method"] == "energy/2" for d in r.json())
    r = client.get("/energy", params={"from": (today - timedelta(days=31)).isoformat()})
    assert r.status_code == 422


def test_balance_days_cost_does_not_grow_with_the_range(sm, me):
    """Una lectura por rango, no por día: las mismas consultas para 1 día que para 31."""
    today = date(2026, 12, 10)
    profile(sm, me)
    weigh(sm, me, today - timedelta(days=40))
    engine = sm.kw["bind"].sync_engine
    counted = []

    def count(*_):
        counted.append(1)

    def queries(n):
        counted.clear()
        # Fijar el inicio mantiene igual la búsqueda opcional de la pesada previa.
        first = today - timedelta(days=31)
        days = [food(first + timedelta(days=i), 2000.0, 3) for i in range(n)]
        event.listen(engine, "before_cursor_execute", count)
        try:
            balances(sm, me, days, today)
        finally:
            event.remove(engine, "before_cursor_execute", count)
        return len(counted)

    assert queries(31) == queries(1)


# --- 5. Pasos 0 frente a null, con cinta y sesión de series ---------------------------

# Lo que se registra (ActivitySessionIn) y cómo lo lee el motor (`BlockOut`: rangos en pares).
CINTA = {"kind": "run", "minutes": 27, "speed_kmh": 8, "incline_pct": 1, "in_step_count": True}
CINTA_LEIDA = {**CINTA, "minutes": (27, 27), "speed_kmh": (8, 8)}


def _treadmill_and_sets(sm, user, day, today):
    async def log(session):
        return await log_session(
            session, user, ActivitySessionIn(day=day, blocks=[CINTA]), today=today,
            channel="chat", source="chat", confirm_new_session=True,
        )

    run(sm, log)

    async def sets(session):
        d = (await session.execute(Day.__table__.select().where(Day.user_id == user, Day.date == day))).first()
        if d is None:
            dd = Day(user_id=user, date=day)
            session.add(dd)
            await session.flush()
            day_id = dd.id
        else:
            day_id = d.id
        w = Workout(day_id=day_id, name="Pierna QA")
        ex = Exercise(user_id=user, name="Sentadilla QA")
        session.add_all([w, ex])
        await session.flush()
        for n in range(4):
            moment = datetime.combine(day, time(18, 10 * n), tzinfo=UTC)
            session.add(SetEntry(workout_id=w.id, exercise_id=ex.id, set_index=n, reps=5, created_at=moment))

    run(sm, sets)


@pytest.mark.parametrize("n_steps", [None, 0, 2127, 20000])
def test_treadmill_plus_sets_steps_zero_vs_null(sm, me, n_steps):
    today = date(2026, 12, 10)
    yday = today - timedelta(days=1)
    weigh(sm, me, yday)
    if n_steps is not None:
        steps(sm, me, yday, n_steps)
    _treadmill_and_sets(sm, me, yday, today)
    (day,) = run(sm, lambda s: read_energy(s, me, yday, yday, today=today)).days
    assert len(day.sessions) == 2
    run_alone = blocks_energy([CINTA_LEIDA], KG, None)[0]  # sin presupuesto: nada descontado
    gross = (round(run_alone.low), round(run_alone.high))
    treadmill = next(s for s in day.sessions if "already_in_steps" in s.assumptions)
    if n_steps is None:
        # Sin fila de pasos: desconocido, no cero; el día es un suelo.
        assert day.steps is None and day.coverage == "partial"
        assert "steps_missing" in day.gaps
        assert treadmill.kcal == gross
    elif n_steps == 0:
        # 0 pasos registrados: no hay nada que descontar.
        assert day.steps == 0
        assert treadmill.kcal == gross
    else:
        # Nunca se descuenta más de lo que valen los pasos del día.
        cap = n_steps * KCAL_PASO_KG * KG
        assert gross[0] - treadmill.kcal[0] <= cap + 1
        assert gross[1] - treadmill.kcal[1] <= cap + 1
    # Las series no dependen de los pasos.
    other = next(s for s in day.sessions if s is not treadmill)
    assert "already_in_steps" not in other.assumptions


BLOCKS = [
    {"kind": "walk", "minutes": (30, 30), "in_step_count": True},
    {"kind": "walk", "minutes": (20, 40), "speed_kmh": (4, 5), "in_step_count": None},
    {"kind": "run", "minutes": (25, 25), "speed_kmh": (9, 9), "incline_pct": 1, "in_step_count": True},
    {"kind": "cardio", "minutes": (30, 30), "intensity": "moderate", "in_step_count": True},
    {"kind": "walk", "minutes": (15, 15), "in_step_count": False},
]


@pytest.mark.parametrize("n_steps", [0, 500, 3000, 8000, 30000])
@pytest.mark.parametrize("combo", [c for r in (1, 2, 3) for c in itertools.combinations(range(len(BLOCKS)), r)])
def test_deduction_never_exceeds_the_days_steps(n_steps, combo):
    """D1/D2: por muchos bloques que haya, lo descontado no pasa de lo que
    valen los pasos registrados, ni en el suelo ni en el techo."""
    blocks = [BLOCKS[i] for i in combo]
    gross = blocks_energy(blocks, KG, None)
    net = blocks_energy(blocks, KG, n_steps)
    cap = n_steps * KCAL_PASO_KG * KG + 1e-6
    assert sum(g.low - n.low for g, n in zip(gross, net)) <= cap
    assert sum(g.high - n.high for g, n in zip(gross, net)) <= cap
    for n in net:
        assert 0 <= n.low <= n.high


# --- 6. Escenario en un día cerrado, al lado del balance --------------------------------


def test_closed_day_scenario_survives_a_null_balance(sm, me):
    """Día pasado de dos comidas sin plan: el balance es nulo (no cierra), pero
    el escenario sale igual, cerrado, y no sustituye al balance."""
    today = date(2026, 12, 10)
    yday = today - timedelta(days=1)
    profile(sm, me)
    weigh(sm, me, yday)
    steps(sm, me, yday, 8000)
    (got,) = balances(sm, me, [food(yday, 1500.0, 2, target=2200.0)], today).values()
    assert got.balance_kcal is None
    assert got.scenario.day_status == "closed"
    # Redondeado una sola vez desde la referencia sin redondear: ±10 de la cuenta a mano.
    assert abs(got.scenario.kcal - (1500 - got.scenario.reference_kcal)) <= 10
    assert got.scenario.reference_kcal == got.mean_expenditure_kcal
    assert got.scenario.target_remaining_kcal == 700
    assert got.target_difference_kcal == -700


def test_closed_day_scenario_and_balance_are_independent(sm, me):
    today = date(2026, 12, 10)
    yday = today - timedelta(days=1)
    profile(sm, me)
    weigh(sm, me, yday)
    steps(sm, me, yday, 12000)
    (got,) = balances(sm, me, [food(yday, 2500.0, 3)], today).values()
    assert got.balance_kcal is not None
    # El balance usa el gasto del día (con sus 12000 pasos); el escenario, el habitual.
    assert got.expenditure_kcal is not None
    assert got.scenario.reference_kcal == got.mean_expenditure_kcal
    assert got.scenario.assumptions == ["intake_as_recorded", "habitual_expenditure", "activity_not_added"]
    # «activity_not_added» de verdad: el escenario no se mueve con la actividad del día.
    steps_more = new_user(sm, "qa-twin")
    profile(sm, steps_more)
    weigh(sm, steps_more, yday)
    steps(sm, steps_more, yday, 30000)
    (twin,) = balances(sm, steps_more, [food(yday, 2500.0, 3)], today).values()
    assert twin.scenario.kcal == got.scenario.kcal
    assert twin.active_kcal != got.active_kcal


# --- 7. Referencia: medida, fórmula, nula; y el peso que la acompaña -------------------


def test_formula_reference_with_a_single_weighing_says_last_and_its_date(sm, me):
    today = date(2026, 12, 10)
    profile(sm, me)
    weighed = today - timedelta(days=3)
    weigh(sm, me, weighed)
    (got,) = balances(sm, me, [food(today, 1000.0, 1, finished=False)], today).values()
    assert got.scenario.reference_source == "formula" == got.mean_expenditure_source
    assert got.reference_weight is not None
    assert got.reference_weight.basis == "last" and got.reference_weight.date == weighed


def test_measured_reference_matches_the_scenario(sm, me):
    """Medido: 14 días de 2900 kcal en tres comidas con peso estable."""
    with time_machine.travel(datetime(2026, 12, 10, 12, tzinfo=MADRID), tick=False):
        today = date(2026, 12, 10)
        for k in range(1, 15):
            for slot in ("desayuno", "comida", "cena"):
                entry(sm, me, today - timedelta(days=k), 2900.0 / 3, slot)
        for k in (1, 2, 15, 16):
            weigh(sm, me, today - timedelta(days=k))
        (got,) = balances(sm, me, [food(today, 1823.0, 2, finished=False, target=2569.0)], today).values()
    assert got.scenario.reference_source == "measured"
    assert got.scenario.reference_kcal == 2900
    assert got.scenario.kcal == -1080  # 1823 − 2900 = −1077 → −1080
    assert got.scenario.target_remaining_kcal == 746
    assert got.reference_weight.basis == "trend"


def test_measured_reference_skips_a_day_with_unknown_kcal(sm, me):
    """D3: un día de la ventana con una entrada sin kcal no hunde el medido."""
    with time_machine.travel(datetime(2026, 12, 10, 12, tzinfo=MADRID), tick=False):
        today = date(2026, 12, 10)
        for k in range(1, 16):
            for slot in ("desayuno", "comida", "cena"):
                entry(sm, me, today - timedelta(days=k), 2900.0 / 3, slot)
        entry(sm, me, today - timedelta(days=3), None, "snack")
        for k in (1, 2, 16, 17):
            weigh(sm, me, today - timedelta(days=k))
        (got,) = balances(sm, me, [food(today, 1000.0, 1, finished=False)], today).values()
    assert got.scenario.reference_source == "measured"
    assert got.scenario.reference_kcal == 2900


def test_no_reference_at_all(sm, me):
    today = date(2026, 12, 10)
    (got,) = balances(sm, me, [food(today, 1823.0, 2, finished=False, target=2569.0)], today).values()
    assert got.mean_expenditure_kcal is None and got.reference_weight is None
    assert got.scenario.kcal is None and got.scenario.reference_kcal is None
    assert got.scenario.unknown_reasons == ["reference_unknown"]
    # «Te quedan» no depende de la referencia.
    assert got.scenario.target_remaining_kcal == 746


def test_stale_weighing_no_longer_moves_the_reference(sm, me):
    """R1, decidido el 2026-12-10: el gasto habitual usa la misma política de
    peso que el motor de actividad, pesadas de hasta 30 días. Una de hace 400
    días ya no es peso: sin otra, no hay `reference_weight`, la fórmula no tiene
    con qué y el escenario lo dice (`reference_unknown`), en vez de apoyarse en
    un peso de hace un año."""
    today = date(2026, 12, 10)
    profile(sm, me)
    old = today - timedelta(days=400)
    weigh(sm, me, old)
    (got,) = balances(sm, me, [food(today - timedelta(days=1), 2000.0, 3)], today).values()
    assert got.reference_weight is None
    assert got.mean_expenditure_kcal is None
    assert got.scenario.kcal is None
    assert "reference_unknown" in got.scenario.unknown_reasons
    assert got.active_kcal is None and got.active_coverage == "none"


# --- 8. Compatibilidad de los campos de siempre -------------------------------------


def test_legacy_fields_keep_their_shape(client):
    day = food_log_date(datetime.now(MADRID))
    e = client.get("/energy", params={"from": day.isoformat()}).json()[0]["energy"]
    for key in (
        "method", "sessions", "steps", "active_kcal", "active_coverage",
        "mean_expenditure_kcal", "mean_expenditure_source", "expenditure_kcal",
        "expenditure_method", "intake_kcal", "target_difference_kcal",
        "balance_kcal", "balance_sign", "warnings",
    ):
        assert key in e, key
    assert e["balance_sign"] == "intake_minus_expenditure"
    assert e["scenario"]["kind"] == "intake_minus_habitual"
    assert e["method"] == "energy/2"


@pytest.mark.parametrize("intake", [1823.0, 1823.5, 1824.5, 2568.5, 2569.0, 2570.5, 0.4])
def test_remaining_is_exactly_minus_the_target_difference(sm, me, intake):
    """«Te quedan» y «comido − objetivo» son la misma cifra con el signo
    cambiado, también en las mitades (redondeo a par en los dos lados)."""
    today = date(2026, 12, 10)
    (got,) = balances(sm, me, [food(today, intake, 2, finished=False, target=2569.0)], today).values()
    assert got.scenario.target_remaining_kcal == -got.target_difference_kcal
