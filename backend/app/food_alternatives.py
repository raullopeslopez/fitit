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

from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from . import discovery_ranking as ranking
from .discovery_amounts import Amount, practical_amounts
from .food_discovery import (
    MAX_BATCH,
    MAX_K,
    CandidateOut,
    DiscoverIn,
    Nutrient,
    Range,
    _cut_reasons,
    _pool,
)
from .nutrition import food_log_date, macros_de

DEFAULT_ALTERNATIVES = 6
MACROS = ("kcal", "protein", "fat", "carbs")


class AlternativesIn(DiscoverIn):
    """Una pregunta del chat: la de los candidatos, más límites por cantidad."""

    per_amount: dict[Nutrient, Range] = Field(default_factory=dict)
    k: int = Field(default=DEFAULT_ALTERNATIVES, ge=1, le=MAX_K)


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


class AlternativesResult(BaseModel):
    alternatives: list[AlternativeOut]
    passed_filters: int
    excluded_unknown: dict[str, int]
    reasons: list[str]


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


async def alternatives_for(
    session: AsyncSession, user_id: int, q: AlternativesIn, *, today: date
) -> AlternativesResult:
    pool = await _pool(session, user_id, q, today)
    # Sin límites por cantidad basta con las k primeras; con ellos hay que
    # mirarlas todas antes de cortar, o se cortaría antes de filtrar.
    considered = pool.candidates if q.per_amount else pool.candidates[: q.k]
    foods = [pool.foods[c.food_id] for c in considered]
    amounts = await practical_amounts(session, user_id, foods, meal_slot=q.meal_slot, today=today)
    unknown = dict(pool.excluded_unknown)
    out = []
    for c in considered:
        alt = _alternative(c, pool.foods[c.food_id], amounts.get(c.food_id))
        if _passes(alt, q.per_amount, unknown):
            out.append(alt)
            if len(out) == q.k:
                break
    return AlternativesResult(
        alternatives=out,
        passed_filters=pool.passed,
        excluded_unknown=unknown,
        reasons=_cut_reasons(pool.reasons, len(out), q.k),
    )


async def alternatives(
    session: AsyncSession, user_id: int, batch: AlternativesBatchIn, *, today: date | None = None
) -> AlternativesOut:
    today = today or food_log_date(datetime.now(UTC))
    return AlternativesOut(
        results=[await alternatives_for(session, user_id, q, today=today) for q in batch.queries]
    )
