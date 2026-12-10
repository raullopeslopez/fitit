"""El gasto medido sobre el histórico (#447), con datos sintéticos.

Usuario de prueba, 80 kg, nunca datos reales (`docs/energia-v2.md` §6).
"""

import asyncio
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import time_machine

from app.auth import hash_password
from app.models import (
    ActivityBlock,
    BodyWeight,
    Day,
    Exercise,
    LogEntry,
    Plan,
    PlanEntry,
    SetEntry,
    User,
    Workout,
)
from app.routers.targets import (
    VENTANA,
    _dias_medibles,
    _entreno_kcal_dia,
    _peso,
    gasto_medio,
    hoy_civil,
    hoy_comida,
)

COMIDAS = ("desayuno", "comida", "cena", "snack")


def _run(sessionmaker, fn):
    async def _go():
        async with sessionmaker() as session:
            return await fn(session)

    return asyncio.run(_go())


def _usuario(sessionmaker) -> int:
    async def _crear(session):
        user = User(
            username="sintetico",
            password_hash=hash_password("x"),
            sex="male",
            height_cm=178,
            birth_year=date.today().year - 35,
        )
        session.add(user)
        await session.commit()
        return user.id

    return _run(sessionmaker, _crear)


def _entrada(user_id, dia, slot, kcal):
    return LogEntry(
        user_id=user_id,
        logged_at=datetime(dia.year, dia.month, dia.day, 12, tzinfo=UTC),
        log_date=dia,
        meal_slot=slot,
        food_name_snapshot="sintético",
        grams=100,
        kcal=kcal,
    )


def _sembrar(sessionmaker, filas):
    async def _go(session):
        session.add_all(filas)
        await session.commit()

    _run(sessionmaker, _go)


def _media_con_null(sessionmaker, user_id, hoy):
    """Fixture `media_con_null`: 20 días de 2600 kcal en cuatro comidas, y en
    cinco de ellos el snack se apuntó sin kcal (desconocidas, no cero)."""
    filas = []
    con_null = {3, 6, 9, 12, 15}
    for atras in range(1, 21):
        dia = hoy - timedelta(days=atras)
        for slot in COMIDAS:
            desconocida = atras in con_null and slot == "snack"
            filas.append(_entrada(user_id, dia, slot, None if desconocida else 650))
    # Peso plano: dos pesadas en cada extremo, para que cada mitad tenga tendencia.
    for atras in (20, 19, 1, 0):
        filas.append(BodyWeight(user_id=user_id, measured_on=hoy - timedelta(days=atras), kg=80))
    _sembrar(sessionmaker, filas)
    return con_null


def test_un_dia_con_kcal_desconocidas_no_cuenta_para_el_gasto_medido(db_sessionmaker):
    hoy = date.today()
    user_id = _usuario(db_sessionmaker)
    con_null = _media_con_null(db_sessionmaker, user_id, hoy)

    kcal, a_medias = _run(
        db_sessionmaker,
        lambda s: _dias_medibles(s, user_id, hoy - timedelta(days=VENTANA)),
    )

    # Los cinco días con un snack sin medir salen, como los días a medias…
    assert len(kcal) == 20 - len(con_null)
    assert a_medias == len(con_null)
    # …y ninguno entra contando esa entrada como 0.
    assert all(k == pytest.approx(2600) for k in kcal)


def test_el_gasto_medido_no_sale_sesgado_a_la_baja_por_un_null(db_sessionmaker):
    hoy = date.today()
    user_id = _usuario(db_sessionmaker)
    _media_con_null(db_sessionmaker, user_id, hoy)

    async def _gasto(session):
        user = await session.get(User, user_id)
        return await gasto_medio(session, user, 80)

    gasto = _run(db_sessionmaker, _gasto)
    assert gasto.source == "measured"
    assert gasto.kcal == pytest.approx(2600)


# ── D4: «hoy» es el día alimentario de Madrid, no la fecha UTC del servidor ──

MADRID = ZoneInfo("Europe/Madrid")


def _dia_entero(user_id, dia, kcal=2600):
    return [_entrada(user_id, dia, slot, kcal / 4) for slot in COMIDAS]


@pytest.mark.parametrize(
    ("hora", "minuto", "dias_que_cuentan"),
    [
        # A las 03:59 del 10 todavía es el día alimentario del 9: está sin
        # terminar y no cuenta. La fecha UTC ya dice 10 y lo contaba.
        (3, 59, 1),
        # A las 04:00 el 9 ya terminó y entra.
        (4, 0, 2),
    ],
)
def test_el_dia_en_curso_corta_a_las_cuatro_de_madrid(
    db_sessionmaker, hora, minuto, dias_que_cuentan
):
    user_id = _usuario(db_sessionmaker)
    _sembrar(
        db_sessionmaker,
        _dia_entero(user_id, date(2026, 3, 8)) + _dia_entero(user_id, date(2026, 3, 9)),
    )
    ahora = datetime(2026, 3, 10, hora, minuto, tzinfo=MADRID)
    with time_machine.travel(ahora, tick=False):
        kcal, _ = _run(
            db_sessionmaker,
            lambda s: _dias_medibles(s, user_id, date(2026, 3, 10) - timedelta(days=VENTANA)),
        )
    assert len(kcal) == dias_que_cuentan


@pytest.mark.parametrize(
    ("ahora", "esperado"),
    [
        (datetime(2026, 3, 10, 3, 59, tzinfo=MADRID), date(2026, 3, 9)),
        (datetime(2026, 3, 10, 4, 0, tzinfo=MADRID), date(2026, 3, 10)),
        # Las dos noches de cambio de hora: el corte sigue siendo el de la pared.
        (datetime(2026, 3, 29, 3, 59, tzinfo=MADRID), date(2026, 3, 28)),
        (datetime(2026, 3, 29, 4, 0, tzinfo=MADRID), date(2026, 3, 29)),
        (datetime(2026, 10, 25, 3, 59, tzinfo=MADRID), date(2026, 10, 24)),
        (datetime(2026, 10, 25, 4, 0, tzinfo=MADRID), date(2026, 10, 25)),
        # Las 00:30 de Madrid son las 22:30 UTC del día anterior: sigue siendo
        # el día alimentario de la cena de la víspera.
        (datetime(2026, 7, 1, 0, 30, tzinfo=MADRID), date(2026, 6, 30)),
    ],
)
def test_hoy_es_el_dia_alimentario_de_madrid(ahora, esperado):
    with time_machine.travel(ahora, tick=False):
        assert hoy_comida() == esperado


# ── D5: el gasto dice qué peso usó, cómo y de cuándo ──


def _gasto_con_peso(sessionmaker, user_id):
    async def _go(session):
        user = await session.get(User, user_id)
        return await gasto_medio(session, user, await _peso(session, user_id))

    return _run(sessionmaker, _go)


def _pesadas(sessionmaker, user_id, *pares):
    hoy = date.today()
    _sembrar(
        sessionmaker,
        [
            BodyWeight(user_id=user_id, measured_on=hoy - timedelta(days=atras), kg=kg)
            for atras, kg in pares
        ],
    )


def test_con_una_sola_pesada_el_gasto_dice_que_uso_la_ultima(db_sessionmaker):
    user_id = _usuario(db_sessionmaker)
    _pesadas(db_sessionmaker, user_id, (3, 80))

    gasto = _gasto_con_peso(db_sessionmaker, user_id)

    assert gasto.source == "formula"
    assert gasto.weight_kg == 80
    assert gasto.weight_basis == "last"
    assert gasto.weight_date == date.today() - timedelta(days=3)


def test_con_varias_pesadas_el_gasto_dice_que_uso_la_tendencia(db_sessionmaker):
    user_id = _usuario(db_sessionmaker)
    _pesadas(db_sessionmaker, user_id, (5, 81), (2, 79))

    gasto = _gasto_con_peso(db_sessionmaker, user_id)

    assert gasto.weight_kg == 80
    assert gasto.weight_basis == "trend"
    # La fecha es la de la pesada más reciente en la que se apoya.
    assert gasto.weight_date == date.today() - timedelta(days=2)


def test_el_gasto_medido_tambien_dice_su_peso(db_sessionmaker):
    hoy = date.today()
    user_id = _usuario(db_sessionmaker)
    _media_con_null(db_sessionmaker, user_id, hoy)

    gasto = _gasto_con_peso(db_sessionmaker, user_id)

    assert gasto.source == "measured"
    assert gasto.weight_kg == 80
    assert gasto.weight_basis == "trend"
    assert gasto.weight_date == hoy


def test_sin_pesadas_el_gasto_no_inventa_peso(db_sessionmaker):
    user_id = _usuario(db_sessionmaker)

    gasto = _gasto_con_peso(db_sessionmaker, user_id)

    assert gasto.kcal is None
    assert (gasto.weight_kg, gasto.weight_basis, gasto.weight_date) == (None, None, None)


def test_un_peso_que_no_es_el_de_las_pesadas_no_se_atribuye_a_ellas(db_sessionmaker):
    """`gasto_medio` recibe el peso de quien llama. Si no es el de `_peso`, no
    se le pone una base ni una fecha que no son suyas."""
    user_id = _usuario(db_sessionmaker)
    _pesadas(db_sessionmaker, user_id, (3, 80))

    async def _go(session):
        user = await session.get(User, user_id)
        return await gasto_medio(session, user, 90)

    gasto = _run(db_sessionmaker, _go)
    assert (gasto.weight_kg, gasto.weight_basis, gasto.weight_date) == (90, None, None)


# ── Sesiones con bloques: cada sesión cuenta una vez en el entreno de la fórmula ──


def _sesion(sessionmaker, user_id, dia, *, series: bool, bloques: int):
    async def _go(session):
        ejercicio = Exercise(user_id=user_id, name="Sentadilla")
        d = Day(user_id=user_id, date=dia)
        session.add_all([ejercicio, d])
        await session.flush()
        w = Workout(day_id=d.id)
        session.add(w)
        await session.flush()
        if series:
            inicio = datetime(dia.year, dia.month, dia.day, 10, tzinfo=UTC)
            for i in range(4):
                session.add(
                    SetEntry(
                        workout_id=w.id,
                        exercise_id=ejercicio.id,
                        set_index=i,
                        reps=5,
                        weight=100,
                        created_at=inicio + timedelta(minutes=5 * i),
                    )
                )
        for i in range(bloques):
            session.add(
                ActivityBlock(
                    workout_id=w.id,
                    position=i,
                    kind="strength",
                    duration_min_s=1800,
                    duration_max_s=1800,
                    duration_exact=True,
                )
            )
        await session.commit()

    _run(sessionmaker, _go)


def _entreno(sessionmaker, user_id):
    return _run(sessionmaker, lambda s: _entreno_kcal_dia(s, user_id, 80))


def test_una_sesion_con_series_y_bloques_cuenta_una_vez(db_sessionmaker):
    ayer = hoy_civil() - timedelta(days=1)
    solo_series = _usuario(db_sessionmaker)
    _sesion(db_sessionmaker, solo_series, ayer, series=True, bloques=0)

    async def _otro(session):
        user = User(username="sintetico-2", password_hash="x")
        session.add(user)
        await session.commit()
        return user.id

    mixta = _run(db_sessionmaker, _otro)
    _sesion(db_sessionmaker, mixta, ayer, series=True, bloques=2)

    assert _entreno(db_sessionmaker, solo_series) > 0
    # Los bloques no multiplican las filas de las series: la misma sesión, la
    # misma cifra.
    assert _entreno(db_sessionmaker, mixta) == pytest.approx(
        _entreno(db_sessionmaker, solo_series)
    )


# ── Un «no sé» del plan saca el día del gasto medido (2026-12-10, #443/#448) ──


def _plan(user_id, estados_por_dia):
    primero = min(estados_por_dia)
    plan = Plan(user_id=user_id, week_start=primero - timedelta(days=primero.weekday()), seed=1)
    plan.entries = [
        PlanEntry(log_date=dia, slot=slot, status=estado)
        for dia, estados in estados_por_dia.items()
        for slot, estado in zip(COMIDAS, estados, strict=True)
    ]
    return plan


def test_un_no_se_del_plan_saca_el_dia_aunque_tenga_cuatro_comidas(db_sessionmaker):
    """Fixture `cuatro_con_hueco`: cuatro comidas apuntadas, pero el plan dice
    que de una no se sabe. El balance ya no lo da por cerrado; el gasto medido
    tampoco puede contarlo como un día entero."""
    hoy = hoy_comida()
    user_id = _usuario(db_sessionmaker)
    con_no_se = hoy - timedelta(days=2)
    todo_dicho = hoy - timedelta(days=3)
    _sembrar(
        db_sessionmaker,
        _dia_entero(user_id, con_no_se)
        + _dia_entero(user_id, todo_dicho)
        + [
            _plan(
                user_id,
                {
                    con_no_se: ["done", "done", "unknown", "done"],
                    todo_dicho: ["done", "done", "out", "done"],
                },
            )
        ],
    )

    kcal, a_medias = _run(
        db_sessionmaker,
        lambda s: _dias_medibles(s, user_id, hoy - timedelta(days=VENTANA)),
    )

    # Sólo cuenta el día con el plan entero dicho; el del «no sé», a medias.
    assert kcal == [pytest.approx(2600)]
    assert a_medias == 1


# R1 (#450): el gasto habitual usa la misma política de peso que el motor de
# actividad (`WEIGHT_MAX_AGE`, 30 días). Decidido el 2026-12-10.


def test_una_pesada_de_hace_mas_de_treinta_dias_no_da_peso(db_sessionmaker):
    user_id = _usuario(db_sessionmaker)
    _pesadas(db_sessionmaker, user_id, (31, 80))

    gasto = _gasto_con_peso(db_sessionmaker, user_id)

    assert (gasto.weight_kg, gasto.weight_basis, gasto.weight_date) == (None, None, None)


def test_una_pesada_de_hace_treinta_dias_todavia_vale(db_sessionmaker):
    user_id = _usuario(db_sessionmaker)
    _pesadas(db_sessionmaker, user_id, (30, 80))

    gasto = _gasto_con_peso(db_sessionmaker, user_id)

    assert gasto.weight_kg == 80
    assert gasto.weight_date == date.today() - timedelta(days=30)


def test_la_tendencia_no_arrastra_pesadas_viejas(db_sessionmaker):
    user_id = _usuario(db_sessionmaker)
    _pesadas(db_sessionmaker, user_id, (60, 90), (40, 88), (2, 79))

    gasto = _gasto_con_peso(db_sessionmaker, user_id)

    # Sólo queda la de hace 2 días: es «la última», no una tendencia con las de 90 y 88.
    assert gasto.weight_kg == 79
    assert gasto.weight_basis == "last"
