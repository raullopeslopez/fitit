"""Validación de P0 de punta a punta (#415, `docs/p0-validacion.md`).

Cada tarea (#409–#414) trae sus escenarios; aquí sólo van los recorridos que
**encadenan** varias por el chat (MCP) y la app (REST), sobre los datos de
`tests/sinteticos.py`, y lo que ninguna comprueba sola: que un preview no escriba en
ninguna de las tablas nuevas a la vez. El chat, la base y el OFF falso son los de
`test_mcp_food.py`.
"""

import asyncio
import uuid

import pytest
from sqlalchemy import func, select

from app.models import (
    ExternalIdentity,
    Food,
    FoodChange,
    FoodPackage,
    LogEntry,
    McpOperation,
    Portion,
)
from tests import sinteticos as s
from tests.step_defs import test_mcp_food as _mcp
from tests.step_defs.test_mcp_food import ISSUER, SUBJECT, now_iso

# Los fixtures del chat (`chat`, `off`, `signing_key`), como hace
# `test_commercial_formats.py`.
globals().update({k: getattr(_mcp, k) for k in ("chat", "off", "signing_key")})

TABLAS = (Food, Portion, LogEntry, FoodPackage, FoodChange, McpOperation)


@pytest.fixture()
def yo(chat):
    """El chat enlazado a mi diario, con permiso de escritura para «claude»."""

    async def enlazar(session):
        session.add(ExternalIdentity(issuer=ISSUER, subject=SUBJECT, user_id=chat.user_id))

    chat.db(enlazar)
    chat.grant("claude")
    return chat


def _filas(chat):
    async def contar(session):
        return {
            t.__tablename__: await session.scalar(select(func.count()).select_from(t))
            for t in TABLAS
        }

    return chat.db(contar)


def _rid():
    return uuid.uuid4().hex


def _ok(chat, tool, **args):
    chat.call(tool, **args)
    return chat.content()


def _preview(chat, *items):
    return _ok(chat, "preview_food", items=list(items))


def _alta_app(chat, body):
    return s.alta(chat.web, body, prefix="/api")


# --- Medio envase: EAN → preview → log → corregir → deshacer ------------------------


def test_medio_envase_identificado_por_su_codigo_de_punta_a_punta(yo, off):
    """#409 + #412 + #413 + #411: el envase de 360 g se identifica por su EAN, medio
    son 180 g con origen verificable, se apunta lo que dijo el preview, corregir el
    alimento no mueve lo apuntado y deshacer respeta de quién es cada entrada."""
    chat = yo
    ean = s.EAN_GARBANZOS_360
    off["known"][ean] = s.ficha_off(s.GARBANZOS_360)

    # Sin tenerlo: propuesta de OFF, sin escribir.
    antes = _filas(chat)
    found = _ok(chat, "find_barcode", barcode=ean)
    assert found["resolution"] == "open_food_facts"
    assert found["food"] is None
    assert _filas(chat) == antes

    # Darlo de alta por su código: cifras de OFF, revisado, con su envase.
    created = _ok(chat, "create_food", request_id=_rid(), name="Garbanzos cocidos", barcode=ean)
    food_id = created["id"]
    assert created["provisional"] is False
    assert created["package_grams"] == 360
    (formato,) = created["packages"]
    assert formato["source"] == "off"

    # Otra vez el código: es mío, y OFF no vuelve a ser preguntado.
    preguntas = off["asked"]
    found = _ok(chat, "find_barcode", barcode=ean)
    assert found["resolution"] == "mine"
    assert found["food"]["id"] == food_id
    assert off["asked"] == preguntas

    # «Medio envase»: 180 g del envase, cierto porque el formato tiene fuente.
    item = {"food_id": food_id, "measure": "envase", "count": 0.5}
    antes = _filas(chat)
    (linea,) = _preview(chat, item)["lines"]
    assert _filas(chat) == antes
    assert linea["grams"] == 180
    assert linea["quantity_source"] == "package"
    assert linea["quantity_estimated"] is False
    assert linea["estimated"] is False
    assert linea["package"]["grams_per_package"] == 360
    assert linea["package"]["format"]["source"] == "off"
    assert linea["provenance"]["origin"] == "open_food_facts"
    assert linea["provenance"]["official"] is False
    assert linea["kcal"] == pytest.approx(216)

    # Apuntarlo es apuntar lo que dijo el preview; repetir la llamada no duplica.
    rid = _rid()
    (entrada,) = chat.log([item], request_id=rid)["structuredContent"]["logged"]
    for campo in ("grams", "kcal", "quantity_source", "quantity_estimated", "estimated"):
        assert entrada[campo] == linea[campo], campo
    otra_vez = chat.log([item], request_id=rid)["structuredContent"]["logged"]
    assert [e["id"] for e in otra_vez] == [entrada["id"]]
    assert len(chat.entries()) == 1

    # Corregir el alimento (mejor medición): hacia delante, y deja rastro.
    _ok(
        chat,
        "correct_food",
        request_id=_rid(),
        food_id=food_id,
        kcal_100g=130,
        carbs_100g=21,
        source="etiqueta del bote",
        source_kind="label",
    )
    (vieja,) = chat.entries()
    assert vieja.kcal == pytest.approx(216)
    (nueva,) = chat.log([item])["structuredContent"]["logged"]
    assert nueva["grams"] == 180
    assert nueva["kcal"] == pytest.approx(234)
    historial = chat.web.get(f"/api/foods/{food_id}/changes").json()
    assert [h["action"] for h in historial] == ["create", "correct"]
    assert all(h["channel"] == "chat" for h in historial)
    assert historial[-1]["changes"]["kcal_100g"] == [120, 130]

    # Deshacer: otro chat no puede; la app no se deshace desde el chat; éste sí.
    chat.grant("otro")
    chat.undo([nueva["id"]], client_id="otro")
    assert chat.result["isError"]
    en_app = chat.web.post(
        "/api/food-log",
        json={"food_id": food_id, "grams": 50, "logged_at": now_iso()},
    ).json()
    chat.undo([en_app["id"]])
    assert chat.result["isError"]
    assert _ok(chat, "undo_entries", request_id=_rid(), entry_ids=[nueva["id"]])["undone"] == [
        nueva["id"]
    ]
    restantes = sorted(e.id for e in chat.entries())
    assert restantes == sorted([vieja.id, en_app["id"]])


# --- Aceite: ml, pulverizador calibrado y un frito, sin grasa doble -----------------

PATATAS_FRITAS = {
    "name": "Patatas fritas",
    "kcal_100g": 312,
    "protein_100g": 3.4,
    "fat_100g": 15,
    "carbs_100g": 41,
}


def test_aceite_pulverizador_y_frito_en_una_comida_sin_duplicar_grasa(yo):
    """#414 sobre #410 y #411: 10 ml son 9,1 g; el pulverizador calibrado da 1,5 g
    ciertos; el aceite de freír un frito que ya la trae se rechaza, y el que va
    encima se suma una sola vez. La grasa apuntada es exactamente la suma."""
    chat = yo
    aceite = _alta_app(chat, s.ACEITE)["id"]
    fritas = _alta_app(chat, PATATAS_FRITAS)["id"]
    pollo = _alta_app(chat, s.POLLO_FRESCO)["id"]
    _ok(chat, "correct_measure", request_id=_rid(), food_id=aceite, measure="pulsación", grams=0.25)

    # El aceite de la sartén de un frito no entra: ya está en su perfil.
    sarten = {"food_id": aceite, "ml": 10, "fat_for": [0], "fat_scope": "cooking"}
    antes = _filas(chat)
    preview = _preview(chat, {"food_id": fritas, "grams": 150}, sarten)
    assert [line["food_id"] for line in preview["lines"]] == [fritas]
    (rechazo,) = preview["unresolved"]
    assert rechazo["status"] == "fat_in_profile"
    assert _filas(chat) == antes

    spray = {"food_id": aceite, "measure": "pulsaciones", "count": 6}
    comida = [
        {"food_id": fritas, "grams": 150},
        {"food_id": aceite, "ml": 5, "fat_for": [0], "fat_scope": "extra"},
        {"food_id": pollo, "grams": 150},
        {**spray, "fat_for": [2], "fat_scope": "eaten"},
        {"food_id": aceite, "ml": 10, "split_servings": 2},
    ]
    lineas = _preview(chat, *comida)["lines"]
    logged = chat.log(comida)["structuredContent"]
    assert logged["unresolved"] == []
    entradas = logged["logged"]
    gramos = [e["grams"] for e in entradas]
    assert gramos == [line["grams"] for line in lineas]
    assert gramos == pytest.approx([150, 4.55, 150, 1.5, 4.55])

    extra, pulsaciones, repartido = entradas[1], entradas[3], entradas[4]
    assert extra["added_fat"]["scope"] == "extra"
    assert extra["volume_ml"] == 5
    assert extra["quantity_source"] == "declared"
    assert pulsaciones["quantity_estimated"] is False
    assert pulsaciones["estimated"] is False
    assert repartido["split"]["total_grams"] == pytest.approx(9.1)
    assert (repartido["split"]["servings"], repartido["split"]["eaten"]) == (2, 1)

    # La grasa apuntada: la del frito y la del pollo según su perfil, y el aceite
    # una sola vez. Ni la sartén del frito ni un porcentaje de absorción.
    grasa = sum(e.fat for e in chat.entries())
    assert grasa == pytest.approx(150 * 0.15 + 150 * 0.015 + 4.55 + 1.5 + 4.55)


# --- Medida estimada: reutilizada sigue estimada; corregida, cierta; histórico igual --


def _mia(chat, food_id):
    (mia,) = [p for p in chat.web.get(f"/api/foods/{food_id}").json()["portions"] if p["mine"]]
    return mia


def test_medida_estimada_reutilizada_corregida_y_el_historico_intacto(yo):
    """#410 + #411 por el chat y la app: el primer cuenco lo estima el chat; el
    segundo pesa lo mismo y **sigue** siendo estimación; `correct_measure` lo deja
    en 350 g y cierto; los dos de antes no se mueven, ni en el chat ni en la app."""
    chat = yo
    lentejas = _alta_app(chat, s.LENTEJAS)["id"]

    (primero,) = chat.log([s.item_cuenco(lentejas)])["structuredContent"]["logged"]
    assert (primero["grams"], primero["estimated"]) == (250, True)
    assert primero["kept_measure"]["grams"] == 250

    reutilizado = s.item_cuenco(lentejas, measure_grams=None)
    (linea,) = _preview(chat, reutilizado)["lines"]
    (segundo,) = chat.log([reutilizado])["structuredContent"]["logged"]
    for e in (linea, segundo):
        assert e["grams"] == 250
        assert e["quantity_source"] == "portion"
        assert e["quantity_estimated"] is True
        assert e["estimated"] is True

    # La app ve la medida como estimación, y el chat también.
    mia = _mia(chat, lentejas)
    assert (mia["label"], mia["grams"], mia["estimated"]) == ("cuenco", 250, True)
    (encontrado,) = _ok(chat, "search_foods", text="lentejas estofadas")["foods"]
    assert {p["label"]: p["estimated"] for p in encontrado["portions"]}["cuenco"] is True

    # Corrección explícita: 350 g, cierta desde ya.
    _ok(chat, "correct_measure", request_id=_rid(), food_id=lentejas, measure="cuenco", grams=350)
    (linea,) = _preview(chat, reutilizado)["lines"]
    (tercero,) = chat.log([reutilizado])["structuredContent"]["logged"]
    for e in (linea, tercero):
        assert e["grams"] == 350
        assert e["quantity_estimated"] is False
        assert e["estimated"] is False
    assert (_mia(chat, lentejas)["grams"], _mia(chat, lentejas)["estimated"]) == (350, False)

    # El histórico no cambia: ni gramos, ni kcal, ni la marca de estimado.
    por_id = {e["id"]: e for e in chat.web.get("/api/food-log").json()["entries"]}
    for antes in (primero, segundo):
        e = por_id[antes["id"]]
        assert e["grams"] == 250
        assert e["kcal"] == pytest.approx(antes["kcal"])
        assert e["quantity_estimated"] is True
    assert por_id[tercero["id"]]["quantity_estimated"] is False


# --- Fresco frente a fiambre, por la app y por el chat ------------------------------


def test_fresco_frente_a_fiambre_de_la_misma_marca(yo):
    """#409 con los sintéticos: la búsqueda trae los dos sin fundirlos; «pechuga de
    pollo» nunca se apunta como el fiambre en silencio; «en lonchas» es el fiambre;
    preview y log dicen lo mismo."""
    chat = yo
    fresco = _alta_app(chat, s.POLLO_FRESCO)
    fiambre = _alta_app(chat, s.POLLO_FIAMBRE)
    asyncio.run(s.sembrar_catalogo(chat.sessionmaker))
    assert fiambre["identity"]["state"] == "cold_cut"

    # La app busca por nombre y marca y trae los dos, como dos productos.
    ids = [f["id"] for f in chat.web.get("/api/foods", params={"q": "pechuga pollo granja"}).json()]
    assert {fresco["id"], fiambre["id"]} <= set(ids)

    # Sin estado dicho vale cualquiera menos un fiambre (identidad-producto.md §5):
    # queda uno, el fresco, y es inequívoco. Preview y log coinciden.
    pedido = {"name": "pechuga de pollo", "brand": s.MARCA, "grams": 150}
    (linea,) = _preview(chat, pedido)["lines"]
    (entrada,) = chat.log([pedido])["structuredContent"]["logged"]
    assert linea["food_id"] == entrada["food_id"] == fresco["id"]
    assert entrada["kcal"] == pytest.approx(linea["kcal"]) == pytest.approx(165)

    lonchas = {"name": "pechuga de pollo en lonchas", "brand": s.MARCA, "grams": 60}
    (linea,) = _preview(chat, lonchas)["lines"]
    (entrada,) = chat.log([lonchas])["structuredContent"]["logged"]
    assert linea["food_id"] == entrada["food_id"] == fiambre["id"]
    assert entrada["kcal"] == pytest.approx(linea["kcal"]) == pytest.approx(57)


# --- Un preview no escribe, por ningún camino nuevo ----------------------------------


def test_ningun_preview_escribe_en_ninguna_tabla(yo, off):
    """V25 de una vez: medida nueva con `measure_grams`, medida reutilizada, envase,
    ml de aceite, pulsaciones sin calibrar, reparto, crudo/cocinado, grasa con
    alcance, ambigüedad, código de barras. `foods`, `portions`, `log_entries`,
    `food_packages`, `food_changes` y `mcp_operations` quedan igual."""
    chat = yo
    tuyos = s.alta_todos(chat.web, prefix="/api")
    lentejas = tuyos["lentejas"]["id"]
    aceite = tuyos["aceite"]["id"]
    garbanzos = tuyos["garbanzos_360"]["id"]
    chat.log([s.item_cuenco(lentejas)])
    off["known"][s.EAN_DESCONOCIDO] = s.ficha_off(s.GARBANZOS_360)

    antes = _filas(chat)
    assert all(antes[t] > 0 for t in ("foods", "portions", "log_entries", "food_changes"))
    previews = [
        [{"food_id": lentejas, "measure": "plato", "count": 1, "measure_grams": 300}],
        [s.item_cuenco(lentejas, count=0.5, measure_grams=None)],
        [{"food_id": garbanzos, "measure": "bote", "count": 0.5}],
        [{"food_id": garbanzos, "measure": "lata", "count": 1}],
        [{"food_id": aceite, "ml": 10}],
        [{"food_id": aceite, "measure": "pulsaciones", "count": 6}],
        [{"food_id": aceite, "measure": "pulsación", "count": 6, "measure_grams": 0.2}],
        [{"food_id": aceite, "ml": 10, "split_servings": 2}],
        [
            {"food_id": tuyos["pollo_fresco"]["id"], "grams": 150, "weighed": "cooked"},
            {"food_id": aceite, "ml": 10, "fat_for": [0], "fat_scope": "cooking"},
        ],
        [{"name": "pechuga de pollo", "brand": s.MARCA, "grams": 150}],
        [{"name": "algo que no existe", "grams": 100}],
    ]
    for items in previews:
        _preview(chat, *items)
        assert _filas(chat) == antes, items
    _ok(chat, "find_barcode", barcode=s.EAN_DESCONOCIDO)
    _ok(chat, "find_barcode", barcode=s.EAN_GARBANZOS_360)
    assert chat.web.get(f"/api/foods/barcode/{s.EAN_DESCONOCIDO}").status_code == 200
    assert _filas(chat) == antes
