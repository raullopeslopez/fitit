"""Qué se hace con una ficha de Open Food Facts.

OFF la rellena cualquiera, así que sus fichas vienen a medias con normalidad:
campos ausentes, cifras absurdas, valores por ración. Este fichero fija que
nada de eso entra en la base de datos disfrazado de medición — las mismas dos
reglas que ya rigen la lectura de una etiqueta, aplicadas a una fuente
distinta.

Ninguna de estas pruebas toca la red: la ficha se pasa a mano, porque lo que
hay que fijar no es que OFF conteste, sino qué hacemos con lo que conteste.
"""

import pytest

from app.openfoodfacts import (
    NotFound,
    Unusable,
    looks_like_a_barcode,
    read_product,
)

EAN = "8410128750121"


def ficha(**overrides):
    product = {
        "product_name": "Yogur natural",
        "brands": "Hacendado",
        "nutrition_data_per": "100g",
        "quantity": "500 g",
        "product_quantity_unit": "g",
        "nutriments": {
            "energy-kcal_100g": 61,
            "proteins_100g": 3.8,
            "fat_100g": 3.2,
            "carbohydrates_100g": 4.5,
            "fiber_100g": 0.3,
        },
    }
    product.update(overrides)
    return {"status": 1, "product": product}


def test_a_complete_product_comes_through():
    read = read_product(EAN, ficha())
    assert read.name == "Yogur natural"
    assert read.brand == "Hacendado"
    assert read.barcode == EAN
    assert read.nutrients["kcal"] == 61
    assert read.nutrients["fiber"] == 0.3


def test_a_code_off_does_not_know_is_not_an_error():
    """Es un alimento que das de alta a mano, con su código ya puesto."""
    with pytest.raises(NotFound):
        read_product(EAN, {"status": 0})


def test_a_nutrient_off_does_not_carry_stays_unknown():
    """La mitad de las fichas de OFF no traen fibra. Raya, no cero."""
    nutriments = {k: v for k, v in ficha()["product"]["nutriments"].items() if "fiber" not in k}
    read = read_product(EAN, ficha(nutriments=nutriments))
    assert read.nutrients["fiber"] is None
    assert read.nutrients["kcal"] == 61


def test_a_product_with_no_calories_is_refused():
    """Sin kcal la ficha no contesta a la pregunta por la que escaneas."""
    nutriments = {k: v for k, v in ficha()["product"]["nutriments"].items() if "energy" not in k}
    with pytest.raises(Unusable) as refused:
        read_product(EAN, ficha(nutriments=nutriments))
    assert refused.value.reason == "sin kcal"


def test_values_per_serving_are_refused_not_rescaled():
    with pytest.raises(Unusable) as refused:
        read_product(EAN, ficha(nutrition_data_per="serving"))
    assert refused.value.reason == "por ración"


@pytest.mark.parametrize(
    "product",
    [
        {"product_quantity_unit": "ml", "quantity": "1 l"},
        {"quantity": "330 ml"},
        {"quantity": "1,5 L"},
    ],
)
def test_a_drink_is_read_and_flagged(product):
    """`_100g` es el nombre del campo, no una promesa: en una bebida esas cifras
    son por 100 ml.

    Se aceptan y se marcan, como la columna equivalente de una etiqueta:
    rechazarlas dejaba fuera media nevera —leche, bebidas vegetales, zumos,
    caldos— y en un líquido acuoso la diferencia con los gramos es del 3%. Lo
    que la regla prohíbe es **convertir a escondidas**, y aquí no se convierte
    nada: los números se guardan tal cual y la pantalla dice de qué unidad
    salen antes de que nadie pulse guardar.
    """
    read = read_product(EAN, ficha(**product))
    assert read.per == "100ml"
    assert read.nutrients["kcal"] == 61


def test_a_solid_says_it_is_grams():
    assert read_product(EAN, ficha()).per == "100g"


def test_an_absurd_figure_is_dropped_rather_than_stored():
    nutriments = {**ficha()["product"]["nutriments"], "proteins_100g": 4000}
    read = read_product(EAN, ficha(nutriments=nutriments))
    assert read.nutrients["protein"] is None
    assert read.nutrients["kcal"] == 61


def test_only_the_first_brand_is_kept():
    """OFF encadena marcas separadas por comas; en el campo cabe una."""
    assert read_product(EAN, ficha(brands="Hacendado, Mercadona")).brand == "Hacendado"


def test_a_nameless_product_is_still_scannable():
    """Sin nombre se teclea el nombre, que es un campo. Lo caro son las cifras."""
    read = read_product(EAN, ficha(product_name=""))
    assert read.name is None
    assert read.nutrients["kcal"] == 61


@pytest.mark.parametrize("code", ["8410128750121", "12345678", "012345678905"])
def test_a_real_barcode_is_recognised(code):
    assert looks_like_a_barcode(code)


@pytest.mark.parametrize("code", ["", "841012", "pollo", "8410-12875", "841012875012123"])
def test_something_that_is_not_a_barcode_is_not(code):
    assert not looks_like_a_barcode(code)


def _serve(status_code, body):
    """`fetch` contra un OFF de mentira: la misma llamada, sin red."""
    import httpx

    real = httpx.AsyncClient

    def client(**kwargs):
        transport = httpx.MockTransport(lambda request: httpx.Response(status_code, json=body))
        return real(transport=transport, **kwargs)

    return client


def test_a_code_off_does_not_know_answers_404_and_is_unknown_not_offline(monkeypatch):
    # OFF contesta a un código que no tiene con un 404 *y* su cuerpo de siempre
    # (status 0). Tratarlo como un fallo de red decía «sin conexión» de un
    # producto que simplemente no existe — visto el 2026-12-06 contra OFF real.
    import asyncio

    import httpx

    from app.openfoodfacts import fetch

    monkeypatch.setattr(
        httpx, "AsyncClient", _serve(404, {"status": 0, "status_verbose": "product not found"})
    )
    payload = asyncio.run(fetch("8480000999999"))
    with pytest.raises(NotFound):
        read_product("8480000999999", payload)


def test_a_server_error_is_still_unreachable(monkeypatch):
    import asyncio

    import httpx

    from app.openfoodfacts import Unreachable, fetch

    monkeypatch.setattr(httpx, "AsyncClient", _serve(503, {}))
    with pytest.raises(Unreachable):
        asyncio.run(fetch("8480000999999"))


# --- El envase: `quantity`, sólo si son gramos sin duda ------------------------------


@pytest.mark.parametrize(
    ("texto", "gramos"),
    [
        ("500 g", 500.0),
        ("125g", 125.0),
        ("500 gr", 500.0),
        ("250 gramos", 250.0),
        ("1 kg", 1000.0),
        ("0,5 kg", 500.0),
        ("1.5 kg", 1500.0),
        ("4 x 125 g", 500.0),
        ("4 × 125 g", 500.0),
        ("4x125g", 500.0),
        # El neto es lo que se compra; el escurrido viene detrás.
        ("420 g (peso neto escurrido 250 g)", 420.0),
        ("500 g ℮", 500.0),
    ],
)
def test_el_envase_en_gramos_se_lee(texto, gramos):
    from app.openfoodfacts import package_grams

    assert package_grams(texto) == gramos


@pytest.mark.parametrize(
    "texto",
    [
        # Un volumen no se pasa a gramos: haría falta una densidad.
        "1 L",
        "330 ml",
        "75 cl",
        "6 x 1 L",
        # Con gramos y mililitros a la vez no se sabe cuál manda.
        "250 ml (255 g)",
        # Lo que no es una masa, o no se entiende.
        "500 mg",
        "16 oz",
        "6 huevos",
        "1 unidad",
        "FALTA INFORMACIÓN.",
        "0 g",
        # Más que cualquier envase que se lleve a casa: ficha mal rellenada.
        "50000 kg",
        "",
        None,
    ],
)
def test_lo_que_no_son_gramos_sin_duda_se_queda_en_nada(texto):
    from app.openfoodfacts import package_grams

    assert package_grams(texto) is None


def test_la_ficha_trae_su_envase():
    assert read_product(EAN, ficha()).package_grams == 500.0


def test_una_ficha_sin_quantity_no_tiene_envase():
    payload = ficha()
    del payload["product"]["quantity"]
    assert read_product(EAN, payload).package_grams is None


# --- Formatos comerciales (#413): escurrido y unidades ----------------------------


@pytest.mark.parametrize(
    ("texto", "escurrido"),
    [
        ("420 g (peso neto escurrido 250 g)", 250.0),
        ("400 g (peso escurrido 240 g)", 240.0),
        ("400 g, escurrido: 240 g", 240.0),
        ("Peso escurrido 240 g, peso neto 400 g", 240.0),
        ("400 g (240 g escurrido)", 240.0),
        ("400 g", None),
        ("4 x 125 g", None),
        ("1 L", None),
        ("", None),
        (None, None),
    ],
)
def test_el_peso_escurrido_se_lee_cuando_lo_dice(texto, escurrido):
    from app.openfoodfacts import drained_grams

    assert drained_grams(texto) == escurrido


def test_el_neto_no_es_el_escurrido_aunque_vaya_delante():
    from app.openfoodfacts import package_grams

    assert package_grams("Peso escurrido 240 g, peso neto 400 g") == 400.0


@pytest.mark.parametrize(
    ("texto", "unidades"),
    [("4 x 125 g", 4), ("6 × 1 L", None), ("500 g", None), ("1 x 500 g", None), (None, None)],
)
def test_las_unidades_de_un_pack(texto, unidades):
    from app.openfoodfacts import package_units

    assert package_units(texto) == unidades


def test_la_ficha_trae_escurrido_y_unidades():
    read = read_product(EAN, ficha(quantity="3 x 80 g (escurrido 156 g)"))
    assert (read.package_grams, read.drained_grams, read.package_units) == (240.0, 156.0, 3)
