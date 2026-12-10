"""El gasto medido sobre el histórico (#447), con datos sintéticos.

Usuario de prueba, 80 kg, nunca datos reales (`docs/energia-v2.md` §6).
"""

import asyncio
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import time_machine

from app.auth import hash_password
from app.models import BodyWeight, LogEntry, User
from app.routers.targets import (
    VENTANA,
    _dias_medibles,
    _peso,
    gasto_medio,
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
