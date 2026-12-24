"""Alternativas para el chat: candidatos ordenados con una cantidad que se cuenta (#423).

Lo que `discover_foods` (MCP) y `POST /foods/discover/alternatives` devuelven,
el mismo servicio para los dos. Sobre los candidatos de `food_discovery` (ya
filtrados y ordenados), cada uno con:

- su **cantidad práctica** (`discovery_amounts`), o ninguna si no se sabe;
- las **macros de esa cantidad**, calculadas por `nutrition.macros_de`: el chat
  no hace cuentas;
- un `preview_item` listo para `preview_food`, que es quien da las cifras
  definitivas antes de registrar.

Forma **compacta**: el chat paga cada byte. Seis por defecto, de las que el chat
compone hasta tres alternativas. Nada aquí escribe, ni llama a la web ni a un
modelo.

Límites **por cantidad** (`per_amount`: «≤ 250 kcal, ≥ 15 g de proteína»): se
aplican antes de cortar y con las cifras de Fitit. Sin cantidad o sin la cifra,
no pasan: se cuentan en `excluded_unknown` («amount» o el nutriente).
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import discovery_metrics as metrics
from . import discovery_ranking as ranking
from .discovery_prefs import Preferences, from_notes
from .discovery_amounts import Amount, practical_amounts
from .food_discovery import (
    MAX_BATCH,
    MAX_K,
    Mode,
    CandidateOut,
    DiscoverIn,
    Nutrient,
    Range,
    _cut_reasons,
    _pool,
)
from .models import User
from .nutrition import food_log_date, macros_de

DEFAULT_ALTERNATIVES = 6

# Una línea por pregunta, sólo con recuentos: la única huella de una lectura que
# no escribe nada. Sin nombres ni texto del usuario. Es lo que #426 cuenta en los
# logs para medir cuántas preguntas se resuelven dentro.
AMOUNT_WINDOW = 30  # candidatas que se miran sin límites por cantidad

log = logging.getLogger(
    __name__
)  # bajo «app»: el único árbol que llega a Render (main._configure_logging)

# Salir de Fitit (#424). Lo decide Fitit, lo hace el chat: el backend no busca en
# la web. Con menos de `ENOUGH_INTERNAL` alternativas (o menos de las pedidas, si
# se pidieron menos) dentro, el chat puede buscar fuera, con este presupuesto por
# recomendación. Es un objetivo del agente, no un control: Fitit no ve las
# búsquedas de un cliente externo (docs/descubrimiento.md §11).
ENOUGH_INTERNAL = 3
MAX_EXTERNAL_SEARCHES = 2
MAX_EXTERNAL_PRODUCTS = 3
MACROS = ("kcal", "protein", "fat", "carbs")


class AlternativesIn(DiscoverIn):
    """Una pregunta del chat: la de los candidatos, más límites por cantidad."""

    # Sin modo, el que el usuario eligió en sus notas, y si no eligió, híbrido (#425).
    mode: Mode | None = None
    per_amount: dict[Nutrient, Range] = Field(default_factory=dict)
    k: int = Field(default=DEFAULT_ALTERNATIVES, ge=1, le=MAX_K)
    # «never»: el usuario no quiere que se busque fuera; «requested»: lo pidió;
    # «if_needed»: sólo si dentro no hay bastante.
    external: Literal["never", "if_needed", "requested"] = "if_needed"


class AlternativesBatchIn(BaseModel):
    queries: list[AlternativesIn] = Field(min_length=1, max_length=MAX_BATCH)

    @model_validator(mode="after")
    def _one_limit(self):
        total = sum(q.k for q in self.queries)
        if total > MAX_K:
            raise ValueError(f"the batch asks for {total} alternatives; at most {MAX_K} in all")
        return self


class AmountOut(BaseModel):
    measure: str | None
    count: float | None
    grams: float
    source: Literal["usual", "package", "portion"]


class Macros(BaseModel):
    kcal: float | None
    protein: float | None
    fat: float | None
    carbs: float | None


class PreviewItem(BaseModel):
    food_id: int
    grams: float


class AlternativeOut(BaseModel):
    food_id: int
    name: str
    brand: str | None
    amount: AmountOut | None
    nutrients: Macros | None  # de `amount`, por Fitit
    per_100g: Macros
    provenance: str
    novelty: str
    availability: str
    restriction_check: str | None
    reasons: list[str]
    uncertainty: list[str]
    preview_item: PreviewItem | None


class ExternalSearchOut(BaseModel):
    """Si el chat puede buscar fuera de Fitit para esta pregunta, por qué, y con
    qué presupuesto. Sin permiso, el presupuesto es `null`."""

    allowed: bool
    reason: Literal[
        "habitual_mode", "not_permitted", "requested", "few_internal_candidates", "enough_internal"
    ]
    max_searches: int | None = None
    max_products: int | None = None


def external_search(q: "AlternativesIn", found: int) -> ExternalSearchOut:
    if q.mode == "habitual":
        # Lo habitual es lo que ya comes: fuera no hay nada tuyo.
        return ExternalSearchOut(allowed=False, reason="habitual_mode")
    if q.external == "never":
        return ExternalSearchOut(allowed=False, reason="not_permitted")
    if q.external == "requested":
        reason = "requested"
    elif found < min(ENOUGH_INTERNAL, q.k):
        reason = "few_internal_candidates"
    else:
        return ExternalSearchOut(allowed=False, reason="enough_internal")
    return ExternalSearchOut(
        allowed=True,
        reason=reason,
        max_searches=MAX_EXTERNAL_SEARCHES,
        max_products=MAX_EXTERNAL_PRODUCTS,
    )


class AlternativesResult(BaseModel):
    alternatives: list[AlternativeOut]
    passed_filters: int
    excluded_unknown: dict[str, int]
    reasons: list[str]
    external_search: ExternalSearchOut
    # El modo con que se contestó y de dónde salió; y lo que sus notas apartaron,
    # para que el chat pueda decir por qué no aparece (#425).
    mode: Mode
    mode_from: Literal["request", "notes", "default"]
    excluded_by_notes: list[str]


class AlternativesOut(BaseModel):
    ranking: str = ranking.VERSION
    results: list[AlternativesResult]


def _macros(values: dict) -> Macros:
    return Macros(**{m: values.get(m) for m in MACROS})


def _alternative(c: CandidateOut, food, amount: Amount | None) -> AlternativeOut:
    uncertainty = [u for u in c.uncertainty if u != "fiber_unknown"]
    nutrients = None
    if amount is None:
        uncertainty.append("amount_unknown")
    elif amount.with_bone:
        # Pesado con hueso: cuánto es comestible lo decide `preview_food`, que
        # sabe de huesos; aquí no hay un número honesto.
        uncertainty.append("weighed_with_bone")
    else:
        nutrients = _macros(macros_de(food, amount.grams))
    return AlternativeOut(
        food_id=c.food_id,
        name=c.name,
        brand=c.brand,
        amount=AmountOut(
            measure=amount.measure, count=amount.count, grams=amount.grams, source=amount.source
        )
        if amount
        else None,
        nutrients=nutrients,
        per_100g=_macros(c.per_100g.model_dump()),
        provenance=c.provenance,
        novelty=c.novelty,
        availability=c.availability,
        restriction_check=c.restriction_check,
        reasons=c.reasons,
        uncertainty=uncertainty,
        preview_item=PreviewItem(food_id=c.food_id, grams=amount.grams) if amount else None,
    )


def _passes(alt: AlternativeOut, limits: dict[str, Range], unknown: dict[str, int]) -> bool:
    if not limits:
        return True
    if alt.nutrients is None:
        unknown["amount"] = unknown.get("amount", 0) + 1
        return False
    for name, rng in limits.items():
        value = getattr(alt.nutrients, name, None) if name in MACROS else None
        if value is None:
            unknown[name] = unknown.get(name, 0) + 1
            return False
        if (rng.min is not None and value < rng.min) or (rng.max is not None and value > rng.max):
            return False
    return True


def _with_preferences(q: AlternativesIn, prefs: Preferences) -> tuple[AlternativesIn, str]:
    """La pregunta manda sobre las notas en el modo; en lo que no quiere que se
    le sugiera, las notas sólo suman: nunca quitan una exclusión de la pregunta."""
    if q.mode is not None:
        mode, origin = q.mode, "request"
    elif prefs.mode is not None:
        mode, origin = prefs.mode, "notes"
    else:
        mode, origin = "hibrido", "default"
    return q.model_copy(update={"mode": mode, "exclude": [*q.exclude, *prefs.avoid]}), origin


async def _preferences(session: AsyncSession, user_id: int) -> Preferences:
    notes = await session.scalar(select(User.profile_notes).where(User.id == user_id))
    return from_notes(notes)


async def alternatives_for(
    session: AsyncSession,
    user_id: int,
    q: AlternativesIn,
    *,
    today: date,
    prefs: Preferences | None = None,
) -> AlternativesResult:
    prefs = prefs if prefs is not None else await _preferences(session, user_id)
    q, mode_from = _with_preferences(q, prefs)
    pool = await _pool(
        session,
        user_id,
        q,
        today,
        countable_first=bool(q.per_amount) or q.meal_slot == "snack",
    )
    # Con límites por cantidad hay que mirarlas todas antes de cortar, o se
    # cortaría antes de filtrar. Sin ellos, una ventana más ancha que k: lo que se
    # puede contar va antes que lo que no tiene cantidad (#426), y para subir algo
    # contable hay que haberlo mirado.
    considered = pool.candidates if q.per_amount else pool.candidates[: max(q.k * 3, AMOUNT_WINDOW)]
    foods = [pool.foods[c.food_id] for c in considered]
    amounts = await practical_amounts(session, user_id, foods, meal_slot=q.meal_slot, today=today)
    unknown = dict(pool.excluded_unknown)
    passing = [
        alt
        for c in considered
        if _passes(
            alt := _alternative(c, pool.foods[c.food_id], amounts.get(c.food_id)),
            q.per_amount,
            unknown,
        )
    ]
    # Orden estable: dentro de cada grupo manda el ranking. Sin cantidad no se
    # quita: sigue ahí, con su incertidumbre, si no hay otra cosa.
    passing.sort(key=lambda a: a.amount is None)
    if q.mode == "hibrido":
        passing = ranking.mix_top(passing, lambda a: a.novelty == "known")
    out = passing[: q.k]
    result = AlternativesResult(
        alternatives=out,
        passed_filters=pool.passed,
        excluded_unknown=unknown,
        reasons=_cut_reasons(pool.reasons, len(out), q.k),
        external_search=external_search(q, len(out)),
        mode=q.mode,
        mode_from=mode_from,
        excluded_by_notes=prefs.avoid,
    )
    metrics.note(
        mode=q.mode,
        mode_from=mode_from,
        pool=len(pool.candidates),
        window=len(considered),
        passed=pool.passed,
        returned=len(out),
        no_amount=sum(a.amount is None for a in out),
        external=result.external_search.reason,
        reasons=result.reasons,
    )
    log.info(
        "discover mode=%s k=%d found=%d passed=%d external=%s",
        q.mode,
        q.k,
        len(result.alternatives),
        result.passed_filters,
        result.external_search.reason,
    )
    return result


async def alternatives(
    session: AsyncSession, user_id: int, batch: AlternativesBatchIn, *, today: date | None = None
) -> AlternativesOut:
    today = today or food_log_date(datetime.now(UTC))
    prefs = await _preferences(session, user_id)
    return AlternativesOut(
        results=[
            await alternatives_for(session, user_id, q, today=today, prefs=prefs)
            for q in batch.queries
        ]
    )
