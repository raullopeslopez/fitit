"""Qué producto es un alimento: el contrato de identidad (docs/identidad-producto.md).

Un alimento de `foods` es una de dos cosas:

- **genérico**: «Pollo, carne, cruda» de CIQUAL, o «Piquillos de mi madre». No
  tiene identidad comercial: ni marca ni código. Cualquier pollo crudo lo es.
- **producto**: lo que se vende con marca o con código de barras. Dos productos
  con el mismo nombre y distinta marca, variante o estado son **dos productos**,
  y nada de este módulo los junta.

La identidad son campos, no alias. Un alias (`food_aliases`) es otra forma de
**llamar** a un alimento («acelgas»); la identidad dice **cuál** es: marca,
fabricante, distribuidor, variante, estado y código. Buscar por un alias puede
traer el alimento; nunca lo convierte en otro.

Funciones puras, sin base de datos: las usan la búsqueda (`app/food_search.py`),
el escáner (`GET /foods/barcode/{ean}`) y el chat (`app/mcp_food.py`), para que
REST y MCP contesten lo mismo.
"""

from __future__ import annotations

from dataclasses import dataclass

from .ingredient_match import food_words
from .naming import fold_exercise_name

# --- El código de barras (EAN / GTIN) ------------------------------------------
# Un mismo producto llega escrito de varias formas: el EAN-13 del envase, el
# UPC-A de 12 cifras (el mismo número sin el 0 de delante) o el GTIN-14 de una
# base de datos (con un 0 más). Son el mismo código. La forma canónica es la de
# 13 cifras; las de 8 (EAN-8) se rellenan igual, porque un GTIN también es eso.

GTIN_LENGTHS = (8, 12, 13, 14)


def gtin(code: str | None) -> str | None:
    """El código en su forma canónica (13 cifras, o 14 si de verdad las usa), o
    `None` si no es un código de barras."""
    digits = (code or "").strip()
    if not digits.isdigit() or len(digits) not in GTIN_LENGTHS:
        return None
    significant = digits.lstrip("0") or "0"
    return significant.zfill(13) if len(significant) <= 13 else significant


def gtin_forms(code: str | None) -> tuple[str, ...]:
    """Todas las formas en que ese código puede estar guardado. Buscar por las
    cuatro es lo que hace que «08480000123456» encuentre el «8480000123456» que
    diste de alta, y que no se pueda dar de alta dos veces con otro relleno."""
    canonical = gtin(code)
    if canonical is None:
        return ()
    significant = canonical.lstrip("0") or "0"
    return tuple(significant.zfill(n) for n in GTIN_LENGTHS if len(significant) <= n)


# --- Marca, distribuidor y supermercado ------------------------------------------
# Hacendado no es un fabricante: es la marca de distribuidor de Mercadona, que
# encarga el producto a otro (el fabricante, que casi nunca sale en la etiqueta).
# Por eso «de Mercadona» se entiende como Hacendado al buscar y al apuntar, y un
# producto Hacendado dice que se vende en Mercadona aunque nadie lo haya escrito.
# Sólo marcas blancas de alimentación que se sabe con certeza de quién son; una
# marca que no está aquí no se atribuye a ningún súper.

WHITE_LABELS = {
    "hacendado": "Mercadona",
    "eroski": "Eroski",
    "auchan": "Alcampo",
    "alcampo": "Alcampo",
    "dia": "Dia",
    "carrefour": "Carrefour",
    "milbona": "Lidl",
}

# La cadena dicha, por sus marcas blancas: «de Mercadona» es Hacendado.
CHAIN_BRANDS: dict[str, tuple[str, ...]] = {}
for _brand, _chain in WHITE_LABELS.items():
    CHAIN_BRANDS.setdefault(fold_exercise_name(_chain), ())
    CHAIN_BRANDS[fold_exercise_name(_chain)] += (_brand,)


# Cada cadena, por su nombre plegado: con él se reconoce la que alguien escribe.
CHAINS = {fold_exercise_name(chain): chain for chain in (*WHITE_LABELS.values(), "Aldi", "Consum")}


def brand_terms(brand: str) -> tuple[str, ...]:
    """Lo que hay que buscar en `brand_folded` para una marca o cadena dicha.

    Lo dicho va siempre, y una cadena añade sus marcas blancas: «Lidl» es Milbona,
    pero también la leche que diste de alta con «Lidl» escrito en la marca."""
    folded = fold_exercise_name(brand)
    return tuple(dict.fromkeys((folded, *CHAIN_BRANDS.get(folded, ()))))


def retailer_of(food) -> tuple[str | None, str | None]:
    """(supermercado, de dónde se sabe): lo escrito en el alimento
    (`'declared'`), lo que dice su marca blanca (`'brand'`), o `(None, None)`."""
    if getattr(food, "retailer", None):
        return food.retailer, "declared"
    chain = WHITE_LABELS.get(getattr(food, "brand_folded", None) or "")
    return (chain, "brand") if chain else (None, None)


def chain_of(food) -> str | None:
    """La cadena donde se compra, si el producto lo dice: por `retailer_of`, o
    porque la cadena está escrita como marca («Mercadona»)."""
    return retailer_of(food)[0] or CHAINS.get(getattr(food, "brand_folded", None) or "")


# --- Estado: crudo, cocinado o fiambre -------------------------------------------
# Pollo fresco troceado y fiambre de pollo comparten palabras y no se parecen en
# nada: uno se cocina, el otro es charcutería lista para comer, con sal y fécula.
# El estado se guarda cuando alguien lo dice (`foods.state`); si no, se deduce de
# lo que el alimento ya sabe de sí mismo —el grupo de CIQUAL y las palabras del
# nombre y sus alias— y se dice que es deducido. Sin pistas es `None`:
# desconocido, nunca «crudo».

RAW, COOKED, COLD_CUT = "raw", "cooked", "cold_cut"
STATES = (RAW, COOKED, COLD_CUT)

# Derivados cárnicos de CIQUAL (jamón cocido, fiambres, embutidos): el mismo
# subgrupo que manda a «Charcutería» en la lista de la compra.
_CHARCUTERIA_CIQUAL = "0404"

# Plegadas y en singular, como las devuelve `food_words`.
_COLD_CUT_WORDS = frozenset(
    {
        "fiambre",
        "loncha",
        "loncheado",
        "loncheada",
        "embutido",
        "charcuteria",
        "jamon",
        "york",
        "chopped",
        "mortadela",
        "salami",
        "chorizo",
        "salchichon",
        "fuet",
        "cecina",
        "embuchado",
    }
)
_COOKED_WORDS = frozenset(
    {
        "cocido",
        "cocida",
        "cocinado",
        "cocinada",
        "asado",
        "asada",
        "plancha",
        "frito",
        "frita",
        "hervido",
        "hervida",
        "horneado",
        "horneada",
        "guisado",
        "guisada",
        "estofado",
        "estofada",
    }
)
_RAW_WORDS = frozenset({"crudo", "cruda"})
# Lo que alguien dice al pedir y no está en los nombres: «pollo fresco» es crudo.
_RAW_REQUEST_WORDS = _RAW_WORDS | {"fresco", "fresca"}


def _state_of_words(words: set[str], raw_words: frozenset[str]) -> str | None:
    if words & _COLD_CUT_WORDS:
        return COLD_CUT
    if words & _COOKED_WORDS:
        return COOKED
    if words & raw_words:
        return RAW
    return None


def requested_state(text: str | None) -> str | None:
    """El estado que pide quien habla: «fiambre de pollo», «pollo crudo» o
    ninguno («pollo troceado» no dice estado: troceado describe)."""
    return _state_of_words(set(food_words(text or "")), _RAW_REQUEST_WORDS)


def state_of(food) -> tuple[str | None, str | None]:
    """(estado, de dónde se sabe): `'declared'` si está escrito en el alimento,
    `'inferred'` si se deduce de su grupo o de su nombre, `(None, None)` si no
    hay pistas."""
    declared = getattr(food, "state", None)
    if declared:
        return declared, "declared"
    if (getattr(food, "subgroup_code", None) or "").startswith(_CHARCUTERIA_CIQUAL):
        return COLD_CUT, "inferred"
    words = set(food_words(food.name))
    # Los alias sólo si ya están cargados: leerlos aquí sería una consulta por
    # alimento, y desde código asíncrono, un error.
    for alias in food.__dict__.get("aliases") or ():
        words |= set(food_words(getattr(alias, "alias", alias)))
    found = _state_of_words(words, _RAW_WORDS)
    return (found, "inferred") if found else (None, None)


def may_stand_for(requested: str | None, food) -> bool:
    """¿Puede este alimento elegirse **solo** para lo que se pidió?

    Un fiambre sólo vale si se pidió fiambre: «pollo» o «pechuga de pollo» nunca
    se resuelven solos como fiambre, aunque sea el único de tu súper. Y lo
    crudo y lo cocinado no se cambian entre sí cuando se dijo cuál. Esto no
    quita candidatos: decide si se puede elegir sin preguntar.
    """
    state, _ = state_of(food)
    if state == COLD_CUT or requested == COLD_CUT:
        return state == requested
    if requested is not None and state is not None:
        return state == requested
    return True


# --- La ficha de identidad, como la ven la app y el chat -------------------------


@dataclass(frozen=True)
class Identity:
    kind: str  # 'generic' | 'product'
    brand: str | None
    manufacturer: str | None
    retailer: str | None
    retailer_source: str | None  # 'declared' | 'brand' | None
    variant: str | None
    state: str | None
    state_source: str | None  # 'declared' | 'inferred' | None
    barcode: str | None
    gtin: str | None


def identity_of(food) -> Identity:
    retailer, retailer_source = retailer_of(food)
    state, state_source = state_of(food)
    barcode = getattr(food, "barcode", None)
    commercial = any(
        (food.brand, barcode, getattr(food, "manufacturer", None), getattr(food, "retailer", None))
    )
    return Identity(
        kind="product" if commercial else "generic",
        brand=food.brand,
        manufacturer=getattr(food, "manufacturer", None),
        retailer=retailer,
        retailer_source=retailer_source,
        variant=getattr(food, "variant", None),
        state=state,
        state_source=state_source,
        barcode=barcode,
        gtin=gtin(barcode),
    )


def identity_key(food) -> tuple:
    """Lo que dice **qué** producto es: nombre, marca, variante y estado,
    plegados. Dos filas con distinta clave son dos productos."""
    return (
        food.name_folded,
        food.brand_folded or None,
        _fold_or_none(getattr(food, "variant", None)),
        state_of(food)[0],
    )


def same_identity(a, b) -> bool:
    """¿Dicen lo mismo de **qué** producto son? Nombre, marca, variante y estado.

    Es la condición necesaria para tratar dos filas como el mismo producto
    (quitar repetidos al buscar, negarse a dar de alta otro igual). Las cifras
    se comparan aparte, donde haga falta.
    """
    return identity_key(a) == identity_key(b)


def _fold_or_none(value: str | None) -> str | None:
    return fold_exercise_name(value) if value else None
