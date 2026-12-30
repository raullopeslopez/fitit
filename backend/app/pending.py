"""Lo que una receta lleva y Fitit no reconoce (#530).

El chat guarda la receta a la primera: un ingrediente sin alimento no lo impide.
Queda aquí, con sus gramos y sin cifras, y mientras haya alguno el total del
plato es desconocido —«—», nunca 0— y el plan no lo usa. Se resuelve corrigiendo
la receta con el alimento que era.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from .models import Dish


@dataclass
class Pending:
    """Los gramos son los del plato entero, como en `dish_ingredients`."""

    name: str
    grams: float
    estimated: bool = False
    source_text: str | None = None


def read_pending(dish: Dish) -> list[Pending]:
    return [Pending(**p) for p in json.loads(dish.pending_json)] if dish.pending_json else []


def dump_pending(pending: list[Pending]) -> str | None:
    return json.dumps([asdict(p) for p in pending], ensure_ascii=False) if pending else None


def line_estimated(dish: Dish, ingredient) -> bool:
    """Si los gramos de este ingrediente son una estimación. Un plato entero
    estimado sin decir cuáles (uno de tus sitios) lo es en todos."""
    if ingredient.estimated:
        return True
    return dish.estimated and not (
        any(i.estimated for i in dish.ingredients) or any(p.estimated for p in read_pending(dish))
    )
