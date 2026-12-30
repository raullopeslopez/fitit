"""Un plato dictado al chat, o repetido por su nombre (#504).

`log_food` y `preview_food` aceptan un `dish`. Tres formas:

- **Dictado** — `{name}` con sus ingredientes en `items`: se apuntan como
  siempre, y las tomas quedan juntas en el diario bajo ese nombre (el mismo
  grupo que deja `POST /dishes/{id}/log`, #503).
- **Por su nombre** — `{name}` sin `items`: tu **última vez** con ese nombre
  plegado (`fold_exercise_name`, sin FTS5), con los gramos que quedaron en el
  diario. Si nunca lo apuntaste, un plato de Tus platos con ese nombre. Lo de
  tu última vez gana a la receta guardada: es lo que de verdad cocinas.
- **Guardado** — `{dish_id, servings}`: un plato de Tus platos.

Aquí sólo se decide **qué** se apunta: alimentos y gramos. El pesado y las
cifras son los de cualquier toma (`mcp_food._resolve`), calculadas al apuntar.
Nada lee las cifras congeladas de la última vez: se repiten sus gramos.

Los platos dictados se quedan en el historial (en las tomas): no entran en Tus
platos ni en `foods`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .models import Dish, LogEntry
from .naming import fold_exercise_name
from .pending import line_estimated, read_pending
from .quantity import is_estimated

# Cuántas tomas agrupadas mirar hacia atrás para encontrar la última vez. Son
# los platos de unos meses; el nombre se pliega en Python, como los ejercicios.
_LOOKBACK = 2000
_MAX_CANDIDATES = 5


class DishIn(BaseModel):
    """El plato al que pertenecen los `items`, o el que se repite sin ellos."""

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=80,
        description='The dish as the user calls it ("lentejas con chorizo"). With items: '
        "they are its ingredients, logged together under this name. Without items: Fitit "
        "brings back the user's last time with this name (or their saved dish of that name).",
    )
    dish_id: int | None = Field(
        default=None,
        description="A saved dish (Tus platos), from save_dish. Without items.",
    )
    servings: float | None = Field(
        default=None,
        gt=0,
        le=20,
        description='Servings eaten ("medio plato de lentejas": 0.5). Default: 1 for a '
        "dictated or saved dish, the same as last time when repeating it by name.",
    )

    @model_validator(mode="after")
    def _name_or_id(self) -> DishIn:
        if self.name is None and self.dish_id is None:
            raise ValueError("give the dish's name, or a saved dish's dish_id")
        return self


class DishOut(BaseModel):
    """El plato tal como se apuntaría (o se apuntó): una línea con su total.
    `source`: "dictated" (con sus ingredientes), "last_time" (tu última vez con
    ese nombre, del día `from_day`) o "saved" (Tus platos). `kcal` null es que
    algún ingrediente no tiene kcal: desconocido, nunca cero."""

    name: str
    servings: float
    source: Literal["dictated", "last_time", "saved"]
    from_day: date | None = None
    dish_id: int | None = None
    # Sólo al apuntar: el grupo del diario, el mismo en todas sus tomas.
    group_id: str | None = None
    kcal: float | None = None
    protein: float | None = None


class DishCandidate(BaseModel):
    name: str
    # El último día que lo apuntaste; null si sólo está en Tus platos.
    last_day: date | None = None
    dish_id: int | None = None


class DishUnresolved(BaseModel):
    """El nombre no dice un plato tuyo: "not_found" (apúntalo como alimentos,
    o dictando sus ingredientes) o "ambiguous" (pregunta cuál de `candidates`)."""

    text: str
    status: Literal["not_found", "ambiguous"]
    candidates: list[DishCandidate] = []


@dataclass
class Ingredient:
    """Lo que se apuntaría de un ingrediente: alimento y gramos."""

    food_id: int
    grams: float
    estimated: bool


@dataclass
class DishPlan:
    """Qué plato se apunta y, si no venía dictado, con qué ingredientes."""

    out: DishOut
    ingredients: list[Ingredient] | None  # None: los `items` dictados


def _words(text: str) -> set[str]:
    return set(fold_exercise_name(text).split())


async def plan_dish(
    session: AsyncSession, user_id: int, dish: DishIn, has_items: bool
) -> DishPlan | DishUnresolved:
    if has_items:
        if dish.dish_id is not None:
            raise ValueError(
                "a saved dish brings its own ingredients: give items only with a dish name"
            )
        return DishPlan(
            out=DishOut(name=dish.name, servings=dish.servings or 1, source="dictated"),
            ingredients=None,
        )
    if dish.dish_id is not None:
        saved = await _saved(session, user_id, Dish.id == dish.dish_id)
        if not saved:
            return DishUnresolved(text=dish.name or str(dish.dish_id), status="not_found")
        return _from_saved(saved[0], dish.servings)

    groups = await _groups(session, user_id)
    saved = await _saved(session, user_id)
    key = fold_exercise_name(dish.name)
    last = next((g for g in groups if fold_exercise_name(g[0].group_name) == key), None)
    if last is not None:
        return _from_last_time(last, dish.servings)
    named = next((d for d in saved if d.name_folded == key), None)
    if named is not None:
        return _from_saved(named, dish.servings)
    return _alike(dish.name, groups, saved)


def _alike(name: str, groups: list[list[LogEntry]], saved: list[Dish]) -> DishUnresolved:
    """Ni la última vez ni Tus platos con ese nombre: lo que se le parece, para
    preguntar. Nunca se elige uno, aunque sólo uno se parezca: «lentejas» no es
    «lentejas con chorizo»."""
    wanted = _words(name)
    found = [
        (
            fold_exercise_name(g[0].group_name),
            DishCandidate(name=g[0].group_name, last_day=g[0].log_date),
        )
        for g in groups
    ] + [(d.name_folded, DishCandidate(name=d.name, dish_id=d.id)) for d in saved]
    candidates: list[DishCandidate] = []
    seen: set[str] = set()
    for folded, candidate in found:
        if folded not in seen and wanted <= set(folded.split()):
            seen.add(folded)
            candidates.append(candidate)
    if not candidates:
        return DishUnresolved(text=name, status="not_found")
    return DishUnresolved(text=name, status="ambiguous", candidates=candidates[:_MAX_CANDIDATES])


async def _groups(session: AsyncSession, user_id: int) -> list[list[LogEntry]]:
    """Tus platos apuntados, del más reciente al más antiguo: las tomas de cada uno."""
    rows = await session.scalars(
        select(LogEntry)
        .where(LogEntry.user_id == user_id, LogEntry.group_id.is_not(None))
        .order_by(LogEntry.logged_at.desc(), LogEntry.id)
        .limit(_LOOKBACK)
    )
    by_group: dict[str, list[LogEntry]] = {}
    for entry in rows:
        by_group.setdefault(entry.group_id, []).append(entry)
    return [sorted(entries, key=lambda e: e.id) for entries in by_group.values()]


async def _saved(session: AsyncSession, user_id: int, *where) -> list[Dish]:
    rows = await session.scalars(
        select(Dish)
        .options(selectinload(Dish.ingredients))
        .where(Dish.user_id == user_id, *where)
        .order_by(Dish.id)
    )
    return list(rows)


def _from_last_time(entries: list[LogEntry], servings: float | None) -> DishPlan:
    _refuse_unresolved(
        entries[0].group_name, [e.food_name_snapshot for e in entries if e.food_id is None]
    )
    before = entries[0].group_servings
    # Sin raciones guardadas (lo de Tus platos de antes de #503) no hay de qué
    # escalar: se repite tal cual, como una ración.
    factor = servings / before if servings and before else 1
    return DishPlan(
        out=DishOut(
            name=entries[0].group_name,
            servings=servings or before or 1,
            source="last_time",
            from_day=entries[0].log_date,
        ),
        ingredients=[
            Ingredient(
                food_id=e.food_id, grams=round(e.grams * factor, 2), estimated=is_estimated(e)
            )
            for e in entries
            if e.food_id is not None and e.grams
        ],
    )


def _refuse_unresolved(name: str, missing: list[str]) -> None:
    """Un plato se apunta entero: sin una de sus partes sumaría de menos."""
    if missing:
        listed = ", ".join(f'"{m}"' for m in missing)
        raise ValueError(
            f'"{name}" has ingredients Fitit does not recognise ({listed}): resolve them with '
            "save_dish and its dish_id (search_foods, or create_food), then log it"
        )


def _from_saved(dish: Dish, servings: float | None) -> DishPlan:
    _refuse_unresolved(dish.name, [p.name for p in read_pending(dish)])
    servings = servings or 1
    factor = servings / dish.servings
    return DishPlan(
        out=DishOut(name=dish.name, servings=servings, source="saved", dish_id=dish.id),
        ingredients=[
            Ingredient(
                food_id=i.food_id,
                grams=round(i.grams * factor, 2),
                estimated=line_estimated(dish, i),
            )
            for i in dish.ingredients
        ],
    )
