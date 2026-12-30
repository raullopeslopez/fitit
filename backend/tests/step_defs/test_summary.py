"""El Resumen de un vistazo (#532)."""

import re

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.resumen_datos import comer, comer_dia_entero, contar_carrera, dia

scenarios("../features/summary.feature")


def _numeros(texto: str) -> list[float]:
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", texto)]


@given(parsers.parse('a "{kind}" phase that started {n:d} days ago'))
def given_phase(client, kind, n):
    assert client.post("/phases", json={"kind": kind, "started_on": dia(n)}).status_code == 201


@given(parsers.re(r"I weighed (?P<kgs>[\d., and]+) kg (?P<dias>[\d, and]+) days ago"))
def given_weighed(client, kgs, dias):
    for kg, n in zip(_numeros(kgs), _numeros(dias), strict=True):
        resp = client.post("/body-weight", json={"measured_on": dia(int(n)), "kg": kg})
        assert resp.status_code == 201, resp.text


@given(parsers.parse("I ate a whole day of {kcal:d} kcal {n:d} days ago"))
def given_whole_day(client, kcal, n):
    comer_dia_entero(client, kcal, n)


@given(parsers.parse("only a snack of {kcal:d} kcal {n:d} days ago"))
def given_snack(client, kcal, n):
    comer(client, kcal, n)


@given(parsers.re(r"I ran (?P<dias>[\d, and]+) days ago"))
def given_ran(client, dias):
    for n in _numeros(dias):
        contar_carrera(client, int(n))


@given(parsers.re(r"I walked (?P<pasos>[\d, and]+) steps (?P<dias>[\d, and]+) days ago"))
def given_walked(client, pasos, dias):
    filas = [
        {"date": dia(int(n)), "steps": int(p)}
        for p, n in zip(_numeros(pasos), _numeros(dias), strict=True)
    ]
    poner_pasos(client, filas)


def poner_pasos(client, filas):
    resp = client.put("/steps", json={"days": filas})
    assert resp.status_code == 200, resp.text


@when("I open the summary", target_fixture="resumen")
def open_summary(client):
    resp = client.get("/summary")
    assert resp.status_code == 200, resp.text
    return resp.json()


@then(parsers.parse("my average weight is {kg:g} kg over {n:d} weigh-ins"))
def then_average(resumen, kg, n):
    assert (resumen["weight"]["kg"], resumen["weight"]["averaged"]) == (kg, n)


@then(parsers.parse("it is {kg:g} kg less than {n:d} days ago"))
def then_change(resumen, kg, n):
    peso = resumen["weight"]
    assert peso["change_kg"] == pytest.approx(-kg)
    assert peso["since"] == dia(n)


@then(parsers.parse("the weigh-in of {n:d} days ago has no average of its own"))
def then_gap(resumen, n):
    (una,) = [w for w in resumen["weight"]["weigh_ins"] if w["measured_on"] == dia(n)]
    assert una["average_kg"] is None


@then("there is no change in weight yet")
def then_no_change(resumen):
    assert resumen["weight"]["change_kg"] is None


@then("my average weight is unknown")
def then_unknown(resumen):
    assert resumen["weight"]["kg"] is None


@then(parsers.parse("my last weigh-in was {kg:g} kg"))
def then_last(resumen, kg):
    assert resumen["weight"]["last"]["kg"] == kg


@then(parsers.parse("the period has {n:d} days"))
def then_days(resumen, n):
    assert resumen["period"]["days"] == n


@then("the period has 0 days and nothing in it")
def then_empty(resumen):
    p = resumen["period"]
    assert (p["days"], p["weeks"], p["kcal_per_day"], p["sessions"], p["steps_per_day"]) == (
        0, [], None, None, None,
    )


@then(parsers.parse("I averaged {kcal:d} kcal over {n:d} whole days"))
def then_kcal(resumen, kcal, n):
    assert (resumen["period"]["kcal_per_day"], resumen["period"]["full_days"]) == (kcal, n)


@then(parsers.parse("I trained {n:d} times, and {antes:d} the four weeks before"))
def then_sessions(resumen, n, antes):
    p = resumen["period"]
    assert (p["sessions"], p["previous_sessions"]) == (n, antes)


@then(parsers.parse("I trained {n:d} times, with no four weeks before"))
def then_sessions_alone(resumen, n):
    p = resumen["period"]
    assert (p["sessions"], p["previous_sessions"], p["previous_steps_per_day"]) == (n, None, None)


@then(parsers.parse("I averaged {n:d} steps, and {antes:d} the four weeks before"))
def then_steps(resumen, n, antes):
    p = resumen["period"]
    assert (p["steps_per_day"], p["previous_steps_per_day"]) == (n, antes)


@then("the weeks averaged unknown, unknown, 2700 and 2400 kcal")
def then_weeks_kcal(resumen):
    assert [w["kcal_per_day"] for w in resumen["period"]["weeks"]] == [None, None, 2700, 2400]


@then("the weeks had 1, 0, 0 and 1 sessions")
def then_weeks_sessions(resumen):
    assert [w["sessions"] for w in resumen["period"]["weeks"]] == [1, 0, 0, 1]


@then("I have no phase in the summary")
def then_no_phase(resumen):
    assert resumen["phase"] is None
    assert resumen["previous"] == []
