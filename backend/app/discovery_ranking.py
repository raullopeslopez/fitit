"""El orden de los candidatos: ranking determinista y explicable (#422).

Recibe los candidatos que ya pasaron todos los filtros y las restricciones
(`food_discovery`) y los ordena. Nada de aquí quita un candidato: ordenar no es
filtrar, y lo que no encaja ya no llegó.

Cinco señales, cada una entre 0 y 1, y un peso por modo:

- **encaje**: cuánto pasa de los límites que se pidieron. Sin límites, 0,5 para
  todos: no pedir nada no premia ni castiga a nadie.
- **calidad**: cuántas de sus cifras se conocen, menos si está por revisar.
- **familiaridad**: cuánto lo comes en la ventana, relativo a lo que más comes.
  Un usuario sin historial tiene 0 en todo: no le castiga, porque es igual para
  todos los candidatos.
- **novedad**: 1 si no lo has comido nunca, 0,5 si no en la ventana, 0 si sí.
- **disponibilidad**: comprado en los últimos 14 días (1) o comido cada semana
  (0,6). Es un indicio, no un inventario.

Encima, dos correcciones: lo comido en los **últimos 3 días** baja (no sale), y
la **variedad**: al elegir en orden, cada candidato de una familia ya elegida
pierde algo, para que tres yogures no llenen la cabeza. En híbrido, lo que aún
no está representado (conocido o nuevo) gana un poco, para que la mezcla se vea
arriba.

La puntuación es interna. Lo que sale es el orden, la versión y los motivos;
nunca un número que parezca una recomendación clínica. Cambiar un peso es
cambiar `VERSION`.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import date
from heapq import heapify, heappop, heappush

VERSION = "ranking/1"

# Pesos por modo. Suman 1; se ajustan aquí, sin entrenar nada.
WEIGHTS: dict[str, dict[str, float]] = {
    "habitual": {
        "fit": 0.25,
        "quality": 0.10,
        "familiarity": 0.50,
        "novelty": 0.00,
        "availability": 0.15,
    },
    "hibrido": {
        "fit": 0.30,
        "quality": 0.10,
        "familiarity": 0.25,
        "novelty": 0.25,
        "availability": 0.10,
    },
    "descubrimiento": {
        "fit": 0.45,
        "quality": 0.20,
        "familiarity": 0.00,
        "novelty": 0.30,
        "availability": 0.05,
    },
}
RECENT_DAYS = 3  # hoy, ayer y anteayer
RECENT_PENALTY = 0.40
SAME_FAMILY_PENALTY = 0.15
MIX_BONUS = 0.10
NEUTRAL_FIT = 0.5

NOVELTY = {"new_to_you": 1.0, "not_recently": 0.5, "known": 0.0}
AVAILABILITY = {"known": 1.0, "probable": 0.6, "unknown": 0.0}


@dataclass(frozen=True)
class Goals:
    """Los límites pedidos, por 100 g: `{nutriente: (min, max)}` y la densidad."""

    per_100g: dict[str, tuple[float | None, float | None]]
    protein_per_100kcal_min: float | None = None

    @property
    def any(self) -> bool:
        return bool(self.per_100g) or self.protein_per_100kcal_min is not None


def _above(value: float, limit: float) -> float:
    """Cuánto pasa de un mínimo, en (0, 1): pasar el doble vale 0,5, y no
    satura, para que 21 g y 11 g de proteína no empaten."""
    if limit <= 0:
        return value / (value + 1) if value > 0 else 0.0
    excess = max(0.0, value - limit)
    return excess / (excess + limit)


def fit(per_100g: dict[str, float | None], goals: Goals) -> float:
    if not goals.any:
        return NEUTRAL_FIT
    parts = []
    for name, (lo, hi) in goals.per_100g.items():
        value = per_100g.get(name)
        if value is None:  # no llega aquí: el filtro ya lo dejó fuera
            continue
        if lo is not None:
            parts.append(_above(value, lo))
        if hi is not None:
            parts.append((hi - value) / hi if hi > 0 else 0.0)
    if goals.protein_per_100kcal_min is not None:
        kcal, protein = per_100g.get("kcal"), per_100g.get("protein")
        if kcal and protein is not None:
            parts.append(_above(protein * 100 / kcal, goals.protein_per_100kcal_min))
    return sum(parts) / len(parts) if parts else NEUTRAL_FIT


def quality(
    per_100g: dict[str, float | None], *, needs_review: bool, kcal_estimated: bool
) -> float:
    known = sum(v is not None for v in per_100g.values()) / max(len(per_100g), 1)
    return max(0.0, known - 0.3 * needs_review - 0.2 * kcal_estimated)


@dataclass
class Scored:
    """Lo que el ranking necesita de un candidato, y lo que devuelve."""

    food_id: int
    group: str  # familia, o la primera palabra del nombre si no la hay
    per_100g: dict[str, float | None]
    times_eaten: int
    last_eaten: date | None
    novelty: str
    availability: str
    needs_review: bool = False
    kcal_estimated: bool = False
    score: float = 0.0
    reasons: tuple[str, ...] = ()


def _reasons(c: Scored, goals: Goals, f: float, fam: float, q: float, recent: bool) -> list[str]:
    """Por qué está en la lista, en códigos cortos que la app y el chat traducen.
    Son señales comprobables, no un veredicto."""
    reasons = []
    if goals.any and f >= 0.4:
        reasons.append("fits_goals")
    if c.times_eaten:
        reasons.append("eaten_often" if fam >= 0.5 else "eaten_before")
    reasons += {"new_to_you": ["new_to_you"], "not_recently": ["not_eaten_lately"]}.get(
        c.novelty, []
    )
    reasons += {"known": ["bought_recently"], "probable": ["eaten_weekly"]}.get(c.availability, [])
    if q < 1.0:
        reasons.append("data_incomplete")
    if recent:
        reasons.append("eaten_recently")
    return reasons or ["passes_filters"]


def _base(c: Scored, mode: str, goals: Goals, most: int, today: date) -> tuple[float, list[str]]:
    w = WEIGHTS[mode]
    f = fit(c.per_100g, goals)
    q = quality(c.per_100g, needs_review=c.needs_review, kcal_estimated=c.kcal_estimated)
    fam = c.times_eaten / most if most else 0.0
    recent = c.last_eaten is not None and (today - c.last_eaten).days < RECENT_DAYS
    score = (
        w["fit"] * f
        + w["quality"] * q
        + w["familiarity"] * fam
        + w["novelty"] * NOVELTY[c.novelty]
        + w["availability"] * AVAILABILITY[c.availability]
        - RECENT_PENALTY * recent
    )
    return score, _reasons(c, goals, f, fam, q, recent)


def _with_variety(candidates: list[Scored], *, mixed: bool) -> list[Scored]:
    """En cada plaza, la mejor de las que quedan, restando por cada una ya puesta
    de su grupo y, en híbrido, empujando la clase (conocida o nueva) que falta.

    Sin mirar todas en cada plaza, que con 300 eran ~45.000 comparaciones (#426):
    la resta y el empujón son iguales para todo un grupo y clase, así que ahí
    dentro el orden no cambia y sólo compite la primera de cada cola. En el
    montículo una puntuación sólo puede quedarse vieja por alta (cada plaza resta),
    y se recalcula al salir; lo único que sube es el empujón, cuando cambian las
    clases ya puestas, y entonces se rehace entero (dos veces como mucho).
    """
    queues: dict[tuple[str, bool], deque[Scored]] = {}
    for c in sorted(candidates, key=lambda c: (-c.score, c.food_id)):
        queues.setdefault((c.group, c.novelty == "known"), deque()).append(c)
    groups: dict[str, int] = {}
    kinds: set[bool] = set()

    def entry(queue: tuple[str, bool]):
        group, known = queue
        head = queues[queue][0]
        s = head.score - SAME_FAMILY_PENALTY * groups.get(group, 0)
        if mixed and kinds and known not in kinds:
            s += MIX_BONUS
        return (-round(s, 6), head.food_id, queue)

    heap = [entry(queue) for queue in queues]
    heapify(heap)
    chosen: list[Scored] = []
    while heap:
        top = heappop(heap)
        queue = top[2]
        fresh = entry(queue)
        if fresh != top:
            heappush(heap, fresh)
            continue
        chosen.append(queues[queue].popleft())
        group, known = queue
        groups[group] = groups.get(group, 0) + 1
        if known not in kinds:
            kinds.add(known)
            heap = [entry(q) for q, left in queues.items() if left]
            heapify(heap)
        elif queues[queue]:
            heappush(heap, entry(queue))
    return chosen


def rank(candidates: list[Scored], *, mode: str, goals: Goals, today: date) -> list[Scored]:
    """Los candidatos en orden. Determinista: a igual puntuación, `food_id`."""
    most = max((c.times_eaten for c in candidates), default=0)
    for c in candidates:
        score, reasons = _base(c, mode, goals, most, today)
        c.score, c.reasons = round(score, 6), tuple(reasons)

    chosen = _with_variety(candidates, mixed=mode == "hibrido")
    return mix_top(chosen, lambda c: c.novelty == "known") if mode == "hibrido" else chosen


MIX_TOP = 3  # las que el chat enseña: híbrido tiene que mezclar ahí, no más abajo


def mix_top(items: list, known) -> list:
    """Híbrido mezcla en las `MIX_TOP` primeras: si hay de las dos clases (lo que
    comes y lo nuevo) y arriba sólo hay una, la mejor de la otra sube a la última
    plaza. Un empujón en la puntuación no bastaba (#426): lo comido en los últimos
    tres días resta 0,40 y lo nuevo con mejor encaje se llevaba las tres. Reservar
    el hueco es determinista y se explica en una frase; el orden del resto no se toca."""
    top = items[:MIX_TOP]
    if len(items) <= MIX_TOP or len({known(x) for x in top}) == 2:
        return items
    missing = not known(top[0])
    rest = items[MIX_TOP - 1 :]
    pick = next((x for x in rest if known(x) == missing), None)
    if pick is None:
        return items
    return [*items[: MIX_TOP - 1], pick, *(x for x in rest if x is not pick)]
