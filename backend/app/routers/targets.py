"""El objetivo diario, y el gasto medio que lee el chat.

La aritmética vive en `app/targets.py`. Aquí se leen los datos que necesita
—tu perfil, tus pesadas, lo que has comido— y se traduce.

El objetivo lo pones tú (`POST /targets/accept`) y nada más lo cambia: la app ya
no propone cifras ni pregunta por la semana.
"""

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import phases as fases
from ..auth import get_current_user
from ..db import get_session
from ..models import (
    BodyWeight,
    DailySteps,
    DailyTarget,
    Day,
    LogEntry,
    Plan,
    PlanEntry,
    SetEntry,
    User,
    WeeklyReview,
    Workout,
)
from ..activity import ACTIVITY_TIMEZONE, WEIGHT_MAX_AGE, activity_date
from ..nutrition import food_log_date, reparto_macros
from ..schemas import (
    TargetAcceptIn,
    TargetProfileIn,
    TargetProfileOut,
)
from ..session_length import UNTIMED_SOURCES, session_length
from ..shops import shops_of
from ..targets import (
    Gasto,
    gasto_medido,
    dia_completo,
    gasto_por_formula,
    kcal_entreno,
    periodo_revisado,
)
from ..weight import tendencia

router = APIRouter(prefix="/targets", tags=["targets"])

# La ventana sobre la que se mide el gasto real. Cuatro semanas: bastante para
# que el agua se promedie, poco para que siga hablando del cuerpo de ahora.
VENTANA = 28

def hoy_comida() -> date:
    """El día alimentario de hoy: Madrid, con su corte de las 04:00 (#447, D4).

    No `date.today()`, que en el servidor es UTC: entre las 00:00 y las 04:00
    de Madrid daba ya el día siguiente y la ventana de 28 días se corría uno,
    contando como terminado un día en el que todavía se estaba cenando.
    """
    return food_log_date(datetime.now(ACTIVITY_TIMEZONE))


def hoy_civil() -> date:
    """El día civil de Madrid, sin corte: el de los pasos, los entrenos y la
    edad, que no son del diario de comida."""
    return activity_date(datetime.now(ACTIVITY_TIMEZONE))


async def _user(session: AsyncSession, user_id: int) -> User:
    return (await session.execute(select(User).where(User.id == user_id))).scalar_one()


async def _perfil(session: AsyncSession, user: User) -> TargetProfileOut:
    shops = await shops_of(session, user.id)
    propio = {k: getattr(user, k) for k in TargetProfileOut.model_fields if "shops" not in k}
    return TargetProfileOut(
        **propio,
        shops=shops.names,
        shops_from_diary=shops.from_diary,
        ask_shops=user.shops is None and not shops.names and not user.shops_asked,
    )


async def _dias_entreno(session: AsyncSession, user_id: int) -> float:
    """Días de entreno por semana, de los últimos 28. Lo sabe la app: no hace
    falta preguntarle a nadie por su «nivel de actividad»."""
    desde = hoy_civil() - timedelta(days=VENTANA)
    total = (
        await session.execute(
            select(func.count(Day.id)).where(Day.user_id == user_id, Day.date >= desde)
        )
    ).scalar_one()
    return (total or 0) / 4.0


async def _pasos(session: AsyncSession, user_id: int) -> list[int]:
    """Los pasos de cada día de la ventana que el móvil subió. Hoy no: todavía
    se está andando. Un día sin fila no es un cero, así que no entra."""
    desde = hoy_civil() - timedelta(days=VENTANA)
    filas = (
        await session.execute(
            select(DailySteps.steps).where(
                DailySteps.user_id == user_id,
                DailySteps.date >= desde,
                DailySteps.date < hoy_civil(),
            )
        )
    ).all()
    return [row[0] for row in filas]


# Una sesión de la que no se puede decir cuánto duró (una sola serie, o series
# fuera de su día) cuenta como esto. Mejor tres cuartos de hora que cero.
SESION_SIN_DURACION_S = 45 * 60


async def _entreno_kcal_dia(session: AsyncSession, user_id: int, kg: float | None) -> float:
    """Lo que cuestan al día, de media en la ventana, tus sesiones de entreno.

    La duración sale de las propias series (`session_length`): nadie tiene que
    arrancar ni parar un reloj.
    """
    if kg is None:
        return 0.0
    desde = hoy_civil() - timedelta(days=VENTANA)
    filas = (
        await session.execute(
            select(
                Workout.id,
                Day.date,
                Workout.stated_seconds,
                SetEntry.created_at,
                SetEntry.source,
            )
            .join(Day, Workout.day_id == Day.id)
            .join(SetEntry, SetEntry.workout_id == Workout.id)
            .where(Day.user_id == user_id, Day.date >= desde, Day.date < hoy_civil())
        )
    ).all()
    sesiones: dict[int, tuple[date, int | None, list]] = {}
    for workout_id, dia, dicho, momento, origen in filas:
        momentos = sesiones.setdefault(workout_id, (dia, dicho, []))[2]
        # Una serie contada después no cronometra (#441, #519): la sesión cuenta,
        # su hora no.
        if origen not in UNTIMED_SOURCES:
            momentos.append(momento)
    segundos = sum(
        dicho or session_length(momentos, dia) or SESION_SIN_DURACION_S
        for dia, dicho, momentos in sesiones.values()
    )
    return kcal_entreno(kg=kg, horas=segundos / 3600) / VENTANA


@dataclass(frozen=True)
class PesoUsado:
    """Tu peso, cómo salió ('trend' | 'last') y la fecha de la pesada más
    reciente en la que se apoya."""

    kg: float
    basis: str
    measured_on: date


async def _peso_usado(session: AsyncSession, user_id: int) -> PesoUsado | None:
    """Tu peso: la tendencia de tus pesadas, o la última si sólo hay una.

    Con una sola pesada no hay tendencia — pero para una estimación vale más una
    pesada que ninguna, y lo que la usa ya se declara estimación. Dice además
    cuál de las dos fue y de cuándo es (#447, D5).

    Sólo pesadas de los últimos `WEIGHT_MAX_AGE` (30 días), la misma política que
    el motor de actividad (`weight_on`): una pesada de hace meses no es tu peso de
    hoy. Sin ninguna, el peso es desconocido (R1 de #450, decidido el 2026-12-10).
    """
    hoy = hoy_civil()
    filas = (
        await session.execute(
            select(BodyWeight.measured_on, BodyWeight.kg).where(
                BodyWeight.user_id == user_id,
                BodyWeight.measured_on >= hoy - WEIGHT_MAX_AGE,
                BodyWeight.measured_on <= hoy,
            )
        )
    ).all()
    if not filas:
        return None
    t = tendencia([(row[0], row[1]) for row in filas])
    if t.kg is not None:
        return PesoUsado(kg=t.kg, basis="trend", measured_on=t.hasta)
    # Una pesada por día y usuario: la más reciente es una sola.
    dia, kg = max(filas, key=lambda row: row[0])
    return PesoUsado(kg=kg, basis="last", measured_on=dia)


async def _peso(session: AsyncSession, user_id: int) -> float | None:
    """Tu peso, sin más: lo que leen la propuesta, aceptar y el balance."""
    usado = await _peso_usado(session, user_id)
    return usado.kg if usado else None


async def _dias_sin_apuntar(session: AsyncSession, user_id: int, desde: date) -> set[date]:
    """Los días de la ventana que caen en una semana que contestaste «No» a
    «¿apuntaste todo?». La pregunta ya no existe; las respuestas que diste sí, y
    sin ellas cambiarían las medias de esas semanas. Comer apuntado a medias hunde la media, y con ella el
    gasto medido: esa semana no mide nada. «Casi todo» y la que no contestaste
    sí cuentan — sólo un «No» la saca."""
    revisiones = (
        await session.execute(
            select(WeeklyReview.review_date).where(
                WeeklyReview.user_id == user_id,
                WeeklyReview.answer == "none",
                # El periodo acaba el día anterior: una revisión de `desde` ya
                # no toca la ventana.
                WeeklyReview.review_date > desde,
            )
        )
    ).all()
    dias: set[date] = set()
    for (revision,) in revisiones:
        primero, ultimo = periodo_revisado(revision)
        dias.update(primero + timedelta(days=i) for i in range((ultimo - primero).days + 1))
    return dias


async def _plan_dicho(session: AsyncSession, user_id: int, desde: date, hasta: date):
    """Por día con plan: cuántas comidas planificadas tiene, de cuántas has
    dicho algo (`NULL` es «sin decir») y de cuántas dijiste «no sé»."""
    filas = (
        await session.execute(
            select(
                PlanEntry.log_date,
                func.count(PlanEntry.id),
                func.count(PlanEntry.status),
                func.count(PlanEntry.id).filter(PlanEntry.status == "unknown"),
            )
            .join(Plan, Plan.id == PlanEntry.plan_id)
            .where(Plan.user_id == user_id, PlanEntry.log_date >= desde, PlanEntry.log_date <= hasta)
            .group_by(PlanEntry.log_date)
        )
    ).all()
    return {dia: (planificadas, dichas, no_se) for dia, planificadas, dichas, no_se in filas}


async def dias_enteros(
    session: AsyncSession, user_id: int, desde: date
) -> tuple[dict[date, float], int]:
    """Las kcal de cada día entero desde `desde`, y cuántos a medias quedaron fuera.

    La única definición de «día entero»: la usan el gasto medido, las fases y el
    Resumen (#532), para que ninguna media mezcle un día con otro a medio apuntar.

    Fuera, tres clases de día: los de una semana que contestaste «No» en la
    revisión, los que tienen menos de tres comidas apuntadas (`dia_completo`) y
    los que tienen alguna entrada con kcal desconocidas. Hoy tampoco: todavía se
    está comiendo.

    Lo de las kcal desconocidas es `NULL` no es `0` (#447, D3): `SUM` se salta
    los nulos, así que un día con una entrada sin medir sumaba como si esa
    entrada fuera cero y hundía el gasto medido. No se sabe cuánto se comió ese
    día, así que no mide: cuenta como un día a medias.

    Un día con plan y **todas sus comidas dichas** cuenta aunque tenga menos de
    tres apuntadas: saltarse la cena es un dato, no un hueco (registro sin
    huecos, fase 1).

    Y al revés: un día con alguna comida del plan contestada «no sé» **no**
    cuenta, aunque tenga tres o más apuntadas. Esa comida se comió y no se sabe
    cuánto, así que el día no está entero; cuenta como a medias. Decidido el
    2026-12-10 (#443, #448) para que el balance (`intake_completeness`) y el
    gasto medido digan lo mismo del mismo día. Hasta entonces el plan sólo podía
    meter días, nunca sacarlos.
    """
    hoy = hoy_comida()
    excluidos = await _dias_sin_apuntar(session, user_id, desde)
    plan = await _plan_dicho(session, user_id, desde, hoy)
    filas = (
        await session.execute(
            # El día alimentario en curso (Madrid, corte a las 04:00) no entra:
            # todavía se está comiendo.
            select(
                LogEntry.log_date,
                func.sum(LogEntry.kcal),
                func.count(func.distinct(LogEntry.meal_slot)),
                func.count(LogEntry.id) - func.count(LogEntry.kcal),
            )
            .where(
                LogEntry.user_id == user_id,
                LogEntry.log_date >= desde,
                LogEntry.log_date < hoy,
            )
            .group_by(LogEntry.log_date)
        )
    ).all()
    kcal: dict[date, float] = {}
    a_medias = 0
    for dia, total, comidas, desconocidas in filas:
        if dia in excluidos:
            continue
        if desconocidas:
            a_medias += 1
            continue
        planificadas, dichas, no_se = plan.get(dia, (0, 0, 0))
        # «No sé» dice la comida pero no la sabe: ese día no es entero, ni por
        # el plan ni por las comidas apuntadas (2026-12-10).
        todo_dicho = planificadas > 0 and dichas == planificadas and no_se == 0
        if no_se or (not dia_completo(comidas) and not todo_dicho):
            a_medias += 1
            continue
        kcal[dia] = float(total)
    return kcal, a_medias


async def _dias_medibles(session: AsyncSession, user_id: int, desde: date):
    """Las kcal de los días que miden el gasto, y cuántos no."""
    kcal, a_medias = await dias_enteros(session, user_id, desde)
    return list(kcal.values()), a_medias


async def _medido(session: AsyncSession, user_id: int):
    """El gasto medido en tus datos, o `None` si todavía no hay con qué."""
    desde = hoy_comida() - timedelta(days=VENTANA)
    por_dia, _ = await _dias_medibles(session, user_id, desde)
    if not por_dia:
        return None

    # Las pesadas no se excluyen: lo que pesaste, pesaste. Sólo lo comido es lo
    # que pudo quedarse sin apuntar.
    pesadas = (
        await session.execute(
            select(BodyWeight.measured_on, BodyWeight.kg)
            .where(BodyWeight.user_id == user_id, BodyWeight.measured_on >= desde)
            .order_by(BodyWeight.measured_on)
        )
    ).all()
    if len(pesadas) < 2:
        return None

    # La tendencia en cada mitad de la ventana, no la primera y la última
    # pesada: dos cifras sueltas separadas por un mes miden el agua de dos días.
    mitad = len(pesadas) // 2
    primera = tendencia([(d, kg) for d, kg in pesadas[:mitad or 1]])
    ultima = tendencia([(d, kg) for d, kg in pesadas[mitad:]])
    if primera.kg is None or ultima.kg is None:
        # Con una sola pesada por mitad no hay tendencia, y una pesada no es una
        # tendencia. Mejor caer a la fórmula que medir sobre ruido.
        return None

    dias = (pesadas[-1][0] - pesadas[0][0]).days or len(por_dia)
    return gasto_medido(kcal_por_dia=por_dia, dias=dias, delta_kg=ultima.kg - primera.kg)


@router.get("", response_model=TargetProfileOut)
async def read_profile(
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TargetProfileOut:
    return await _perfil(session, await _user(session, user_id))


@router.patch("", response_model=TargetProfileOut)
async def update_profile(
    payload: TargetProfileIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TargetProfileOut:
    """Guarda el perfil. **No toca el objetivo**: cambiarlo es un acto aparte."""
    user = await _user(session, user_id)
    cambios = payload.model_dump(exclude_unset=True)
    # Otro objetivo es otra fase, que empieza hoy (#477). El mismo, reenviado,
    # no empieza nada. `empezar` escribe además `goal`.
    if cambios.get("goal") is not None and cambios["goal"] != user.goal:
        await fases.empezar(session, user, cambios.pop("goal"), hoy_civil(), hoy=hoy_civil())
    for key, value in cambios.items():
        setattr(user, key, value)
    await session.commit()
    await session.refresh(user)
    return await _perfil(session, user)


async def gasto_medio(session: AsyncSession, user: User, kg: float | None) -> Gasto:
    """Tu gasto medio de hoy: medido si hay con qué, si no por fórmula.

    Es el punto de partida del balance que lee el chat (#432).

    Lleva además el peso que lo acompaña, cómo salió y de cuándo es (D5).
    """
    gasto = await _medido(session, user.id)
    if gasto is None:
        edad = hoy_civil().year - user.birth_year if user.birth_year else None
        gasto = gasto_por_formula(
            sex=user.sex,
            kg=kg,
            cm=user.height_cm,
            age=edad,
            dias_entreno=await _dias_entreno(session, user.id),
            pasos_por_dia=await _pasos(session, user.id),
            entreno_kcal_dia=await _entreno_kcal_dia(session, user.id, kg),
        )
    if kg is None:
        return gasto
    usado = await _peso_usado(session, user.id)
    if usado is None or usado.kg != kg:
        # Un peso que no sale de tus pesadas: se dice cuál, pero no de dónde.
        return replace(gasto, weight_kg=kg)
    return replace(
        gasto, weight_kg=usado.kg, weight_basis=usado.basis, weight_date=usado.measured_on
    )


@router.post("/accept", response_model=TargetProfileOut)
async def accept(
    payload: TargetAcceptIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TargetProfileOut:
    """Pone tu objetivo. Es lo único que lo cambia.

    **No reescribe los días ya congelados**: lo de hoy en adelante toma el
    número nuevo, y lo que dijo el diario de ayer sigue diciéndolo.
    """
    user = await _user(session, user_id)
    user.objetivo_kcal = payload.kcal
    # Las kcal dicen cuánto y los macros cómo: se aceptan juntos, o el reparto
    # que compara Comida seguiría siendo el de otro objetivo. Sin peso no hay
    # reparto que hacer y se deja el que hubiera.
    kg = await _peso(session, user_id)
    macros = reparto_macros(kcal=payload.kcal, kg=kg)
    if macros:
        user.objetivo_proteina = macros["protein"]
        user.objetivo_grasa = macros["fat"]
        user.objetivo_hidratos = macros["carbs"]
    await session.commit()
    await session.refresh(user)
    return await _perfil(session, user)


async def _frozen_row(session: AsyncSession, user_id: int, day: date) -> DailyTarget | None:
    return (
        await session.execute(
            select(DailyTarget).where(
                DailyTarget.user_id == user_id, DailyTarget.log_date == day
            )
        )
    ).scalar_one_or_none()


async def read_target(session: AsyncSession, user_id: int, day: date, fallback: float | None):
    """El objetivo de ese día tal como lo diría `frozen_target`, **sin congelar
    nada**: para quien sólo lee (el MCP), que no debe dejar huella en la base."""
    fila = await _frozen_row(session, user_id, day)
    return fila.kcal if fila is not None else fallback


async def frozen_target(session: AsyncSession, user_id: int, day: date, fallback: float | None):
    """El objetivo de ese día: el congelado si lo hay, y si no se congela ahora.

    Se llama al leer el diario en la app. Un día que nunca se leyó y ya pasó
    **no** recibe fila: no hubo objetivo congelado, y escribirlo hacia atrás
    sería inventarse lo que aquel día decía la pantalla.
    """
    fila = await _frozen_row(session, user_id, day)
    if fila is not None:
        return fila.kcal
    if fallback is None or day != datetime.now(UTC).date():
        return fallback
    session.add(DailyTarget(user_id=user_id, log_date=day, kcal=fallback, source="manual"))
    await session.commit()
    return fallback
