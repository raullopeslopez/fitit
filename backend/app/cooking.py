"""Cocina: grasa añadida, volumen y crudo/cocinado (#414, docs/cocina.md).

El agente interpreta la técnica y los ingredientes («lo hice a la plancha con
seis pulsaciones de aceite, para dos»); Fitit calcula y valida. Esto es lo que
valida, igual para REST (`POST /food-log`) que para el MCP (`preview_food`,
`log_food`). La aritmética no vive aquí: `nutrition.gramos_de_volumen` y
`nutrition.gramos_repartidos`.

Lo que Fitit sabe del **perfil** de un alimento —si sus cifras son de crudo o de
cocinado, si ya traen la grasa de freírlo— sale hoy sólo de lo que dice su
nombre («…, cruda», «Patatas fritas»). Es el punto donde enchufa #409: cuando el
producto tenga su estado de preparación, `profile_state` y `fat_in_profile` lo
leen de ahí y lo del nombre queda de respaldo. Lo que el nombre no dice no se
adivina: `None` es «no se sabe», nunca «crudo» ni «sin grasa».

Nada de factores de cocción ni de absorción: un filete pesado cocinado no se
convierte a crudo con una merma inventada, y el aceite de la sartén no se da por
absorbido entero ni en un porcentaje sin fuente.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from .naming import fold_exercise_name
from .nutrition import DENSIDAD_ACEITE, Densidad

RAW = "raw"
COOKED = "cooked"
WeightBasis = Literal["raw", "cooked"]
WEIGHT_BASES = (RAW, COOKED)

# Qué es la grasa declarada para otras líneas (`fat_for`):
# - `cooking`: la que se echó en la sartén o la bandeja para cocinarlas. No se
#   sabe cuánta se quedó en el recipiente: se apunta lo declarado como estimación.
# - `eaten`: toda acabó en el plato (aliño, spray sobre la comida).
# - `extra`: encima de la que ya trae el perfil de un frito. Lo único que suma.
FatScope = Literal["cooking", "eaten", "extra"]
FAT_SCOPES = ("cooking", "eaten", "extra")

_RAW_WORDS = frozenset({"crudo", "cruda", "crudos", "crudas"})
_FRIED_WORDS = frozenset({"frito", "frita", "fritos", "fritas", "fritura"})
_COOKED_WORDS = _FRIED_WORDS | frozenset(
    {
        "cocido", "cocida", "cocidos", "cocidas",
        "cocinado", "cocinada", "cocinados", "cocinadas",
        "hervido", "hervida", "hervidos", "hervidas",
        "asado", "asada", "asados", "asadas",
        "horneado", "horneada", "horneados", "horneadas",
        "guisado", "guisada", "guisados", "guisadas",
        "estofado", "estofada", "estofados", "estofadas",
        "plancha", "vapor",
    }
)  # fmt: skip

# Un aceite de cocinar: el nombre empieza por «aceite» y su grasa, si se sabe,
# es la de un aceite. «Atún en aceite» o «aceitunas» no lo son.
_OIL_MIN_FAT_100G = 90


def _words(name: str) -> list[str]:
    return re.findall(r"[a-z]+", fold_exercise_name(name))


def profile_state(food) -> str | None:
    """Si las cifras del alimento son de crudo (`raw`) o de cocinado (`cooked`).

    Manda el estado escrito del producto (#409, `foods.state`); un fiambre no
    es ni lo uno ni lo otro a efectos de pesarlo. Sin él, lo que diga el nombre."""
    declared = getattr(food, "state", None)
    if declared in (RAW, COOKED):
        return declared
    if declared is not None:
        return None
    words = set(_words(food.name))
    raw, cooked = bool(words & _RAW_WORDS), bool(words & _COOKED_WORDS)
    if raw == cooked:
        return None
    return RAW if raw else COOKED


def fat_in_profile(food) -> bool | None:
    """`True` si las cifras ya traen la grasa de freírlo; si no, no se sabe.

    #409: aquí se lee del producto cuando lo diga."""
    return True if set(_words(food.name)) & _FRIED_WORDS else None


def density_of(food) -> Densidad | None:
    """La densidad documentada del alimento, o `None`: sólo los aceites la tienen."""
    words = _words(food.name)
    if not words or words[0] != "aceite":
        return None
    if food.fat_100g is not None and food.fat_100g < _OIL_MIN_FAT_100G:
        return None
    return DENSIDAD_ACEITE


def basis_check(weighed: str | None, food) -> Literal["match", "mismatch", "pending"] | None:
    """¿Los gramos se pesaron como están las cifras del alimento?

    `mismatch`: no, y no se apunta (convertir pediría un factor de cocción).
    `pending`: sólo se sabe uno de los dos lados; se apunta, y queda dicho.
    `None`: no se sabe ninguno y no hay nada que decir (un yogur)."""
    state = profile_state(food)
    if weighed is None and state is None:
        return None
    if weighed is None or state is None:
        return "pending"
    return "match" if weighed == state else "mismatch"


def basis_hint(weighed: str, food) -> str:
    said = "cooked" if weighed == COOKED else "raw"
    other = "raw" if weighed == COOKED else "cooked"
    return (
        f'the grams were weighed {said} but the figures of "{food.name}" are per 100 g {other}. '
        f"Fitit does not convert with cooking factors: log a {said} food, or give the {other} grams"
    )


def basis_note(weighed: str | None, food) -> str:
    if weighed is None:
        return (
            f'the figures of "{food.name}" are per 100 g {profile_state(food)}: say whether the '
            "grams were weighed raw or cooked (`weighed`)"
        )
    return (
        f'Fitit does not know whether the figures of "{food.name}" are raw or cooked: '
        f"the {weighed} grams are logged as given"
    )


class FatRefused(ValueError):
    """La grasa declarada se contaría dos veces."""


@dataclass(frozen=True)
class AddedFat:
    """Para qué líneas es la grasa declarada y qué alcance tiene. `estimated`: lo
    que se come de ella es una estimación (la de la sartén)."""

    scope: str
    for_foods: list[str] = field(default_factory=list)
    note: str = ""
    estimated: bool = False


def _names(foods) -> str:
    return ", ".join(f'"{f.name}"' for f in foods)


def check_added_fat(scope: str, targets) -> AddedFat:
    """Valida la grasa declarada para `targets` con su alcance.

    Un frito cuyo perfil ya trae la grasa no admite aceite de cocinarlo: se
    contaría dos veces. Sólo `extra` suma, y la respuesta lo dice."""
    fried = [t for t in targets if fat_in_profile(t)]
    if fried and scope != "extra":
        raise FatRefused(
            f"the figures of {_names(fried)} already include the frying fat: logging this fat "
            "would count it twice. Leave it out, or, if the user added fat on top of that, "
            'pass fat_scope "extra"'
        )
    names = [t.name for t in targets]
    unknown = [t for t in targets if fat_in_profile(t) is None]
    if scope == "extra":
        note = (
            f"extra fat on top of the frying fat already in the figures of {_names(fried)}: "
            "only this extra is added"
            if fried
            else f"extra fat added to {_names(targets)}"
        )
        return AddedFat(scope, names, note)
    if scope == "eaten":
        note = f"fat added to {_names(targets)} and eaten whole"
        estimated = False
    else:
        note = (
            f"fat used to cook {_names(targets)}, logged as an estimate: Fitit does not assume "
            "all of it was absorbed, nor apply an absorption factor. If the user knows what "
            "stayed in the pan, log only what was eaten"
        )
        estimated = True
    if unknown:
        note += f". Fitit does not know whether the figures of {_names(unknown)} include cooking fat"
    return AddedFat(scope, names, note, estimated)


# --- «Comer fuera» (2026-12-08) ---------------------------------------------------
#
# El modelo interpreta lo que comiste fuera en líneas; Fitit no le deja sumar
# aceite a un frito, que ya trae en sus cifras la grasa de freírlo. Como no se
# sabe para qué línea puso el modelo el aceite, sólo se quita si no queda nada
# en la comida que pudiera llevarlo aparte: algo a la plancha, salteado, asado o
# al horno, una ensalada o un aliño, una tostada.
_OIL_TAKERS = frozenset(
    {
        "plancha", "salteado", "salteada", "salteados", "salteadas",
        "asado", "asada", "asados", "asadas",
        "horneado", "horneada", "horneados", "horneadas", "horno",
        "ensalada", "ensaladas", "alino", "alinado", "alinada", "alinados", "alinadas",
        "tostada", "tostadas",
    }
)  # fmt: skip


def _is_oil_line(text: str, food) -> bool:
    if food is not None:
        return density_of(food) is not None
    return "aceite" in _words(text)


def _is_fried_line(text: str, food) -> bool:
    if food is not None and fat_in_profile(food):
        return True
    return bool(set(_words(text)) & _FRIED_WORDS)


def fat_left_out(lines) -> list[int]:
    """Las posiciones de las líneas de aceite que sobran en una comida de fuera.

    `lines`: pares (texto de la línea, alimento con el que casó o `None`). Si
    hay algo frito y nada más que pudiera llevar aceite aparte, el aceite se
    contaría dos veces: se quita. Una salsa (mayonesa, alioli) no es aceite de
    cocinar y se queda."""
    oil = [i for i, (text, food) in enumerate(lines) if _is_oil_line(text, food)]
    rest = [(text, food) for i, (text, food) in enumerate(lines) if i not in oil]
    if not oil or not any(_is_fried_line(text, food) for text, food in rest):
        return []
    if any(set(_words(text)) & _OIL_TAKERS for text, _ in rest):
        return []
    return oil
