"""El gasto medido sobre el histórico (#447), con datos sintéticos.

Usuario de prueba, 80 kg, nunca datos reales (`docs/energia-v2.md` §6).
"""

import asyncio
from datetime import UTC, date, datetime, timedelta

import pytest

from app.auth import hash_password
from app.models import BodyWeight, LogEntry, User
from app.routers.targets import VENTANA, _dias_medibles, gasto_medio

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
