"""La semana generada, de punta a punta."""

from datetime import UTC, date, datetime, time, timedelta, timezone

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from app.main import app
from app.routers import rules as rules_router
from app.routers.plans import get_meal_estimator

scenarios("../features/plan_week.feature")

HUECOS = ("desayuno", "comida", "cena", "snack")


def _food(client, name, **por_100g):
    resp = client.post("/foods", json={"name": name, **por_100g})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _dish(client, name, food_id, **extra):
    body = {
        "name": name,
        "servings": 1,
        "ingredients": [{"food_id": food_id, "grams": 150}],
        **extra,
    }
    resp = client.post("/dishes", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


@given(parsers.parse("today is {hoy}"))
def given_today(monkeypatch, hoy):
    # El reloj del router de reglas, que es el que fecha el alta (`active_from`).
    fijo = datetime.fromisoformat(hoy).replace(hour=12, tzinfo=UTC)

    class Reloj(datetime):
        @classmethod
        def now(cls, tz=None):
            return fijo if tz is None else fijo.astimezone(tz)

    monkeypatch.setattr(rules_router, "datetime", Reloj)


@given(parsers.parse("a repertoire of {cuantos:d} dishes"), target_fixture="repertorio")
def given_repertoire(client, cuantos):
    # Con familia: un alimento sin clasificar haría que una regla de grupo
    # contestara «no puedo saberlo», que es correcto y no es lo que se comprueba.
    food = _food(
        client,
        "Pollo",
        kcal_100g=165,
        protein_100g=31,
        fat_100g=3.6,
        carbs_100g=0,
        familia="carne",
    )
    return [_dish(client, f"Plato {i}", food) for i in range(1, cuantos + 1)]


@given(
    parsers.parse("a repertoire of {cuantos:d} dish that only serves desayuno"),
    target_fixture="repertorio",
)
def given_only_breakfast(client, cuantos):
    food = _food(
        client,
        "Avena",
        kcal_100g=380,
        protein_100g=13,
        fat_100g=7,
        carbs_100g=60,
        familia="cereal",
    )
    return [_dish(client, f"Tazón {i}", food, slots=["desayuno"]) for i in range(1, cuantos + 1)]


@given(parsers.parse('a dish "{name}" that only serves desayuno'))
def given_breakfast_dish(client, name):
    food = _food(
        client,
        "Aguacate",
        kcal_100g=160,
        protein_100g=2,
        fat_100g=15,
        carbs_100g=9,
        familia="fruta",
    )
    _dish(client, name, food, slots=["desayuno"])


@given(parsers.parse("a soft rule of pulses {veces:d} times a week"))
def given_pulses_rule(client):
    resp = client.post(
        "/rules",
        json={
            "type": "group_frequency",
            "scope": "week",
            "hardness": "soft",
            "params": {"familia": "legumbre", "min": 3},
        },
    )
    assert resp.status_code == 201, resp.text


@when(parsers.parse("I generate the week of {inicio}"), target_fixture="respuesta")
def when_generate(client, inicio):
    resp = client.post("/plans", json={"week_start": inicio})
    assert resp.status_code == 201, resp.text
    return resp.json()


@when(parsers.parse("I generate the week of {inicio} with seed {seed:d}"), target_fixture="segundo")
def when_generate_seed(client, inicio, seed):
    resp = client.post("/plans", json={"week_start": inicio, "seed": seed})
    assert resp.status_code == 201, resp.text
    return resp.json()


@when(parsers.parse("I generate the week of {inicio} and it cannot"), target_fixture="negativa")
def when_generate_fails(client, inicio):
    resp = client.post("/plans", json={"week_start": inicio})
    assert resp.status_code == 422, resp.text
    return resp.json()["detail"]


@when(parsers.parse("I ask for the plan of {inicio}"), target_fixture="leido")
def when_read(client, inicio):
    return client.get(f"/plans/{inicio}")


@then(parsers.parse("the plan has {cuantas:d} entries"))
def then_count(respuesta, cuantas):
    assert len(respuesta["entries"]) == cuantas


@then("every day has a desayuno, a comida, a cena and a snack")
def then_every_slot(respuesta):
    por_dia = {}
    for entrada in respuesta["entries"]:
        por_dia.setdefault(entrada["log_date"], set()).add(entrada["slot"])
    assert len(por_dia) == 7
    assert all(huecos == set(HUECOS) for huecos in por_dia.values())


@then("it is the same plan")
def then_same(respuesta, leido):
    assert leido.status_code == 200, leido.text
    guardado = leido.json()
    assert guardado["seed"] == respuesta["seed"]
    assert [(e["log_date"], e["slot"], e["dish_id"]) for e in guardado["entries"]] == [
        (e["log_date"], e["slot"], e["dish_id"]) for e in respuesta["entries"]
    ]


@then("the week changed")
def then_changed(respuesta, segundo):
    assert [e["dish_id"] for e in segundo["entries"]] != [
        e["dish_id"] for e in respuesta["entries"]
    ]


@then("no dish appears on two consecutive days")
def then_no_streak(respuesta):
    por_dia = {}
    for entrada in respuesta["entries"]:
        por_dia.setdefault(entrada["log_date"], set()).add(entrada["dish_id"])
    fechas = sorted(por_dia)
    for uno, siguiente in zip(fechas, fechas[1:]):
        assert not (por_dia[uno] & por_dia[siguiente]), (uno, siguiente)


@then(parsers.parse('"{name}" never appears outside desayuno'))
def then_only_breakfast(respuesta, name):
    fuera = [e for e in respuesta["entries"] if e["dish_name"] == name and e["slot"] != "desayuno"]
    assert fuera == []


@then("it names the slot it could not fill")
def then_names_slot(negativa):
    assert negativa["slot"] in HUECOS
    assert negativa["slot"] != "desayuno"


@then("the plan reports the rule as broken")
def then_reports(respuesta):
    rotas = [v for v in respuesta["verdicts"] if v["state"] == "broken"]
    assert [v["type"] for v in rotas] == ["group_frequency"]


@then("there is no plan")
def then_no_plan(leido):
    assert leido.status_code == 404


# --- confirmar ---------------------------------------------------------------
def _lunes():
    from datetime import date, timedelta

    hoy = date.today()
    return hoy - timedelta(days=hoy.weekday())


def _hoy():
    from datetime import date

    return date.today().isoformat()


def _entrada(plan, fecha, slot):
    return next(e for e in plan["entries"] if e["log_date"] == fecha and e["slot"] == slot)


@when("I generate this week", target_fixture="respuesta")
def when_generate_this_week(client):
    resp = client.post("/plans", json={"week_start": _lunes().isoformat()})
    assert resp.status_code == 201, resp.text
    return resp.json()


@when(parsers.parse("I confirm the {slot:w} of today"), target_fixture="confirmada")
def when_confirm(client, respuesta, slot):
    entrada = _entrada(respuesta, _hoy(), slot)
    resp = client.patch(f"/plans/entries/{entrada['id']}", json={"status": "done"})
    assert resp.status_code == 200, resp.text
    return resp.json()


@when(parsers.parse("I confirm the {slot:w} of today again"))
def when_confirm_again(client, respuesta, slot):
    entrada = _entrada(respuesta, _hoy(), slot)
    resp = client.patch(f"/plans/entries/{entrada['id']}", json={"status": "done"})
    assert resp.status_code == 200, resp.text


@when(parsers.parse("I skip the {slot:w} of today"), target_fixture="confirmada")
def when_skip(client, respuesta, slot):
    entrada = _entrada(respuesta, _hoy(), slot)
    resp = client.patch(f"/plans/entries/{entrada['id']}", json={"status": "skipped"})
    assert resp.status_code == 200, resp.text
    return resp.json()


@when(
    parsers.parse("I try to confirm the {slot:w} of another day of the week"),
    target_fixture="negativa",
)
def when_confirm_other_day(client, respuesta, slot):
    from datetime import timedelta

    # El domingo, salvo que hoy sea domingo: entonces el lunes. Con el domingo
    # fijo, el escenario fallaba justo el día en que «otro día» era hoy.
    domingo = (_lunes() + timedelta(days=6)).isoformat()
    otro = domingo if domingo != _hoy() else _lunes().isoformat()
    entrada = _entrada(respuesta, otro, slot)
    resp = client.patch(f"/plans/entries/{entrada['id']}", json={"status": "done"})
    assert resp.status_code == 422, resp.text
    return resp.json()["detail"]


def _diario(client):
    return client.get(f"/food-log?date={_hoy()}").json()


@then("the diary of today has that meal")
def then_diary_has(client, confirmada):
    dish_id = confirmada["dish_id"]
    assert [e for e in _diario(client)["entries"] if e["dish_id"] == dish_id]


@then("the diary of today has that meal only once")
def then_diary_once(client, respuesta):
    entrada = _entrada(respuesta, _hoy(), "comida")
    filas = [e for e in _diario(client)["entries"] if e["dish_id"] == entrada["dish_id"]]
    assert len(filas) == 1


@then("the diary of today is empty")
def then_diary_empty(client):
    assert _diario(client)["entries"] == []


@then(parsers.parse("the plan says that meal is {estado:w}"))
def then_status(request, estado):
    # Confirmar, saltar y cambiar dejan la fila patched en sitios distintos;
    # lo que se comprueba es el mismo estado.
    fila = (
        request.getfixturevalue("cambio")["fila"]
        if "cambio" in request.fixturenames
        else request.getfixturevalue("confirmada")
    )
    assert fila["status"] == estado


@then(parsers.parse("the {slot:w} of today says nothing yet"))
def then_says_nothing(respuesta, slot):
    entrada = _entrada(respuesta, _hoy(), slot)
    assert entrada["status"] is None
    assert entrada["log_entry_id"] is None


@then("it says that is not today")
def then_not_today(negativa):
    assert "hoy" in negativa["motivo"]


@then("every meal says its kcal")
def then_kcal(respuesta):
    assert all(e["kcal"] is not None and e["kcal"] > 0 for e in respuesta["entries"])


# --- cambiar y adherencia -----------------------------------------------------
@then("every meal lists its ingredients with their grams")
def then_items(respuesta):
    for e in respuesta["entries"]:
        assert [i["food_name"] for i in e["items"]] == ["Pollo", "Aceite"]
        # Los mismos gramos que congeló el plan, ya con su nombre al lado.
        assert [i["grams"] for i in e["items"]] == e["grams"]
        assert all(i["grams"] > 0 for i in e["items"])


@given(parsers.parse("a week planned for {inicio}"), target_fixture="respuesta")
def given_past_week(client, repertorio, inicio):
    resp = client.post("/plans", json={"week_start": inicio})
    assert resp.status_code == 201, resp.text
    return resp.json()


@given(parsers.parse("I ate {kcal:d} kcal on {dia}"))
def given_ate(client, kcal):
    food = _food(client, "Tarta de la abuela", kcal_100g=400)
    resp = client.post(
        "/food-log",
        json={"food_id": food, "grams": 300, "logged_at": "2026-09-15T14:00:00+02:00"},
    )
    assert resp.status_code == 201, resp.text


@given(parsers.parse("I skipped the {slot:w} on {cuantos:d} days of that week"))
def given_skipped_days(client, respuesta, slot, cuantos):
    filas = [e for e in respuesta["entries"] if e["slot"] == slot][:cuantos]
    for fila in filas:
        resp = client.patch(f"/plans/entries/{fila['id']}", json={"status": "skipped"})
        assert resp.status_code == 200, resp.text


def _otro_plato(client, dish_id):
    return next(d for d in client.get("/dishes").json() if d["id"] != dish_id)


@when(parsers.parse("I swap the {slot:w} of today for another dish"), target_fixture="cambio")
def when_swap(client, respuesta, slot):
    entrada = _entrada(respuesta, _hoy(), slot)
    otro = _otro_plato(client, entrada["dish_id"])
    resp = client.patch(
        f"/plans/entries/{entrada['id']}", json={"status": "swapped", "dish_id": otro["id"]}
    )
    assert resp.status_code == 200, resp.text
    return {"fila": resp.json(), "planeado": entrada["dish_id"], "comido": otro["id"]}


@when(
    parsers.parse("I try to swap the {slot:w} of today for a dish that is not mine"),
    target_fixture="leido",
)
def when_swap_foreign(client, respuesta, slot):
    entrada = _entrada(respuesta, _hoy(), slot)
    return client.patch(
        f"/plans/entries/{entrada['id']}", json={"status": "swapped", "dish_id": 99999}
    )


@when(parsers.parse("I ask how the week of {inicio} went"), target_fixture="informe")
def when_adherence(client, inicio):
    return client.get(f"/plans/{inicio}/adherence")


@when("I ask how this week went", target_fixture="informe")
def when_adherence_this_week(client):
    return client.get(f"/plans/{_lunes().isoformat()}/adherence")


@then("the diary of today has the dish I swapped to")
def then_diary_has_swap(client, cambio):
    assert [e for e in _diario(client)["entries"] if e["dish_id"] == cambio["comido"]]


@then("the plan still says the dish it planned")
def then_plan_unchanged(cambio):
    # El plan congela lo que dijo. Lo que comiste vive en el diario, que es
    # donde vive lo que comes.
    assert cambio["fila"]["dish_id"] == cambio["planeado"]


@then("there is no such dish")
def then_no_dish(leido):
    assert leido.status_code == 404


@then(parsers.parse("it covers {dias:d} closed days"))
def then_closed_days(informe, dias):
    assert informe.status_code == 200, informe.text
    assert informe.json()["days"] == dias


@then("it says what I ate and what was planned")
def then_eaten_vs_planned(informe):
    cuerpo = informe.json()
    assert cuerpo["eaten_kcal"] == 1200
    assert cuerpo["planned_kcal"] > 0


@then("nothing counts as followed or missed yet")
def then_nothing_counted(informe):
    cuerpo = informe.json()
    assert cuerpo["followed"] == 0
    assert cuerpo["decided"] == 0
    assert cuerpo["weakest_slot"] is None


@then("it says how many meals are still to come")
def then_pending(informe):
    assert informe.json()["pending"] > 0


@then(parsers.parse("it says the {slot:w} is where the plan falls, {dias:d} days"))
def then_weakest(informe, slot, dias):
    cuerpo = informe.json()
    assert cuerpo["weakest_slot"] == slot
    assert cuerpo["weakest_missed"] == dias


@then("there is no plan")
def then_no_plan_informe(request):
    # Vale para las dos formas de preguntar: leyendo el plan y pidiendo el informe.
    resp = request.getfixturevalue("informe" if "informe" in request.fixturenames else "leido")
    assert resp.status_code == 404


@given(parsers.parse("a repertoire of {cuantos:d} dishes of two ingredients"), target_fixture="repertorio")
def given_repertoire_two(client, cuantos):
    pollo = _food(client, "Pollo", kcal_100g=165, protein_100g=31, fat_100g=3.6, carbs_100g=0, familia="carne")
    aceite = _food(client, "Aceite", kcal_100g=900, protein_100g=0, fat_100g=100, carbs_100g=0)
    platos = []
    for i in range(1, cuantos + 1):
        resp = client.post("/dishes", json={
            "name": f"Plato {i}", "servings": 1,
            "ingredients": [{"food_id": pollo, "grams": 150}, {"food_id": aceite, "grams": 10}],
        })
        assert resp.status_code == 201, resp.text
        platos.append(resp.json())
    return platos


def _entradas_de(client, confirmada):
    return [e for e in _diario(client)["entries"] if e["dish_id"] == confirmada["dish_id"]]


@when("I delete from the diary everything that meal wrote")
def when_delete_all(client, confirmada):
    filas = _entradas_de(client, confirmada)
    assert filas
    for e in filas:
        assert client.delete(f"/food-log/{e['id']}").status_code == 204


@when("I delete from the diary only the entry the plan points to")
def when_delete_linked(client, confirmada):
    assert len(_entradas_de(client, confirmada)) == 2
    assert client.delete(f"/food-log/{confirmada['log_entry_id']}").status_code == 204


def _ahora(client, slot):
    plan = client.get(f"/plans/{_lunes().isoformat()}").json()
    return _entrada(plan, _hoy(), slot)


@then(parsers.parse("the plan now says nothing for the {slot:w} of today"))
def then_now_nothing(client, slot):
    fila = _ahora(client, slot)
    assert fila["status"] is None
    assert fila["log_entry_id"] is None


@then(parsers.parse("the plan still says the {slot:w} of today is done"))
def then_still_done(client, slot):
    assert _ahora(client, slot)["status"] == "done"


@then("the plan points to the ingredient left in the diary")
def then_points_left(client, confirmada):
    (queda,) = _entradas_de(client, confirmada)
    assert _ahora(client, "comida")["log_entry_id"] == queda["id"]


# --- registro sin huecos, fase 1 ---------------------------------------------
def _dia(desplazamiento):
    from datetime import date, timedelta

    return date.today() + timedelta(days=desplazamiento)


_DIAS = {"yesterday": -1, "tomorrow": 1}


@when(parsers.parse("I generate the week that holds {cual:w}"), target_fixture="respuesta")
def when_generate_week_of(client, cual):
    from datetime import timedelta

    dia = _dia(_DIAS[cual])
    lunes = dia - timedelta(days=dia.weekday())
    resp = client.post("/plans", json={"week_start": lunes.isoformat()})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _a_las(cual, hora):
    # Con el offset de Madrid en verano, como manda el móvil: el día alimentario
    # sale del reloj de pared, no de UTC.
    return f"{_dia(_DIAS[cual]).isoformat()}T{hora}:00+02:00"


@when(
    parsers.parse("I confirm the {slot:w} of {cual:w} at {hora} of that day"),
    target_fixture="confirmada",
)
def when_confirm_at(client, respuesta, slot, cual, hora):
    entrada = _entrada(respuesta, _dia(_DIAS[cual]).isoformat(), slot)
    resp = client.patch(
        f"/plans/entries/{entrada['id']}",
        json={"status": "done", "logged_at": _a_las(cual, hora)},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


@when(
    parsers.parse("I try to confirm the {slot:w} of {cual:w} at {hora} of that day"),
    target_fixture="negativa",
)
def when_try_confirm_at(client, respuesta, slot, cual, hora):
    entrada = _entrada(respuesta, _dia(_DIAS[cual]).isoformat(), slot)
    resp = client.patch(
        f"/plans/entries/{entrada['id']}",
        json={"status": "done", "logged_at": _a_las(cual, hora)},
    )
    assert resp.status_code == 422, resp.text
    return resp.json()["detail"]


@then("the diary of yesterday has that meal")
def then_diary_yesterday(client, confirmada):
    diario = client.get(f"/food-log?date={_dia(-1).isoformat()}").json()
    assert diario["entries"], diario
    assert {e["meal_slot"] for e in diario["entries"]} == {confirmada["slot"]}


@then("it says that has not happened yet")
def then_not_yet(negativa):
    assert "todavía" in negativa["motivo"]


# --- registro sin huecos, fase 2 ---------------------------------------------


@pytest.fixture(autouse=True)
def _sin_estimador():
    yield
    app.dependency_overrides.pop(get_meal_estimator, None)


@given(parsers.parse('the foods "{uno}" and "{otro}"'), target_fixture="alimentos")
def given_foods(client, uno, otro):
    return {name: _food(client, name, kcal_100g=300) for name in (uno, otro)}


@given(
    parsers.parse('the model reads "{texto}" as "{linea1}" and "{linea2}"'),
    target_fixture="llamadas",
)
def given_model_reads(texto, linea1, linea2):
    llamadas = []

    async def estimator(description: str, hidden_fat: bool) -> dict:
        llamadas.append({"description": description, "hidden_fat": hidden_fat})
        return {"lines": [linea1, linea2]}

    app.dependency_overrides[get_meal_estimator] = lambda: estimator
    return llamadas


@given(
    parsers.parse(
        'the model reads "{texto}" as lines "{linea1}", "{linea2}" and "{linea3}"'
    ),
    target_fixture="llamadas",
)
def given_model_reads_three(texto, linea1, linea2, linea3):
    llamadas = []

    async def estimator(description: str, hidden_fat: bool) -> dict:
        llamadas.append({"description": description, "hidden_fat": hidden_fat})
        return {"lines": [linea1, linea2, linea3]}

    app.dependency_overrides[get_meal_estimator] = lambda: estimator
    return llamadas


@given("no model to estimate meals")
def given_no_estimator():
    app.dependency_overrides[get_meal_estimator] = lambda: None


@when(parsers.parse('I estimate "{texto}" with oil or sauce'), target_fixture="estimacion")
def when_estimate(client, texto):
    resp = client.post("/plans/out/estimate", json={"description": texto, "hidden_fat": True})
    assert resp.status_code == 200, resp.text
    return resp.json()


@when(parsers.parse('I try to estimate "{texto}"'), target_fixture="negativa")
def when_try_estimate(client, texto):
    return client.post("/plans/out/estimate", json={"description": texto, "hidden_fat": False})


@then(parsers.parse('the estimate has the line "{texto}" matched to "{food}"'))
def then_estimate_line(estimacion, texto, food):
    linea = next(line for line in estimacion["lines"] if line["text"] == texto)
    assert linea["food"]["name"] == food
    assert linea["grams"] == 250


@then(parsers.parse('the estimate has no line "{texto}"'))
def then_estimate_no_line(estimacion, texto):
    assert texto not in [line["text"] for line in estimacion["lines"]]


@then(parsers.parse('the estimate keeps the line "{texto}"'))
def then_estimate_keeps(estimacion, texto):
    assert texto in [line["text"] for line in estimacion["lines"]]


@then(parsers.parse('the estimate says it left out "{texto}"'))
def then_estimate_left_out(estimacion, texto):
    assert estimacion["fat_left_out"] == [texto]


@then("the estimate left nothing out")
def then_estimate_left_nothing(estimacion):
    assert estimacion["fat_left_out"] == []


@then("the model was told there was oil or sauce")
def then_told_oil(llamadas):
    assert llamadas[0]["hidden_fat"] is True


@then("it says estimating is not available")
def then_not_available(negativa):
    assert negativa.status_code == 503


@when(
    parsers.parse(
        'I say I ate out the {slot:w} of today: {g1:d} g of "{f1}" and {g2:d} g of "{f2}"'
    ),
    target_fixture="confirmada",
)
def when_out(client, respuesta, alimentos, slot, g1, f1, g2, f2):
    entrada = _entrada(respuesta, _hoy(), slot)
    resp = client.patch(
        f"/plans/entries/{entrada['id']}",
        json={
            "status": "out",
            "items": [
                {"food_id": alimentos[f1], "grams": g1},
                {"food_id": alimentos[f2], "grams": g2},
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


@when(parsers.parse("I say I don't know about the {slot:w} of today"), target_fixture="confirmada")
def when_unknown(client, respuesta, slot):
    entrada = _entrada(respuesta, _hoy(), slot)
    resp = client.patch(f"/plans/entries/{entrada['id']}", json={"status": "unknown"})
    assert resp.status_code == 200, resp.text
    return resp.json()


@then(parsers.parse("the diary of today has {n:d} estimated entries in the {slot:w}"))
def then_estimated(client, n, slot):
    entradas = _diario(client)["entries"]
    assert len(entradas) == n
    assert all(e["entry_source"] == "estimated" and e["meal_slot"] == slot for e in entradas)


# --- registro sin huecos, fase 3: tus sitios ---------------------------------
@when(
    parsers.parse(
        'I say I ate out the {slot:w} of today at "{sitio}": '
        '{g1:d} g of "{f1}" and {g2:d} g of "{f2}"'
    ),
    target_fixture="confirmada",
)
def when_out_at(client, respuesta, alimentos, slot, sitio, g1, f1, g2, f2):
    entrada = _entrada(respuesta, _hoy(), slot)
    resp = client.patch(
        f"/plans/entries/{entrada['id']}",
        json={
            "status": "out",
            "place_name": sitio,
            "items": [
                {"food_id": alimentos[f1], "grams": g1},
                {"food_id": alimentos[f2], "grams": g2},
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _sitio(client, nombre):
    return next(d for d in client.get("/dishes?kind=fuera").json() if d["name"] == nombre)


@when(
    parsers.parse('I say I ate out the {slot:w} of today at my place "{sitio}"'),
    target_fixture="confirmada",
)
def when_out_at_known(client, respuesta, slot, sitio):
    entrada = _entrada(respuesta, _hoy(), slot)
    resp = client.patch(
        f"/plans/entries/{entrada['id']}",
        json={"status": "out", "dish_id": _sitio(client, sitio)["id"]},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


@when(parsers.parse('I correct my place "{sitio}" to {gramos:d} g of "{food}"'))
def when_correct_place(client, alimentos, sitio, gramos, food):
    resp = client.patch(
        f"/dishes/{_sitio(client, sitio)['id']}",
        json={"ingredients": [{"food_id": alimentos[food], "grams": gramos}]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["estimated"] is False


@then(parsers.parse('my places are "{uno}"'))
def then_places_one(client, uno):
    sitios = client.get("/dishes?kind=fuera").json()
    assert [d["name"] for d in sitios] == [uno]
    assert sitios[0]["kind"] == "fuera" and sitios[0]["estimated"] is True


@then(parsers.parse('my places are "{uno}" and "{otro}"'))
def then_places_two(client, uno, otro):
    assert [d["name"] for d in client.get("/dishes?kind=fuera").json()] == [uno, otro]


@then(parsers.parse('my dishes do not include "{nombre}"'))
def then_dishes_exclude(client, nombre):
    assert nombre not in [d["name"] for d in client.get("/dishes").json()]


@then(parsers.parse('the {slot:w} of today has {n:d} entries marked "{origen}"'))
def then_slot_entries(client, slot, n, origen):
    entradas = [e for e in _diario(client)["entries"] if e["meal_slot"] == slot]
    assert len(entradas) == n
    assert all(e["entry_source"] == origen for e in entradas)


@then(parsers.parse('no meal of that week is "{nombre}"'))
def then_week_without(respuesta, nombre):
    assert nombre not in {e["dish_name"] for e in respuesta["entries"]}


# --- registro sin huecos, fase 4: fuera en el plan ----------------------------
@given(parsers.parse("my targets add up to {kcal:d} kcal a day"))
def given_kcal_target_week(client, kcal):
    # Igual que en la pauta: las kcal salen del reparto (`atwater_kcal`).
    resp = client.patch(
        "/auth/me",
        json={
            "objetivo_proteina": 135,
            "objetivo_grasa": 60,
            "objetivo_hidratos": (kcal - 135 * 4 - 60 * 9) / 4,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["objetivo_kcal"] == kcal


@given(parsers.parse("a repertoire of {cuantos:d} dishes I can scale"), target_fixture="repertorio")
def given_scalable_repertoire(client, cuantos):
    food = _food(
        client,
        "Pollo",
        kcal_100g=165,
        protein_100g=31,
        fat_100g=3.6,
        carbs_100g=0,
        familia="carne",
    )
    return [
        _dish(
            client,
            f"Plato {i}",
            food,
            ingredients=[{"food_id": food, "grams": 150, "min_grams": 30, "max_grams": 600}],
        )
        for i in range(1, cuantos + 1)
    ]


@when(parsers.parse('I plan the {slot:w} of today at my place "{sitio}"'))
def when_plan_place(client, respuesta, slot, sitio):
    entrada = _entrada(respuesta, _hoy(), slot)
    resp = client.put(
        f"/plans/entries/{entrada['id']}/dish",
        json={"dish_id": _sitio(client, sitio)["id"], "date": _hoy()},
    )
    assert resp.status_code == 200, resp.text


def _plan_de_hoy(client):
    plan = client.get(f"/plans/{_lunes().isoformat()}").json()
    return [e for e in plan["entries"] if e["log_date"] == _hoy()]


@then(parsers.parse('the {slot:w} of today is planned as "{sitio}" with {kcal:d} kcal'))
def then_planned_place(client, slot, sitio, kcal):
    fila = next(e for e in _plan_de_hoy(client) if e["slot"] == slot)
    assert fila["dish_name"] == sitio
    assert round(fila["kcal"]) == kcal


# --- el hidrato sigue al entreno ------------------------------------------------
@given(
    parsers.parse(
        "my macro targets are {proteina:d} g of protein, {grasa:d} g of fat and {hidratos:d} g of carbs"
    )
)
def given_macro_targets(client, proteina, grasa, hidratos):
    resp = client.patch(
        "/auth/me",
        json={"objetivo_proteina": proteina, "objetivo_grasa": grasa, "objetivo_hidratos": hidratos},
    )
    assert resp.status_code == 200, resp.text


@given(
    parsers.parse("a repertoire of {cuantos:d} dishes of chicken and rice I can scale"),
    target_fixture="repertorio",
)
def given_chicken_and_rice(client, cuantos):
    pollo = _food(client, "Pollo", kcal_100g=165, protein_100g=31, fat_100g=3.6, carbs_100g=0)
    arroz = _food(client, "Arroz", kcal_100g=350, protein_100g=7, fat_100g=1, carbs_100g=78)
    return [
        _dish(
            client,
            f"Pollo con arroz {i}",
            pollo,
            ingredients=[
                {"food_id": pollo, "grams": 150, "min_grams": 30, "max_grams": 400},
                {"food_id": arroz, "grams": 80, "min_grams": 0, "max_grams": 250},
            ],
        )
        for i in range(1, cuantos + 1)
    ]


@pytest.fixture()
def kcal_antes():
    return {}


@when(parsers.parse("I log a set today at {hora:d}:{minuto:d}"))
def when_log_set_at(client, monkeypatch, kcal_antes, hora, minuto):
    # La hora de la pared, con su zona: es la que decide qué comida va después.
    momento = datetime.combine(date.today(), time(hora, minuto), tzinfo=timezone(timedelta(hours=2)))

    class _Reloj(datetime):
        @classmethod
        def now(cls, tz=None):
            return momento.astimezone(tz) if tz else momento

    monkeypatch.setattr("app.routers.workouts.datetime", _Reloj)
    kcal_antes.setdefault("total", sum(e["kcal"] for e in _plan_de_hoy(client)))
    workout = client.post("/workouts", json={})
    assert workout.status_code == 201, workout.text
    resp = client.post(
        f"/workouts/{workout.json()['id']}/sets",
        json={"exercise_name": "Remo", "reps": 8, "weight": 60, "performed_at": momento.isoformat()},
    )
    assert resp.status_code == 201, resp.text


@given(parsers.parse('one "{etiqueta}" of "{alimento}" weighs {gramos:d} g'))
def given_portion(client, etiqueta, alimento, gramos):
    import asyncio

    from sqlalchemy import select

    from app.db import get_session
    from app.models import Food, Portion

    async def guardar():
        async for session in app.dependency_overrides[get_session]():
            food = (await session.execute(select(Food).where(Food.name == alimento))).scalar_one()
            session.add(Portion(food_id=food.id, label=etiqueta, grams=gramos, is_default=True))
            await session.commit()

    asyncio.run(guardar())


@then(parsers.parse('every "{alimento}" of today is also measured in {piezas}'))
def then_measured_in_pieces(client, alimento, piezas):
    items = [i for e in _plan_de_hoy(client) for i in e["items"] if i["food_name"] == alimento]
    assert items
    assert all(i["measure"] and i["measure"].endswith(piezas) for i in items), items


@then("every meal of today says its protein, carbs and fat")
def then_macros_per_meal(client):
    for e in _plan_de_hoy(client):
        assert all(e[campo] is not None for campo in ("protein", "carbs", "fat")), e


def _cambio(client, slot):
    return next(e for e in _plan_de_hoy(client) if e["slot"] == slot)["carbs_shift"]


@then(parsers.parse("the {slot:w} of today gains {gramos:d} g of carbs"))
def then_gains(client, slot, gramos):
    assert abs((_cambio(client, slot) or 0) - gramos) <= 2, _cambio(client, slot)


@then(parsers.parse("the {slot:w} of today gives {gramos:d} g of carbs"))
def then_gives(client, slot, gramos):
    assert abs((_cambio(client, slot) or 0) + gramos) <= 2, _cambio(client, slot)


@then(parsers.parse("the {slot:w} of today does not move its carbs"))
def then_does_not_move(client, slot):
    assert not _cambio(client, slot)


@then("no meal of today moves its carbs")
def then_nothing_moves(client):
    assert all(not e["carbs_shift"] for e in _plan_de_hoy(client))


@then(parsers.parse("the {gana:w} of today gains what the {cede:w} of today gives"))
def then_gains_what_gives(client, gana, cede):
    assert _cambio(client, gana) > 0
    assert abs(_cambio(client, gana) + _cambio(client, cede)) <= 2


@then(parsers.parse("the plan of today adds up to the same kcal as before, give or take {pct:d}%"))
def then_same_kcal(client, kcal_antes, pct):
    total = sum(e["kcal"] for e in _plan_de_hoy(client))
    assert abs(total - kcal_antes["total"]) <= kcal_antes["total"] * pct / 100, total


@then(parsers.parse("the {slot:w} of today is {pct:d}% of the day, give or take {margen:d} points"))
def then_slot_share(client, slot, pct, margen):
    # La proporción y no las kcal: un repertorio sólo de pollo no puede dar a la
    # vez la proteína y las kcal de cada parte, pero sí repartirse como toca.
    hoy = _plan_de_hoy(client)
    fila = next(e for e in hoy if e["slot"] == slot)
    parte = 100 * fila["kcal"] / sum(e["kcal"] for e in hoy)
    assert abs(parte - pct) <= margen, parte


@then(parsers.parse("the plan of today adds up to {kcal:d} kcal, give or take {pct:d}%"))
def then_day_total(client, kcal, pct):
    total = sum(e["kcal"] for e in _plan_de_hoy(client))
    assert abs(total - kcal) <= kcal * pct / 100, total


@then(parsers.parse("the plan says the {slot:w} of today is one of my places"))
def then_planned_is_place(client, slot):
    fila = next(e for e in _plan_de_hoy(client) if e["slot"] == slot)
    assert fila["place"] is True
    assert all(e["place"] is False for e in _plan_de_hoy(client) if e["slot"] != slot)


@then(parsers.parse('the shopping list of this week does not have "{food}"'))
def then_shopping_without(client, food):
    lista = client.get(f"/plans/{_lunes().isoformat()}/shopping").json()
    assert food not in {item["name"] for aisle in lista["aisles"] for item in aisle["items"]}


# --- registro sin huecos, fase 5: pesar la olla -------------------------------
def _plato(client, nombre):
    return next(d for d in client.get("/dishes").json() if d["name"] == nombre)


def _pesar(client, dish_id, gramos, dias_atras=0):
    from datetime import date, timedelta

    resp = client.post(
        f"/dishes/{dish_id}/batches",
        json={"cooked_grams": gramos, "date": (date.today() - timedelta(days=dias_atras)).isoformat()},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@when(parsers.parse('I weigh the pot of "{nombre}" at {gramos:d} g'))
def when_weigh_pot(client, nombre, gramos):
    _pesar(client, _plato(client, nombre)["id"], gramos)


@when(parsers.parse('I weigh the pot of "{nombre}" at {gramos:d} g {dias:d} days ago'))
def when_weigh_pot_ago(client, nombre, gramos, dias):
    _pesar(client, _plato(client, nombre)["id"], gramos, dias)


@when(parsers.parse("I weigh the pot of the {slot:w} of today at {gramos:d} g"))
def when_weigh_planned_pot(client, respuesta, slot, gramos):
    _pesar(client, _entrada(respuesta, _hoy(), slot)["dish_id"], gramos)


@then(parsers.parse('"{nombre}" has a pot of {gramos:d} g'))
def then_has_pot(client, nombre, gramos):
    olla = _plato(client, nombre)["batch"]
    assert olla["cooked_grams"] == gramos
    assert olla["cooked_on"] == _hoy()


@then(parsers.parse('"{nombre}" has no pot'))
def then_no_pot(client, nombre):
    assert _plato(client, nombre)["batch"] is None


@when(parsers.parse("I confirm the {slot:w} of today as {fraccion:f} of the pot"))
def when_confirm_fraction(client, respuesta, slot, fraccion):
    entrada = _entrada(respuesta, _hoy(), slot)
    resp = client.patch(
        f"/plans/entries/{entrada['id']}", json={"status": "done", "fraction": fraccion}
    )
    assert resp.status_code == 200, resp.text


@when(
    parsers.parse("I try to confirm the {slot:w} of today as {fraccion:f} of the pot"),
    target_fixture="negativa_olla",
)
def when_try_confirm_fraction(client, respuesta, slot, fraccion):
    entrada = _entrada(respuesta, _hoy(), slot)
    return client.patch(
        f"/plans/entries/{entrada['id']}", json={"status": "done", "fraction": fraccion}
    )


@then("it is refused as invalid")
def then_refused_invalid(negativa_olla):
    assert negativa_olla.status_code == 422


@then(parsers.parse('the diary of today has {gramos:f} g of "{food}"'))
def then_diary_grams(client, gramos, food):
    entradas = [e for e in _diario(client)["entries"] if e["food_name"] == food]
    assert [e["grams"] for e in entradas] == [gramos]


# --- una sola fuente: el diario responde al plan ----------------------------
@when(
    parsers.parse("I log a food by hand in the {slot:w} of today"),
    target_fixture="a_mano",
)
def when_log_by_hand(client, slot):
    food = _food(client, "Bocadillo de calamares", kcal_100g=250)
    resp = client.post("/food-log", json={"food_id": food, "grams": 200, "meal_slot": slot})
    assert resp.status_code == 201, resp.text
    return resp.json()


@when(
    parsers.parse("I log another food by hand in the {slot:w} of today"),
    target_fixture="otro_a_mano",
)
def when_log_another_by_hand(client, slot):
    food = _food(client, "Cerveza sin alcohol", kcal_100g=20)
    resp = client.post("/food-log", json={"food_id": food, "grams": 330, "meal_slot": slot})
    assert resp.status_code == 201, resp.text
    return resp.json()


@when("I log a food by hand without a meal")
def when_log_without_meal(client):
    food = _food(client, "Pipas", kcal_100g=580)
    resp = client.post("/food-log", json={"food_id": food, "grams": 30})
    assert resp.status_code == 201, resp.text


@when(parsers.parse("I log by voice in the {slot:w} of today"))
def when_log_by_voice(client, slot):
    food = _food(client, "Tortilla de patata", kcal_100g=200)
    resp = client.post(
        "/food-log/batch",
        json={"meal_slot": slot, "entries": [{"food_id": food, "grams": 150}]},
    )
    assert resp.status_code == 201, resp.text


@when("I delete from the diary what I logged by hand")
def when_delete_by_hand(client, a_mano):
    assert client.delete(f"/food-log/{a_mano['id']}").status_code == 204


@then(parsers.parse("the plan now says the {slot:w} of today is {estado:w}"))
def then_now_status(client, slot, estado):
    assert _ahora(client, slot)["status"] == estado


@then("the plan points to what I logged by hand")
def then_points_by_hand(client, a_mano):
    assert _ahora(client, "comida")["log_entry_id"] == a_mano["id"]


@then("the plan points to the other food I logged")
def then_points_other(client, otro_a_mano):
    assert _ahora(client, "comida")["log_entry_id"] == otro_a_mano["id"]


# --- abrir lo que toca: cambiarlo antes de apuntarlo (#559) --------------------
def _id_de(client, name):
    return next(f["id"] for f in client.get(f"/foods?q={name}").json() if f["name"] == name)


def _recetas(client):
    return {d["id"]: [(i["food_id"], i["grams"]) for i in d["ingredients"]] for d in client.get("/dishes").json()}


@given(parsers.parse('a food "{name}" nobody has measured'))
def given_unmeasured(client, name):
    _food(client, name)


@when(
    parsers.parse('I log the {slot:w} of today as "{nombre}" with {g1:d} g of "{f1}" and {g2:d} g of "{f2}"'),
    target_fixture="confirmada",
)
def when_log_changed(client, respuesta, slot, nombre, g1, f1, g2, f2):
    antes = _recetas(client)
    entrada = _entrada(respuesta, _hoy(), slot)
    resp = client.patch(
        f"/plans/entries/{entrada['id']}",
        json={
            "status": "done",
            "name": nombre,
            "servings": 0.5,
            "items": [
                {"food_id": _id_de(client, f1), "grams": g1},
                {"food_id": _id_de(client, f2), "grams": g2},
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    return {**resp.json(), "recetas": antes}


def _de_la_comida(client, slot):
    return [e for e in _diario(client)["entries"] if e["meal_slot"] == slot]


@then(
    parsers.parse(
        'the {slot:w} of today in the diary is one dish "{nombre}" with {g1:d} g of "{f1}" and {g2:d} g of "{f2}"'
    )
)
def then_one_dish(client, slot, nombre, g1, f1, g2, f2):
    entradas = _de_la_comida(client, slot)
    assert [(e["food_name"], e["grams"]) for e in entradas] == [(f1, g1), (f2, g2)]
    assert len({e["group_id"] for e in entradas}) == 1 and entradas[0]["group_id"]
    assert {(e["group_name"], e["group_servings"]) for e in entradas} == {(nombre, 0.5)}


@then("no recipe has changed")
def then_recipes_same(client, confirmada):
    assert _recetas(client) == confirmada["recetas"]


@then(parsers.parse('"{name}" has no kcal in the diary, not zero'))
def then_unmeasured(client, name):
    (entrada,) = [e for e in _diario(client)["entries"] if e["food_name"] == name]
    assert entrada["kcal"] is None


@when(
    parsers.parse('I swap the {slot:w} of today for another dish with only {gramos:d} g of "{food}"'),
    target_fixture="cambio",
)
def when_swap_changed(client, respuesta, slot, gramos, food):
    entrada = _entrada(respuesta, _hoy(), slot)
    otro = _otro_plato(client, entrada["dish_id"])
    resp = client.patch(
        f"/plans/entries/{entrada['id']}",
        json={
            "status": "swapped",
            "dish_id": otro["id"],
            "items": [{"food_id": _id_de(client, food), "grams": gramos}],
        },
    )
    assert resp.status_code == 200, resp.text
    return {"fila": resp.json(), "planeado": entrada["dish_id"], "comido": otro["id"]}


@then(parsers.parse('the {slot:w} of today in the diary is only {gramos:d} g of "{food}"'))
def then_only(client, cambio, slot, gramos, food):
    (entrada,) = _de_la_comida(client, slot)
    assert (entrada["food_name"], entrada["grams"], entrada["dish_id"]) == (food, gramos, cambio["comido"])


@when(parsers.parse("I try to log in the {slot:w} of today a food that does not exist"))
def when_log_foreign(client, respuesta, slot):
    entrada = _entrada(respuesta, _hoy(), slot)
    resp = client.patch(
        f"/plans/entries/{entrada['id']}", json={"status": "done", "items": [{"food_id": 99999, "grams": 100}]}
    )
    assert resp.status_code == 404, resp.text


def _item_de_hoy(client, slot, food):
    return next(i for i in _ahora(client, slot)["items"] if i["food_name"] == food)


@then(parsers.parse('the {slot:w} of today calls "{food}" by its short name, at {kcal:d} kcal per 100 g'))
def then_short_and_kcal(client, slot, food, kcal):
    item = _item_de_hoy(client, slot, food)
    assert (item["short_name"], item["kcal_100g"]) == (food, kcal)


@then(parsers.parse('one piece of "{food}" is a "{una}" of {gramos:d} g, and two are "{varias}"'))
def then_piece(client, food, una, gramos, varias):
    assert _item_de_hoy(client, "comida", food)["piece"] == {"grams": gramos, "one": una, "many": varias}


# --- cambiar cantidades e ingredientes en el plan (#563) ----------------------
def _cambiar(client, respuesta, slot, items, name=None):
    entrada = _entrada(respuesta, _hoy(), slot)
    return client.put(f"/plans/entries/{entrada['id']}/items", json={"name": name, "items": items, "date": _hoy()})


@when(
    parsers.parse(
        'I change the {slot:w} of today in the plan to "{nombre}" with {g1:d} g of "{f1}" and {g2:d} g of "{f2}"'
    ),
    target_fixture="cambiada",
)
def when_change_planned(client, respuesta, slot, nombre, g1, f1, g2, f2):
    antes = {"recetas": _recetas(client), "plan": _plan_de_hoy(client), "slot": slot}
    resp = _cambiar(
        client,
        respuesta,
        slot,
        [{"food_id": _id_de(client, f1), "grams": g1}, {"food_id": _id_de(client, f2), "grams": g2}],
        nombre,
    )
    assert resp.status_code == 200, resp.text
    return antes


@then(
    parsers.parse('the plan of today has in the {slot:w} "{nombre}" with {g1:d} g of "{f1}" and {g2:d} g of "{f2}"')
)
def then_planned_changed(client, slot, nombre, g1, f1, g2, f2):
    fila = _ahora(client, slot)
    assert fila["dish_name"] == nombre
    assert [(i["food_name"], i["grams"]) for i in fila["items"]] == [(f1, g1), (f2, g2)]


@then(parsers.parse("the {slot:w} of today has no kcal, not zero"))
def then_planned_unmeasured(client, slot):
    assert _ahora(client, slot)["kcal"] is None


@then("the other meals of the plan are as they were")
def then_others_same(client, cambiada):
    def otras(plan):
        return [e for e in plan if e["slot"] != cambiada["slot"]]

    assert otras(_plan_de_hoy(client)) == otras(cambiada["plan"])


@then("the recipes are as they were")
def then_recipes_untouched(client, cambiada):
    assert _recetas(client) == cambiada["recetas"]


@then(parsers.parse('the shopping list of this week has {gramos:d} g of "{food}"'))
def then_shopping_has(client, gramos, food):
    lista = client.get(f"/plans/{_lunes().isoformat()}/shopping").json()
    assert {i["name"]: i["grams"] for a in lista["aisles"] for i in a["items"]}.get(food) == gramos


@then(
    parsers.parse(
        'the {slot:w} of today in the diary is a whole dish "{nombre}" with {g1:d} g of "{f1}" and {g2:d} g of "{f2}"'
    )
)
def then_whole_dish(client, slot, nombre, g1, f1, g2, f2):
    entradas = _de_la_comida(client, slot)
    assert [(e["food_name"], e["grams"]) for e in entradas] == [(f1, g1), (f2, g2)]
    assert {(e["group_name"], e["group_servings"]) for e in entradas} == {(nombre, 1)}


@when(parsers.parse('I change only the grams of "{food}" in the {slot:w} of today to {gramos:d}'), target_fixture="original")
def when_change_one(client, respuesta, food, slot, gramos):
    items = _ahora(client, slot)["items"]
    resp = _cambiar(
        client,
        respuesta,
        slot,
        [{"food_id": i["food_id"], "grams": gramos if i["food_name"] == food else i["grams"]} for i in items],
    )
    assert resp.status_code == 200, resp.text
    return items


@when(parsers.parse("I put the {slot:w} of today back as it was"))
def when_put_back(client, respuesta, slot, original):
    resp = _cambiar(client, respuesta, slot, [{"food_id": i["food_id"], "grams": i["grams"]} for i in original])
    assert resp.status_code == 200, resp.text


@then(parsers.parse('in the {slot:w} of today only "{food}" is changed'))
def then_only_changed(client, slot, food):
    fila = _ahora(client, slot)
    assert [i["food_name"] for i in fila["items"] if i["changed"]] == [food]
    assert fila["dish_name"].startswith("Plato ")


@then(parsers.parse("in the {slot:w} of today nothing is changed"))
def then_nothing_changed(client, slot):
    assert not any(i["changed"] for i in _ahora(client, slot)["items"])


@when(parsers.parse("I put another dish in the {slot:w} of today"), target_fixture="puesto")
def when_replan(client, respuesta, slot):
    entrada = _entrada(respuesta, _hoy(), slot)
    otro = _otro_plato(client, entrada["dish_id"])
    resp = client.put(f"/plans/entries/{entrada['id']}/dish", json={"dish_id": otro["id"], "date": _hoy()})
    assert resp.status_code == 200, resp.text
    return otro


@then(parsers.parse("the {slot:w} of today is that dish, with nothing changed"))
def then_is_that_dish(client, slot, puesto):
    fila = _ahora(client, slot)
    assert fila["dish_name"] == puesto["name"]
    assert [(i["food_name"], i["changed"]) for i in fila["items"]] == [("Pollo", False), ("Aceite", False)]


@then(parsers.parse("changing the {slot:w} of today in the plan is refused with {codigo:d}"))
def then_change_refused(client, respuesta, slot, codigo):
    resp = _cambiar(client, respuesta, slot, [{"food_id": _id_de(client, "Pollo"), "grams": 90}])
    assert resp.status_code == codigo, resp.text


@then(parsers.parse("the {slot:w} of today cannot be left empty"))
def then_not_empty(client, respuesta, slot):
    assert _cambiar(client, respuesta, slot, []).status_code == 422


@then(parsers.parse("the {slot:w} of today cannot take a food that does not exist"))
def then_not_foreign(client, respuesta, slot):
    assert _cambiar(client, respuesta, slot, [{"food_id": 99999, "grams": 90}]).status_code == 404
