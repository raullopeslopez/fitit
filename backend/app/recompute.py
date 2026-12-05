"""Volver a aplicar un alimento corregido a lo ya registrado con él.

La única excepción a que `log_entries` congela, y sólo tiene dos llamadores, los
dos explícitos (CLAUDE.md, «`log_entries` congela»):

- `POST /food-log/recompute`: **un** día, cuando alguien lo pide desde la hoja
  de «Corregir».
- `PATCH /foods/{id}` de un alimento **provisional** (lo dio de alta un chat y
  nadie lo ha revisado): todas sus entradas. Sus cifras nunca fueron ciertas
  ningún día —es el caso «mal tecleado», no «cambió»—, así que corregirlo
  arregla todo lo apuntado con ellas. Revisado una vez, vuelve a congelar.

Módulo aparte para que `foods.py` y `food_log.py` lo compartan sin importarse.
La aritmética sigue en `nutrition.py`; aquí sólo se decide a qué se aplica.
"""

from .models import Food, LogEntry
from .nutrition import calcular_nutrientes, dump_nutrients
from .refuse import nutrientes_de_lo_pesado


def rehacer_entradas(food: Food, entries: list[LogEntry]) -> int:
    """Rehace cada entrada con el alimento tal como está ahora. Devuelve cuántas."""
    for entry in entries:
        computed, edible = _rehacer(food, entry)
        entry.edible_grams = edible
        entry.nutrients_json = dump_nutrients(computed.pop("nutrients"))
        for field, value in computed.items():
            setattr(entry, field, value)
        # El nombre viaja con las cifras: si corregiste la errata del nombre, la
        # fila del diario tiene que dejar de enseñarla también.
        entry.food_name_snapshot = food.name
    return len(entries)


def _rehacer(food: Food, entry: LogEntry) -> tuple[dict, float | None]:
    """Vuelve a leer el alimento para una entrada, pesada como se pesó.

    Una entrada pesada con hueso se rehace con el hueso que el alimento dice
    **ahora** — corregirlo es justo para lo que existe `recompute`. Si ahora
    nadie sabe a qué se refieren sus kcal, se queda con los comestibles que ya
    tenía: rehacer no puede convertir una cifra en un error.
    """
    with_bone = entry.edible_grams is not None
    try:
        return nutrientes_de_lo_pesado(food, entry.grams, with_bone)
    except ValueError:
        return calcular_nutrientes(food, entry.edible_grams), entry.edible_grams
