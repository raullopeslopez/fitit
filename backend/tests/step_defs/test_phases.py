"""Las fases: con nombre, fecha de inicio e historial (#477)."""

from datetime import date, timedelta

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.resumen_datos import comer_dia_entero, contar_carrera

scenarios("../features/phases.feature")


def _dia(atras: int) -> str:
    return (date.today() - timedelta(days=atras)).isoformat()


def _empezar(client, kind, atras=0):
    return client.post("/phases", json={"kind": kind, "started_on": _dia(atras)})


def _fases(client):
    resp = client.get("/phases")
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture()
def fases(client):
    # Las de los `Then` se leen siempre frescas: un `When` puede haberlas cambiado.
    return lambda: _fases(client)


# --- Given / When ------------------------------------------------------------


@given(parsers.parse('I started a "{kind}" phase {n:d} days ago'))
@when(parsers.parse('I start a "{kind}" phase {n:d} days ago'))
def start_ago(client, kind, n):
    resp = _empezar(client, kind, n)
    assert resp.status_code == 201, resp.text


@given(parsers.parse('I started a "{kind}" phase today'))
@when(parsers.parse('I start a "{kind}" phase'))
def start_today(client, kind):
    resp = _empezar(client, kind)
    assert resp.status_code == 201, resp.text


@when(parsers.parse('I try to start a "{kind}" phase {n:d} days from now'), target_fixture="intento")
def try_future(client, kind, n):
    return _empezar(client, kind, -n)


@when(parsers.parse('I try to start a "{kind}" phase {n:d} days ago'), target_fixture="intento")
def try_ago(client, kind, n):
    return _empezar(client, kind, n)


@when(parsers.parse('I set my goal to "{kind}" in the profile'))
def set_goal(client, kind):
    resp = client.patch("/targets", json={"goal": kind})
    assert resp.status_code == 200, resp.text


@when("I ask for my phases")
def ask(client):
    _fases(client)


@given(parsers.parse("my daily target is {kcal:d} kcal"))
def given_target(client, kcal):
    resp = client.post("/targets/accept", json={"kcal": kcal})
    assert resp.status_code == 200, resp.text


@given("today's diary has been read", target_fixture="leido")
def given_day_read(client):
    leido = client.get("/food-log").json()["target_kcal"]
    assert leido is not None
    return leido


@given(parsers.parse("I weighed {kg:g} kg {n:d} days ago"))
def given_weighed(client, kg, n):
    resp = client.post("/body-weight", json={"measured_on": _dia(n), "kg": kg})
    assert resp.status_code == 201, resp.text


@given(parsers.parse("I ate {kcal:d} kcal {n:d} days ago"))
def given_ate(client, kcal, n):
    resp = client.post("/foods", json={"name": "Comida de prueba", "kcal_100g": 100})
    food = resp.json() if resp.status_code == 201 else resp.json()["detail"]["food"]
    # 100 kcal/100 g: los gramos son las kcal. A mediodía, lejos del corte de las 04:00.
    resp = client.post(
        "/food-log",
        json={"food_id": food["id"], "grams": kcal, "logged_at": f"{_dia(n)}T13:00:00+01:00"},
    )
    assert resp.status_code == 201, resp.text


@given(parsers.parse("I ate a whole day of {kcal:d} kcal {n:d} days ago"))
def given_whole_day(client, kcal, n):
    comer_dia_entero(client, kcal, n)


@given(parsers.parse("I told the chat I ran {n:d} days ago"))
def given_told(client, n):
    contar_carrera(client, n)


@given(parsers.parse("I trained {n:d} days ago"))
def given_trained(client, n):
    workout = client.post("/workouts", json={"date": _dia(n)}).json()
    resp = client.post(
        f"/workouts/{workout['id']}/sets", json={"exercise_name": "Remo", "reps": 8, "weight": 60}
    )
    assert resp.status_code == 201, resp.text


# --- Then --------------------------------------------------------------------


def _anterior(fases, kind):
    (fase,) = [f for f in fases()["previous"] if f["kind"] == kind]
    return fase


@then("I have no current phase")
def then_no_current(fases):
    assert fases()["current"] is None


@then("I have no previous phases")
def then_no_previous(fases):
    assert fases()["previous"] == []


@then(parsers.parse('my current phase is "{kind}" since today'))
def then_current_today(fases, kind):
    actual = fases()["current"]
    assert (actual["kind"], actual["started_on"], actual["ended_on"]) == (kind, _dia(0), None)


@then(parsers.parse('my current phase is "{kind}" since {n:d} days ago'))
def then_current_ago(fases, kind, n):
    actual = fases()["current"]
    assert (actual["kind"], actual["started_on"]) == (kind, _dia(n))


@then(parsers.parse("it has lasted {n:d} days"))
def then_lasted(fases, n):
    assert fases()["current"]["days"] == n


@then(parsers.parse('my goal is "{kind}"'))
def then_goal(client, kind):
    assert client.get("/targets").json()["goal"] == kind


@then(parsers.parse('my previous phases are "{kinds}"'))
def then_previous(fases, kinds):
    assert [f["kind"] for f in fases()["previous"]] == kinds.split('", "')


@then(parsers.parse('the "{kind}" phase ended {n:d} days ago'))
def then_ended(fases, kind, n):
    assert _anterior(fases, kind)["ended_on"] == _dia(n)


@then("what today's diary says I was aiming for has not moved")
def then_frozen(client, leido):
    assert client.get("/food-log").json()["target_kcal"] == leido


@then("the phase is refused")
def then_refused(intento):
    assert intento.status_code == 422, intento.text


@then(parsers.parse("the current phase went from {desde:g} to {hasta:g} kg"))
def then_weights(fases, desde, hasta):
    actual = fases()["current"]
    assert (actual["start_kg"], actual["end_kg"]) == (desde, hasta)


@then(parsers.parse("the current phase changed {delta:g} kg"))
def then_change(fases, delta):
    assert fases()["current"]["change_kg"] == pytest.approx(delta)


@then(parsers.parse('the "{kind}" phase changed {delta:g} kg'))
def then_change_previous(fases, kind, delta):
    assert _anterior(fases, kind)["change_kg"] == pytest.approx(delta)


@then(parsers.parse("the current phase averaged {kcal:d} kcal a day over {full:d} whole days"))
def then_average(fases, kcal, full):
    actual = fases()["current"]
    assert (actual["kcal_per_day"], actual["full_days"]) == (kcal, full)


@then(parsers.parse("the current phase has {n:d} sessions"))
def then_sessions(fases, n):
    assert fases()["current"]["sessions"] == n


@then("the current phase change in weight is unknown")
def then_change_unknown(fases):
    assert fases()["current"]["change_kg"] is None


@then("the current phase average is unknown")
def then_average_unknown(fases):
    actual = fases()["current"]
    assert actual["kcal_per_day"] is None
    assert (actual["logged_days"], actual["full_days"]) == (0, 0)


@then(parsers.parse("the current phase averaged {kcal:d} kcal on training days"))
def then_training(fases, kcal):
    assert fases()["current"]["kcal_training_days"] == kcal


@then(parsers.parse("the current phase averaged {kcal:d} kcal on rest days"))
def then_rest(fases, kcal):
    assert fases()["current"]["kcal_rest_days"] == kcal
