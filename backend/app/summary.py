"""El Resumen: cómo voy, de un vistazo (#532).

Dos cosas, y un pedido para las dos: la media de tu peso desde que empezó la
fase, y qué has hecho en las últimas cuatro semanas. **Hechos, sin juicio.** Hoy
no cuenta en ninguna media —no ha acabado—, un día a medio apuntar no es un día
de comer poco, y lo que nadie midió es `None`, nunca cero.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import DailySteps
from .nutrition import media_de_dias
from .phases import entrenos, pesadas
from .weight import Media, cambio, de_donde_sale, medias, tendencia

SEMANA = 7
# Cuatro semanas: bastante para que una mala no lo diga todo, y poco para que
# siga hablando de ahora.
PERIODO = 4 * SEMANA
# Sin fase no hay desde cuándo mirar el peso.
SIN_FASE = 12 * SEMANA


@dataclass(frozen=True)
class Peso:
    kg: float | None
    averaged: int
    change_kg: float | None
    since: date | None
    last: Media | None
    weigh_ins: list[Media]


@dataclass(frozen=True)
class Semana:
    start: date
    kcal_per_day: int | None
    sessions: int
    steps_per_day: int | None


@dataclass(frozen=True)
class Periodo:
    start: date
    days: int
    kcal_per_day: int | None
    full_days: int
    sessions: int | None
    previous_sessions: int | None
    steps_per_day: int | None
    previous_steps_per_day: int | None
    weeks: list[Semana]


async def peso(session: AsyncSession, user_id: int, desde: date | None, hoy: date) -> Peso:
    todas = await pesadas(session, user_id)
    desde = desde or hoy - timedelta(days=SIN_FASE)
    con_media = medias(todas)
    ahora = tendencia(todas)
    inicio = de_donde_sale(con_media, desde)
    primera = min(desde, inicio.dia) if inicio else desde
    return Peso(
        kg=ahora.kg,
        averaged=ahora.pesadas,
        change_kg=cambio(todas, desde, hoy),
        since=inicio.dia if inicio else None,
        last=con_media[-1] if con_media else None,
        weigh_ins=[m for m in con_media if m.dia >= primera],
    )


async def periodo(session: AsyncSession, user_id: int, fase_desde: date | None, hoy: date) -> Periodo:
    """Las cuatro semanas hasta ayer; en una fase más corta, desde que empezó."""
    # Import tardío: ese router importa medio mundo.
    from .routers.targets import dias_enteros

    ayer = hoy - timedelta(days=1)
    desde = hoy - timedelta(days=PERIODO)
    antes = desde - timedelta(days=PERIODO)
    # Sólo se compara con cuatro semanas de la misma fase.
    con_antes = fase_desde is None or fase_desde <= antes
    if fase_desde is not None:
        desde = max(desde, fase_desde)
    dias = (hoy - desde).days

    enteros, _ = await dias_enteros(session, user_id, desde)
    sesiones = await entrenos(session, user_id, antes)
    pasos = {
        d: n
        for d, n in await session.execute(
            select(DailySteps.date, DailySteps.steps).where(
                DailySteps.user_id == user_id, DailySteps.date >= antes, DailySteps.date <= ayer
            )
        )
    }

    def kcal(a: date, b: date) -> list[float]:
        return [k for d, k in enteros.items() if a <= d <= b]

    def cuantas(a: date, b: date) -> int:
        return sum(a <= d <= b for d in sesiones)

    def andado(a: date, b: date) -> int | None:
        suyos = [n for d, n in pasos.items() if a <= d <= b]
        return round(sum(suyos) / len(suyos)) if suyos else None

    # Hacia atrás desde ayer: si la fase es corta, la que queda incompleta es la primera.
    semanas = []
    fin = ayer
    while fin >= desde:
        inicio = max(desde, fin - timedelta(days=SEMANA - 1))
        semanas.insert(
            0,
            Semana(
                start=inicio,
                kcal_per_day=media_de_dias(kcal(inicio, fin)),
                sessions=cuantas(inicio, fin),
                steps_per_day=andado(inicio, fin),
            ),
        )
        fin = inicio - timedelta(days=1)

    ultimo_antes = desde - timedelta(days=1)
    return Periodo(
        start=desde,
        days=dias,
        kcal_per_day=media_de_dias(kcal(desde, ayer)),
        full_days=len(kcal(desde, ayer)),
        sessions=cuantas(desde, ayer) if dias else None,
        previous_sessions=cuantas(antes, ultimo_antes) if con_antes else None,
        steps_per_day=andado(desde, ayer),
        previous_steps_per_day=andado(antes, ultimo_antes) if con_antes else None,
        weeks=semanas,
    )
