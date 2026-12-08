"""Los alimentos sintéticos de P0 (`tests/sinteticos.py`) son válidos hoy.

No fijan comportamiento de #409–#414: sólo que los datos de partida entran por
las puertas que ya existen, para que un fallo futuro se lea como un fallo de la
regla y no del fixture.
"""

import asyncio

import pytest
from sqlalchemy import select

from app import openfoodfacts
from app.mcp_food import ItemIn
from app.models import Food
from app.schemas import FoodIn
from tests import sinteticos as s

EANS = [
    s.EAN_POLLO_FRESCO,
    s.EAN_POLLO_FIAMBRE,
    s.EAN_GARBANZOS_360,
    s.EAN_ACEITE,
    s.EAN_DESCONOCIDO,
]


@pytest.mark.parametrize("ean", EANS)
def test_los_codigos_son_de_circulacion_restringida_y_validos(ean):
    assert ean.startswith("2"), "prefijo 20–29: GS1 no lo asigna a ningún producto"
    assert s.ean13(ean[:12]) == ean
    assert openfoodfacts.looks_like_a_barcode(ean)


def test_el_digito_de_control_es_el_de_gs1():
    # 400638133393 → 1, ejemplo de la especificación GS1.
    assert s.ean13("400638133393") == "4006381333931"


@pytest.mark.parametrize("clave", list(s.TUYOS))
def test_cada_alimento_es_un_alta_valida(clave):
    FoodIn.model_validate(s.TUYOS[clave])


def test_todos_entran_y_el_fresco_y_el_fiambre_son_dos(client):
    foods = s.alta_todos(client)
    assert len({f["id"] for f in foods.values()}) == len(s.TUYOS)
    pollos = {f["name"]: f for f in client.get("/foods", params={"q": "pollo"}).json()}
    assert pollos[s.POLLO_FRESCO["name"]]["kcal_100g"] == 110
    assert pollos[s.POLLO_FIAMBRE["name"]]["kcal_100g"] == 95
    # `package_grams` se guarda pero `FoodOut` (REST) no lo devuelve todavía:
    # hueco anotado para #413 en docs/p0-validacion.md.
    assert foods["garbanzos_360"]["fiber_100g"] is None


def test_el_catalogo_sintetico_es_compartido(db_sessionmaker):
    ids = asyncio.run(s.sembrar_catalogo(db_sessionmaker))

    async def leer():
        async with db_sessionmaker() as session:
            return list(await session.scalars(select(Food).where(Food.id.in_(ids))))

    assert all(f.user_id is None for f in asyncio.run(leer()))


def test_la_ficha_off_se_lee_con_su_envase():
    leida = openfoodfacts.read_product(s.EAN_GARBANZOS_360, s.ficha_off(s.GARBANZOS_360))
    assert leida.package_grams == 360
    assert leida.brand == s.SUPER
    assert leida.nutrients["fiber"] is None


def test_el_cuenco_es_una_linea_valida():
    ItemIn.model_validate(s.item_cuenco(1))
    ItemIn.model_validate(s.item_cuenco(1, count=0.5, measure_grams=None))
