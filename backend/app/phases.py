"""Las fases: bajar, mantener o volumen, cada una desde el día que empezó (#477).

La necesidad de fondo de la app es conocerse para ir cambiando de fase
(docs/rediseno.md §1), y «la fase es el contexto» (§2.7): lo que se mide se lee
respecto a la actual y se compara con las anteriores. Aquí vive qué fase rige
cada día y sus cifras; el router sólo las sirve.

Las cifras son **hechos, sin juicio**: cuánto cambió el peso, cuánto comiste al
día, cuántas sesiones. Ninguna dice si va bien. Y ninguna inventa un cero: sin
dos medias no hay cambio de peso, sin un día entero no hay media de kcal (#532).
"""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import ActivityBlock, BodyWeight, Day, LogEntry, Phase, SetEntry, User, Workout
from .nutrition import media_de_dias
from .weight import cambio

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
    full_days: int
    kcal_per_day: int | None
    sessions: int
    kcal_training_days: int | None
    kcal_rest_days: int | None


async def pesadas(session: AsyncSession, user_id: int) -> list[tuple[date, float]]:
    """Todas, de la más antigua a la última."""
    filas = await session.execute(
        select(BodyWeight.measured_on, BodyWeight.kg)
        .where(BodyWeight.user_id == user_id)
        .order_by(BodyWeight.measured_on)
    )
    return [(d, kg) for d, kg in filas]


async def entrenos(session: AsyncSession, user_id: int, desde: date) -> list[date]:
    """El día de cada entreno con algo dentro: series, o los tramos que se
    cuentan al chat sin series (`activity_blocks`). Los dos son entrenar."""
    filas = await session.execute(
        select(Day.date, Workout.id)
        .join(Workout, Workout.day_id == Day.id)
        .where(
            Day.user_id == user_id,
            Day.date >= desde,
            select(SetEntry.id).where(SetEntry.workout_id == Workout.id).exists()
            | select(ActivityBlock.id).where(ActivityBlock.workout_id == Workout.id).exists(),
        )
        .order_by(Day.date)
    )
    return [d for d, _ in filas]


@dataclass(frozen=True)
class _Datos:
    """Lo de todas las fases, leído una vez."""

    pesadas: list[tuple[date, float]]
    apuntados: set[date]
    enteros: dict[date, float]
    entrenos: list[date]


async def _datos(session: AsyncSession, user_id: int, desde: date, hoy_comida: date) -> _Datos:
    # Import tardío: ese router importa este módulo.
    from .routers.targets import dias_enteros

    apuntados = await session.scalars(
        select(LogEntry.log_date)
        .where(
            LogEntry.user_id == user_id,
            LogEntry.log_date >= desde,
            LogEntry.log_date < hoy_comida,
            LogEntry.kcal.is_not(None),
        )
        .distinct()
    )
    enteros, _ = await dias_enteros(session, user_id, desde)
    return _Datos(
        pesadas=await pesadas(session, user_id),
        apuntados=set(apuntados),
        enteros=enteros,
        entrenos=await entrenos(session, user_id, desde),
    )


def _cifras(fase: Phase, ended_on: date | None, datos: _Datos, hoy: date) -> Cifras:
    """Lo que pasó en los días de una fase. El día de comida de hoy no cuenta en
    las medias: está sin terminar, y una media que baja a mediodía y sube por la
    noche no describe nada."""
    desde = fase.started_on
    hasta = ended_on or hoy

    def dentro(d: date) -> bool:
        return desde <= d <= hasta

    pesos = [kg for d, kg in datos.pesadas if dentro(d)]
    kcal = {d: k for d, k in datos.enteros.items() if dentro(d)}
    dias_entreno = [d for d in datos.entrenos if dentro(d)]
    return Cifras(
        kind=fase.kind,
        started_on=desde,
        ended_on=ended_on,
        days=(hasta - desde).days + 1,
        start_kg=pesos[0] if pesos else None,
        end_kg=pesos[-1] if pesos else None,
        # Sin pesarse dentro, la fase no cambió nada que se sepa.
        change_kg=cambio(datos.pesadas, desde, hasta) if pesos else None,
        logged_days=sum(dentro(d) for d in datos.apuntados),
        full_days=len(kcal),
        kcal_per_day=media_de_dias(list(kcal.values())),
        sessions=len(dias_entreno),
        kcal_training_days=media_de_dias([k for d, k in kcal.items() if d in dias_entreno]),
        kcal_rest_days=media_de_dias([k for d, k in kcal.items() if d not in dias_entreno]),
    )


async def historial(
    session: AsyncSession, user_id: int, *, hoy: date, hoy_comida: date
) -> tuple[Cifras | None, list[Cifras]]:
    """La actual y las anteriores (la más reciente primero), con sus cifras."""
    todas = await fases(session, user_id)
    if not todas:
        return None, []
    datos = await _datos(session, user_id, todas[0].started_on, hoy_comida)
    salida = []
    for i, fase in enumerate(todas):
        fin = todas[i + 1].started_on - timedelta(days=1) if i + 1 < len(todas) else None
        salida.append(_cifras(fase, fin, datos, hoy))
    return salida[-1], salida[-2::-1]
