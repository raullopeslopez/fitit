"""Alimentos sintéticos para la validación de P0 (#415, `docs/p0-validacion.md`).

Datos inventados de punta a punta: ninguna marca, ningún producto y ningún código
de barras de este archivo existe en una tienda. Sirven igual para la suite (SQLite
en memoria) que para sembrar `fitit_dev`; **nunca** para producción.

- **Códigos de barras.** Prefijo GS1 `200`, el de circulación restringida: GS1 no
  lo asigna a ningún fabricante, así que no puede chocar con un producto real ni
  con lo que Open Food Facts conozca. El dígito de control es válido, para que un
  validador estricto que llegue después (#409) no los tome por basura.
- **Cifras.** Verosímiles, redondas y deliberadamente distintas entre el pollo
  fresco y el fiambre: si un test confunde uno con otro, las kcal lo delatan.
- **`None` es «sin medir».** Donde una cifra falta, falta a propósito (regla
  `NULL` no es `0` de CLAUDE.md).

Sólo hay aquí lo que la app acepta hoy (`FoodIn`, `ItemIn`, la ficha de OFF que
lee `openfoodfacts.read_product`). Lo que traigan #409–#414 (formatos, peso
escurrido, densidad, calibración) se añade cuando exista, no antes.
"""

from __future__ import annotations

from app.models import Food
from app.naming import fold_exercise_name

MARCA = "Granja Ficticia"
SUPER = "Súper Ficticio"


def ean13(base12: str) -> str:
    """Los 12 primeros dígitos más su dígito de control GS1."""
    assert len(base12) == 12 and base12.isdigit(), base12
    suma = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(base12))
    return base12 + str((10 - suma % 10) % 10)


EAN_POLLO_FRESCO = ean13("200000041501")
EAN_POLLO_FIAMBRE = ean13("200000041502")
EAN_GARBANZOS_360 = ean13("200000041503")
EAN_ACEITE = ean13("200000041504")
# Uno que nadie tiene: ni tu catálogo ni el OFF falso de un escenario.
EAN_DESCONOCIDO = ean13("200000041599")


# --- Alimentos tuyos, como cuerpos de `POST /foods` (`FoodIn`) -------------------

POLLO_FRESCO = {
    "name": "Pechuga de pollo troceada",
    "brand": MARCA,
    "barcode": EAN_POLLO_FRESCO,
    "kcal_100g": 110,
    "protein_100g": 23,
    "fat_100g": 1.5,
    "carbs_100g": 0,
    "package_grams": 400,
}

POLLO_FIAMBRE = {
    "name": "Pechuga de pollo en lonchas",
    "brand": MARCA,
    "barcode": EAN_POLLO_FIAMBRE,
    "kcal_100g": 95,
    "protein_100g": 18,
    "fat_100g": 1.8,
    "carbs_100g": 1.5,
    "package_grams": 150,
}

# El envase de 360 g de #413. Hoy sólo existe `package_grams` (peso neto); el peso
# escurrido no tiene columna todavía, así que no se inventa aquí.
GARBANZOS_360 = {
    "name": "Garbanzos cocidos",
    "brand": SUPER,
    "barcode": EAN_GARBANZOS_360,
    "kcal_100g": 120,
    "protein_100g": 7,
    "fat_100g": 2,
    "carbs_100g": 16,
    "fiber_100g": None,  # sin medir, no cero
    "package_grams": 360,
}

# Densidad documentada para #414: 0,91 g/ml (aceite de oliva a 20 °C). La app no
# convierte volumen todavía; el número vive aquí para que el test que llegue use
# el mismo y no otro.
ACEITE_DENSIDAD_G_ML = 0.91
ACEITE = {
    "name": "Aceite de oliva virgen extra",
    "brand": MARCA,
    "barcode": EAN_ACEITE,
    "kcal_100g": 900,
    "protein_100g": 0,
    "fat_100g": 100,
    "carbs_100g": 0,
}

# Sin marca ni código: el alimento casero de las medidas personales (#410/#411).
LENTEJAS = {"name": "Lentejas estofadas", "kcal_100g": 116, "protein_100g": 9}

TUYOS = {
    "pollo_fresco": POLLO_FRESCO,
    "pollo_fiambre": POLLO_FIAMBRE,
    "garbanzos_360": GARBANZOS_360,
    "aceite": ACEITE,
    "lentejas": LENTEJAS,
}


def alta(client, body: dict, *, prefix: str = "") -> dict:
    """`POST /foods` con un cuerpo de arriba. `prefix="/api"` con el `create_web`
    de los escenarios MCP; vacío con el `client` de `tests/conftest.py`."""
    resp = client.post(f"{prefix}/foods", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def alta_todos(client, *, prefix: str = "") -> dict[str, dict]:
    """Da de alta todos los de `TUYOS` y los devuelve por su clave."""
    return {clave: alta(client, body, prefix=prefix) for clave, body in TUYOS.items()}


# --- Catálogo compartido (`user_id IS NULL`) -------------------------------------
# Lo escriben sólo los imports; en un test se siembra por fuera, como hacen
# `test_food_isolation.py` y el paso «a catalogue food» de `test_mcp_food.py`.

CATALOGO = [
    {"name": "Pollo, pechuga, sin piel, cruda", "kcal_100g": 112, "protein_100g": 23.5},
    {"name": "Pollo, pechuga, en lonchas (fiambre)", "kcal_100g": 101, "protein_100g": 19},
]


async def sembrar_catalogo(sessionmaker, filas: list[dict] = CATALOGO) -> list[int]:
    async with sessionmaker() as session:
        foods = [
            Food(
                user_id=None,
                name=f["name"],
                name_folded=fold_exercise_name(f["name"]),
                source="ciqual",
                carb_convention="available",
                kcal_100g=f.get("kcal_100g"),
                protein_100g=f.get("protein_100g"),
            )
            for f in filas
        ]
        session.add_all(foods)
        await session.commit()
        return [f.id for f in foods]


# --- Open Food Facts falso -------------------------------------------------------


def ficha_off(body: dict, *, quantity: str | None = None) -> dict:
    """La respuesta cruda de OFF para uno de los alimentos de arriba, con la forma
    que leen `openfoodfacts.read_product` y los dos OFF falsos que ya existen
    (`off` en `test_mcp_food.py`, `_install` en `test_scan_barcode.py`)."""
    nutriments = {
        "energy-kcal_100g": body.get("kcal_100g"),
        "proteins_100g": body.get("protein_100g"),
        "fat_100g": body.get("fat_100g"),
        "carbohydrates_100g": body.get("carbs_100g"),
        "fiber_100g": body.get("fiber_100g"),
    }
    product = {
        "product_name": body["name"],
        "brands": body.get("brand") or "",
        "nutrition_data_per": "100g",
        "nutriments": {k: v for k, v in nutriments.items() if v is not None},
    }
    if quantity is None and body.get("package_grams"):
        quantity = f"{body['package_grams']:g} g"
    if quantity is not None:
        product["quantity"] = quantity
    return {"status": 1, "product": product}


# --- Líneas de `log_food` / `preview_food` (`ItemIn`) ---------------------------


def item_cuenco(food_id: int, *, count: float = 1, measure_grams: float | None = 250) -> dict:
    """Un cuenco de algo: la medida casera que #410 corrige de 250 a 350 g."""
    item = {"food_id": food_id, "measure": "cuenco", "count": count}
    if measure_grams is not None:
        item["measure_grams"] = measure_grams
    return item
