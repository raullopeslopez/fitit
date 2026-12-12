"""Las fases: bajar, mantener o volumen, cada una desde el día que empezó (#477).

La necesidad de fondo de la app es conocerse para ir cambiando de fase
(docs/rediseno.md §1), y «la fase es el contexto» (§2.7): lo que se mide se lee
respecto a la actual y se compara con las anteriores. Aquí vive qué fase rige
cada día y sus cifras; el router sólo las sirve.

Las cifras son **hechos, sin juicio**: cuánto cambió el peso, cuánto comiste al
día, cuántas sesiones. Ninguna dice si va bien. Y ninguna inventa un cero: sin
dos pesadas no hay cambio de peso, sin nada apuntado no hay media.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import BodyWeight, Day, LogEntry, Phase, SetEntry, User, Workout

KINDS = ("cut", "maintain", "gain")


class FaseNoValida(ValueError):
    """Un inicio que no se puede: en el futuro, o antes de la fase que cierra."""


async def fases(session: AsyncSession, user_id: int) -> list[Phase]:
    """Todas, de la más antigua a la actual."""
    return list(
        (
            await session.execute(
                select(Phase).where(Phase.user_id == user_id).order_by(Phase.started_on)
            )
        ).scalars()
    )


async def empezar(
    session: AsyncSession, user: User, kind: str, started_on: date, *, hoy: date
) -> None:
    """Empieza una fase, o corrige la actual. No hace commit.

    - **Otra clase de fase**: cierra la actual el día antes. Tiene que empezar
      después que ella; el mismo día es cambiar de idea, y la sustituye (una
      fase de cero días no es una fase).
    - **La misma clase**: no es otra fase, es la misma con otro inicio. Se mueve
      el inicio, sin pasar del de la fase anterior.

    Nunca toca el objetivo ni los días congelados: cambiar de fase cambia lo que
    se propone, y aceptarlo sigue siendo un acto aparte (`POST /targets/accept`).
    """
    if kind not in KINDS:
        raise FaseNoValida("fase desconocida")
    if started_on > hoy:
        raise FaseNoValida("una fase no empieza en el futuro")
    todas = await fases(session, user.id)
    actual = todas[-1] if todas else None
    anterior = todas[-2] if len(todas) > 1 else None

    if actual is not None and actual.kind == kind:
        if anterior is not None and started_on <= anterior.started_on:
            raise FaseNoValida("no puede empezar antes que la fase anterior")
        actual.started_on = started_on
    elif actual is not None and started_on < actual.started_on:
        raise FaseNoValida("no puede empezar antes que la fase actual")
    elif actual is not None and started_on == actual.started_on:
        actual.kind = kind
    else:
        session.add(Phase(user_id=user.id, kind=kind, started_on=started_on))

    if user.goal != kind:
        # Otra meta es otro plan: lo mismo que decía ya `PATCH /targets`.
        user.plan_started_on = None
        user.plan_start_kg = None
    user.goal = kind


@dataclass(frozen=True)
class Cifras:
    kind: str
    started_on: date
    ended_on: date | None
    days: int
    start_kg: float | None
    end_kg: float | None
    change_kg: float | None
    logged_days: int
    kcal_per_day: int | None
    sessions: int
    kcal_training_days: int | None
    kcal_rest_days: int | None


def _media(valores: list[float]) -> int | None:
    return round(sum(valores) / len(valores)) if valores else None


async def cifras(
    session: AsyncSession, user_id: int, fase: Phase, ended_on: date | None, *, hoy: date, hoy_comida: date
) -> Cifras:
    """Lo que pasó en los días de una fase. Sólo lee.

    El día de comida de hoy no cuenta en las medias: está sin terminar, y una
    media que baja a mediodía y sube por la noche no describe nada.
    """
    desde = fase.started_on
    hasta = ended_on or hoy

    pesos = [
        kg
        for (kg,) in await session.execute(
            select(BodyWeight.kg)
            .where(
                BodyWeight.user_id == user_id,
                BodyWeight.measured_on >= desde,
                BodyWeight.measured_on <= hasta,
            )
            .order_by(BodyWeight.measured_on)
        )
    ]

    # Por día, sólo lo que tiene kcal: una entrada sin medir es desconocida, y
    # sumarla como cero bajaría la media sin que nadie lo decidiera.
    hasta_comida = min(hasta, hoy_comida - timedelta(days=1))
    kcal_dia = dict(
        (
            await session.execute(
                select(LogEntry.log_date, func.sum(LogEntry.kcal))
                .where(
                    LogEntry.user_id == user_id,
                    LogEntry.log_date >= desde,
                    LogEntry.log_date <= hasta_comida,
                    LogEntry.kcal.is_not(None),
                )
                .group_by(LogEntry.log_date)
            )
        ).all()
    )

    entrenos = (
        await session.execute(
            select(Day.date, Workout.id)
            .join(Workout, Workout.day_id == Day.id)
            .join(SetEntry, SetEntry.workout_id == Workout.id)
            .where(Day.user_id == user_id, Day.date >= desde, Day.date <= hasta)
            .distinct()
        )
    ).all()
    dias_entreno = {dia for dia, _ in entrenos}

    return Cifras(
        kind=fase.kind,
        started_on=desde,
        ended_on=ended_on,
        days=(hasta - desde).days + 1,
        start_kg=pesos[0] if pesos else None,
        end_kg=pesos[-1] if pesos else None,
        change_kg=round(pesos[-1] - pesos[0], 1) if len(pesos) > 1 else None,
        logged_days=len(kcal_dia),
        kcal_per_day=_media(list(kcal_dia.values())),
        sessions=len({w for _, w in entrenos}),
        kcal_training_days=_media([k for d, k in kcal_dia.items() if d in dias_entreno]),
        kcal_rest_days=_media([k for d, k in kcal_dia.items() if d not in dias_entreno]),
    )


async def historial(
    session: AsyncSession, user_id: int, *, hoy: date, hoy_comida: date
) -> tuple[Cifras | None, list[Cifras]]:
    """La actual y las anteriores (la más reciente primero), con sus cifras."""
    todas = await fases(session, user_id)
    salida = []
    for i, fase in enumerate(todas):
        fin = todas[i + 1].started_on - timedelta(days=1) if i + 1 < len(todas) else None
        salida.append(await cifras(session, user_id, fase, fin, hoy=hoy, hoy_comida=hoy_comida))
    if not salida:
        return None, []
    return salida[-1], salida[-2::-1]
