"""Favoritos (#561): lo que los escenarios no pueden ver desde la respuesta."""

import asyncio

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession


@pytest.fixture()
def consultas(client, monkeypatch):
    """Cuántas consultas cuesta una petición."""
    from app.db import get_session
    from app.main import app

    async def motor() -> AsyncEngine:
        async for session in app.dependency_overrides[get_session]():
            return session.bind

    engine = asyncio.run(motor()).sync_engine
    vistas: list[str] = []
    event.listen(engine, "before_cursor_execute", lambda *a: vistas.append(a[2]))

    def contar(url) -> int:
        vistas.clear()
        resp = client.get(url)
        assert resp.status_code == 200, resp.text
        assert resp.json() and vistas
        return len(vistas)

    return contar


def _sembrar(client, desde, hasta):
    """Alimentos y platos favoritos, apuntados tres días cada uno."""
    for i in range(desde, hasta):
        food = client.post("/foods", json={"name": f"Yogur {i}", "kcal_100g": 60}).json()["id"]
        dish = client.post(
            "/dishes", json={"name": f"Plato {i}", "ingredients": [{"food_id": food, "grams": 100}]}
        ).json()["id"]
        assert client.put(f"/foods/{food}/favorite").status_code == 204
        assert client.put(f"/dishes/{dish}/favorite").status_code == 204
        for dia in (1, 2, 3):
            momento = f"2027-01-0{dia}T09:00:00+01:00"
            client.post(f"/dishes/{dish}/log", json={"meal_slot": "comida", "logged_at": momento})
            client.post(
                "/food-log",
                json={"food_id": food, "grams": 100, "meal_slot": "desayuno", "logged_at": momento},
            )


@pytest.mark.parametrize(
    "url", ["/foods?q=yogur", "/foods/mine", "/foods/frequent?limit=12", "/foods/habitual", "/dishes"]
)
def test_the_marks_cost_the_same_queries_however_many_rows(client, consultas, url):
    import time_machine

    with time_machine.travel("2027-01-04T12:00:00+01:00", tick=True):
        _sembrar(client, 0, 2)
        con_dos = consultas(url)
        _sembrar(client, 2, 6)
        assert consultas(url) == con_dos


def test_two_taps_at_once_leave_one_mark_and_no_error(client, monkeypatch):
    """Las dos peticiones miran antes de que ninguna escriba: la segunda choca
    con la clave y contesta lo mismo, que es lo que se pedía."""
    food = client.post("/foods", json={"name": "Yogur", "kcal_100g": 60}).json()["id"]
    url = f"/foods/{food}/favorite"
    assert client.put(url).status_code == 204

    real, miradas = AsyncSession.get, []

    async def ciega(self, *args, **kw):
        miradas.append(args)
        return None if len(miradas) == 1 else await real(self, *args, **kw)

    monkeypatch.setattr(AsyncSession, "get", ciega)
    assert client.put(url).status_code == 204
    assert len(miradas) == 2
    assert client.get(f"/foods/{food}").json()["favorite"] is True
