"""Pasos de `nearby_shops.feature`. Sin red: el servicio de mapas es un doble."""

import logging

import httpx
import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from app import nearby
from app.main import app
from app.routers.shops import get_shop_finder

scenarios("../features/nearby_shops.feature")

LAT, LON = 40.41678, -3.70379
METRES_PER_DEGREE = 111_195


class Finder:
    def __init__(self, elements=(), error=None):
        self.elements, self.error, self.calls = list(elements), error, []

    async def __call__(self, lat, lon, metres):
        self.calls.append((lat, lon, metres))
        if self.error:
            raise self.error
        return self.elements


@pytest.fixture(autouse=True)
def sin_cache():
    nearby.CACHE.clear()
    yield
    nearby.CACHE.clear()
    app.dependency_overrides.pop(get_shop_finder, None)


@pytest.fixture
def ctx():
    return {}


def _usa(ctx, finder):
    ctx["finder"] = finder
    app.dependency_overrides[get_shop_finder] = lambda: finder


@given("these shops around me:")
@given(parsers.parse("{small:d} small shops closer than these:"))
def given_shops(ctx, datatable, small=0):
    elements = [
        {"lat": LAT + (50 + n) / METRES_PER_DEGREE, "lon": LON, "tags": {"name": f"Tienda {n}"}}
        for n in range(small)
    ]
    for name, brand, wikidata, metres in datatable[1:]:
        tags = {"name": name, "brand": brand, "brand:wikidata": wikidata}
        elements.append(
            {
                "lat": LAT + int(metres) / METRES_PER_DEGREE,
                "lon": LON,
                "tags": {k: v for k, v in tags.items() if v},
            }
        )
    _usa(ctx, Finder(elements))


@given("there are no shops around me")
def given_none(ctx):
    _usa(ctx, Finder())


@given("the map service does not answer")
def given_down(ctx):
    _usa(ctx, Finder(error=nearby.Unreachable("timeout")))


@given(parsers.parse('I shop at "{name}"'))
def given_mine(client, name):
    assert client.patch("/targets", json={"shops": [name]}).status_code == 200


@when("I look for shops nearby")
def when_look(client, ctx):
    ctx["resp"] = client.post("/shops/nearby", json={"lat": LAT, "lon": LON})


@when(parsers.parse("I look for shops at {lat:f}, {lon:f}"))
def when_look_at(client, ctx, lat, lon):
    _usa(ctx, Finder())
    ctx["resp"] = client.post("/shops/nearby", json={"lat": lat, "lon": lon})


def _shops(ctx):
    assert ctx["resp"].status_code == 200, ctx["resp"].text
    return ctx["resp"].json()["shops"]


@then(parsers.parse('the shops nearby are "{names}"'))
def then_shops(ctx, names):
    assert [s["name"] for s in _shops(ctx)] == names.split(", ")


@then(parsers.parse('"{name}" is about {metres:d} metres away'))
def then_metres(ctx, name, metres):
    (shop,) = [s for s in _shops(ctx) if s["name"] == name]
    assert shop["metres"] == pytest.approx(metres, abs=5)
    assert shop["lat"] == pytest.approx(LAT + metres / METRES_PER_DEGREE)


@then(parsers.parse('there are {count:d} shops nearby, and "{names}" are among them'))
def then_among(ctx, count, names):
    found = [s["name"] for s in _shops(ctx)]
    assert len(found) == count
    assert set(names.split(", ")) <= set(found)


@then("there are no shops nearby")
def then_no_shops(ctx):
    assert _shops(ctx) == []


@then("the map service was asked once, with my place rounded")
def then_once(ctx):
    ((lat, lon, _),) = ctx["finder"].calls
    assert (lat, lon) == (40.42, -3.70)


@then(parsers.parse("the search is refused with {status:d}"))
def then_refused(ctx, status):
    assert ctx["resp"].status_code == status


@then("I still have no shops of my own")
def then_unchosen(client):
    assert client.get("/targets").json()["shops"] == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(429),
        httpx.Response(200, text="<html>busy</html>"),
        # Overpass cuenta en `remark`, con un 200, que se quedó a medias.
        httpx.Response(200, json={"elements": [], "remark": "runtime error: Query timed out"}),
    ],
)
async def test_a_bad_answer_from_the_map_service_is_not_an_empty_street(monkeypatch, answer):
    monkeypatch.setattr(nearby, "TRANSPORT", httpx.MockTransport(lambda _: answer))
    monkeypatch.setattr(nearby, "RETRY_SECONDS", 0)
    with pytest.raises(nearby.Unreachable):
        await nearby.find_shops(40.42, -3.7, 1500)


@pytest.mark.anyio
async def test_the_query_takes_the_centre_of_a_building(monkeypatch):
    body = {"elements": [{"type": "way", "center": {"lat": 40.4, "lon": -3.7}, "tags": {"name": "Lidl"}}]}
    asked = []

    def answer(request):
        asked.append(request)
        return httpx.Response(200, json=body)

    monkeypatch.setattr(nearby, "TRANSPORT", httpx.MockTransport(answer))
    (shop,) = await nearby.find_shops(40.42, -3.7, 1500)
    assert (shop["lat"], shop["lon"]) == (40.4, -3.7)
    # Dónde estás va en el cuerpo: en la dirección acabaría en un registro.
    assert "40.42" not in str(asked[0].url)


def _atiende(monkeypatch, *respuestas):
    """Cada servicio contesta lo suyo, en orden; devuelve a quién se ha preguntado."""
    cola, asked = list(respuestas), []

    def answer(request):
        asked.append(request.url.host)
        host, response = cola.pop(0)
        assert request.url.host == host
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(nearby, "TRANSPORT", httpx.MockTransport(answer))
    monkeypatch.setattr(nearby, "RETRY_SECONDS", 0)
    return asked


OVERPASS, PHOTON = "overpass.private.coffee", "photon.komoot.io"


def _photon(*names):
    return httpx.Response(
        200,
        json={
            "features": [
                {"properties": {"name": n} if n else {}, "geometry": {"coordinates": [-3.7, 40.4 + i / 1000]}}
                for i, n in enumerate(names)
            ]
        },
    )


@pytest.mark.anyio
@pytest.mark.parametrize("fallo", [httpx.Response(504), httpx.Response(406), httpx.ReadTimeout("lento")])
async def test_if_the_first_map_service_fails_the_second_one_answers(monkeypatch, caplog, fallo):
    asked = _atiende(monkeypatch, (OVERPASS, fallo), (PHOTON, _photon("Lidl", None, "La Huerta")))
    monkeypatch.setattr(nearby.log, "propagate", True)
    monkeypatch.setattr(logging.getLogger("app"), "propagate", True)
    # `httpx` apunta la dirección entera de cada petición, y en producción sale.
    with caplog.at_level("INFO"):
        shops = await nearby.find_shops(40.42, -3.7, 2300)
    assert asked == [OVERPASS, PHOTON]
    found = [(s["lat"], s["lon"], s["tags"]["name"]) for s in shops if s["tags"].get("name")]
    assert found == [(40.4, -3.7, "Lidl"), (40.402, -3.7, "La Huerta")]
    # Por qué falló se escribe; dónde estabas, no.
    assert OVERPASS in caplog.text
    assert "40.42" not in caplog.text


@pytest.mark.anyio
async def test_without_brands_a_repeated_name_or_a_known_chain_is_a_chain(monkeypatch):
    _atiende(monkeypatch, (OVERPASS, httpx.Response(504)), (PHOTON, _photon("BM", "Dia Market", "Casa Ana", "bm")))
    shops = await nearby.find_shops(40.42, -3.7, 2300)
    assert [s["tags"].get("brand") for s in shops] == ["BM", "Dia Market", None, "bm"]


@pytest.mark.anyio
async def test_a_busy_second_service_is_asked_once_more(monkeypatch):
    asked = _atiende(
        monkeypatch, (OVERPASS, httpx.Response(504)), (PHOTON, httpx.Response(503)), (PHOTON, _photon())
    )
    assert await nearby.find_shops(40.42, -3.7, 2300) == []
    assert asked == [OVERPASS, PHOTON, PHOTON]
