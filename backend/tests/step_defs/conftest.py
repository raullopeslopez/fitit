"""Pasos que comparten varias features.

La compra de una semana (plan v2) se ve desde dos sitios: el envío a Taski la
abre y el ticket la cierra. Sus pasos viven aquí para que las dos features digan
lo mismo con las mismas palabras.
"""

from datetime import date, timedelta

import pytest
from pytest_bdd import given, parsers, then, when

from app.main import app
from app.taski import get_taski


def lunes_de_hoy() -> date:
    hoy = date.today()
    return hoy - timedelta(days=hoy.weekday())


class TaskiVacio:
    """Un Taski que acepta todo. Lo que importa aquí es que el envío salió bien."""

    def __init__(self):
        self.items = []

    async def listar(self) -> list[dict]:
        return list(self.items)

    async def anadir(self, item: dict) -> None:
        self.items.append({**item, "checked": False})


@pytest.fixture()
def taski_vacio():
    app.dependency_overrides[get_taski] = TaskiVacio
    yield
    app.dependency_overrides.pop(get_taski, None)


def _mandar(client):
    resp = client.post(f"/plans/{lunes_de_hoy().isoformat()}/shopping/taski", json={"skip_food_ids": []})
    assert resp.status_code == 200, resp.text


@given("that week's list was sent to Taski")
def given_sent(client, taski_vacio):
    _mandar(client)


@when("that week's list is sent to Taski again")
def when_sent_again(client, taski_vacio):
    _mandar(client)


def _compra(client):
    resp = client.get(f"/plans/{lunes_de_hoy().isoformat()}")
    assert resp.status_code == 200, resp.text
    return resp.json()["shopping"]


@then("that week is waiting for its ticket")
def then_waiting(client):
    compra = _compra(client)
    assert compra is not None
    assert compra["sent_at"] is not None
    assert compra["ticket_at"] is None


@then("that week is no longer waiting for its ticket")
def then_closed(client):
    compra = _compra(client)
    assert compra is not None
    assert compra["ticket_at"] is not None


@then("that week is not waiting for any ticket")
def then_nothing(client):
    assert _compra(client) is None


@given("the app runs in production")
def given_production(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "env", "production")


@given(parsers.parse('the allowed emails are "{emails}"'))
def given_allowed_emails(monkeypatch, emails):
    from app.config import settings

    monkeypatch.setattr(settings, "allowed_emails", emails)


# De dónde salen las cifras de un alimento (`source_kind`), dicho desde la app.
# Lo comparten el escáner y la lectura de la etiqueta: son las dos únicas
# respuestas que la app puede dar.


def _guardar_con_fuente(client, name, source_kind):
    body = {"name": name, "kcal_100g": 61, "protein_100g": 3.8}
    if source_kind is not None:
        body["source_kind"] = source_kind
    return client.post("/foods", json=body)


@given(
    parsers.parse('I saved "{name}" with figures that came from "{source_kind}"'),
    target_fixture="food",
)
def given_saved_with_source(client, name, source_kind):
    resp = _guardar_con_fuente(client, name, source_kind)
    assert resp.status_code == 201, resp.text
    return resp.json()


@when(
    parsers.parse('I save "{name}" with figures that came from "{source_kind}"'),
    target_fixture="saved",
)
def when_save_with_source(client, name, source_kind):
    return _guardar_con_fuente(client, name, source_kind)


@when(
    parsers.parse('I save "{name}" with figures that came from nowhere in particular'),
    target_fixture="saved",
)
def when_save_typed(client, name):
    return _guardar_con_fuente(client, name, None)


@when(parsers.parse('I correct "{name}" to {kcal:g} kcal per 100 g'))
def when_correct_kcal(client, food, name, kcal):
    resp = client.patch(f"/foods/{food['id']}", json={"kcal_100g": kcal})
    assert resp.status_code == 200, resp.text


@when(parsers.parse('I rename "{name}" to "{new_name}"'))
def when_rename(client, food, name, new_name):
    resp = client.patch(f"/foods/{food['id']}", json={"name": new_name})
    assert resp.status_code == 200, resp.text


def _alimento_llamado(client, name):
    found = [f for f in client.get("/foods", params={"q": name}).json() if f["name"] == name]
    assert len(found) == 1, found
    return found[0]


@then(parsers.parse('"{name}" says its figures came from "{source_kind}"'))
def then_source_kind(client, name, source_kind):
    assert _alimento_llamado(client, name)["source_kind"] == source_kind


@then(parsers.parse('"{name}" does not say where its figures came from'))
def then_no_source_kind(client, name):
    assert _alimento_llamado(client, name)["source_kind"] is None


@then("the food is refused as invalid")
def then_food_refused(client, saved):
    assert saved.status_code == 422, saved.text
    assert client.get("/foods", params={"q": "Yogur natural"}).json() == []
