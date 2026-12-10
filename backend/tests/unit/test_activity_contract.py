"""El contrato de actividad resumida (#428, docs/actividad.md).

Lo que se fija aquí es lo que el contrato **deja decir** y lo que **no deja
inventar**: una sesión mixta cabe sin repeticiones ni cargas, desconocido no es
cero, y un rango es un rango (no un número con decimales falsos).
"""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.activity import (
    ACTIVITY_CONTRACT,
    ActivityBlockIn,
    ActivitySessionIn,
    activity_date,
    weight_on,
)

MADRID = ZoneInfo("Europe/Madrid")


def _mixta():
    """«Ayer hice 15 minutos de fuerza de pierna, 15 andando a 5–5,5 km/h y 15
    corriendo alternando 6,5–8,5 km/h»."""
    return ActivitySessionIn(
        day=date(2026, 12, 9),
        blocks=[
            {"kind": "strength", "label": "fuerza de pierna", "minutes": 15},
            {"kind": "walk", "minutes": 15, "speed_kmh": [5, 5.5]},
            {"kind": "run", "minutes": 15, "speed_kmh": [6.5, 8.5], "label": "alternando"},
        ],
    )


def test_the_contract_is_versioned():
    assert ACTIVITY_CONTRACT == "activity/1"


def test_a_mixed_session_fits_without_reps_or_loads():
    sesion = _mixta()
    assert [b.kind for b in sesion.blocks] == ["strength", "walk", "run"]
    assert sesion.total_minutes() == (45, 45)
    # Nada en un bloque habla de series: no hay dónde inventarlas.
    assert not {"reps", "weight", "sets", "kcal"} & set(ActivityBlockIn.model_fields)


def test_unknown_stays_unknown_not_zero():
    bloque = _mixta().blocks[0]
    assert bloque.speed_kmh is None
    assert bloque.distance_km is None
    assert bloque.incline_pct is None
    assert bloque.intensity is None
    assert bloque.in_step_count is None


def test_a_single_speed_is_a_range_of_one():
    bloque = ActivityBlockIn(kind="walk", minutes=20, speed_kmh=5)
    assert bloque.speed_kmh == (5.0, 5.0)


def test_a_duration_range_is_estimated():
    bloque = ActivityBlockIn(kind="cardio", minutes=[20, 30])
    assert bloque.minutes == (20, 30)
    assert bloque.duration_exact is False


def test_a_single_duration_is_exact_unless_said_otherwise():
    assert ActivityBlockIn(kind="walk", minutes=15).duration_exact is True
    assert ActivityBlockIn(kind="walk", minutes=15, duration_exact=False).duration_exact is False


def test_a_range_cannot_claim_to_be_exact():
    with pytest.raises(ValidationError):
        ActivityBlockIn(kind="walk", minutes=[10, 20], duration_exact=True)


@pytest.mark.parametrize(
    "campos",
    [
        {"minutes": 0},
        {"minutes": [20, 10]},
        {"minutes": 15, "speed_kmh": [8, 6]},
        {"minutes": 15, "speed_kmh": 0},
        {"minutes": 15, "distance_km": 0},
        {"minutes": 15, "incline_pct": 40},
        {"minutes": 15, "intensity": "brutal"},
        {"minutes": 15, "kcal": 300},
        {"minutes": 15, "reps": 10},
        {"minutes": 60 * 13},
    ],
)
def test_what_the_contract_refuses(campos):
    with pytest.raises(ValidationError):
        ActivityBlockIn(kind="walk", **campos)


def test_strength_has_no_speed_or_distance():
    with pytest.raises(ValidationError):
        ActivityBlockIn(kind="strength", minutes=15, speed_kmh=5)
    with pytest.raises(ValidationError):
        ActivityBlockIn(kind="strength", minutes=15, distance_km=2)


def test_unknown_kinds_are_refused():
    with pytest.raises(ValidationError):
        ActivityBlockIn(kind="yoga", minutes=15)


def test_a_session_needs_at_least_one_block():
    with pytest.raises(ValidationError):
        ActivitySessionIn(day=date(2026, 12, 9), blocks=[])


# --- Fecha civil -------------------------------------------------------------
# La actividad va por día civil de Madrid, sin el corte de las 04:00 del diario
# de comida (igual que pasos y peso). Lo que se prueba es el reloj de la pared.


@pytest.mark.parametrize(
    ("instante", "dia"),
    [
        # 23:30 en Madrid (invierno, UTC+1) sigue siendo ese día.
        (datetime(2026, 12, 9, 22, 30, tzinfo=UTC), date(2026, 12, 9)),
        # 00:30 en Madrid ya es el día siguiente, aunque en UTC no lo sea.
        (datetime(2026, 12, 9, 23, 30, tzinfo=UTC), date(2026, 12, 10)),
        # 02:30 de madrugada: para la comida sería «ayer», para la actividad no.
        (datetime(2026, 12, 10, 1, 30, tzinfo=UTC), date(2026, 12, 10)),
        # Verano (UTC+2): 23:30 UTC ya son las 01:30 del día siguiente.
        (datetime(2026, 7, 1, 23, 30, tzinfo=UTC), date(2026, 7, 2)),
        # Noche del cambio de hora de octubre: 00:30 UTC = 02:30 CEST.
        (datetime(2026, 10, 25, 0, 30, tzinfo=UTC), date(2026, 10, 25)),
        # Noche del cambio de marzo: 22:59 UTC del 28 = 23:59 CET del 28.
        (datetime(2026, 3, 28, 22, 59, tzinfo=UTC), date(2026, 3, 28)),
        (datetime(2026, 3, 28, 23, 1, tzinfo=UTC), date(2026, 3, 29)),
    ],
)
def test_activity_date_is_the_madrid_calendar_day(instante, dia):
    assert activity_date(instante) == dia


def test_activity_date_ignores_the_food_cut():
    """La misma madrugada da dos días distintos a propósito: la cena de la 01:00
    es de ayer, el paseo de la 01:00 es de hoy."""
    from app.nutrition import food_log_date

    instante = datetime(2026, 12, 10, 1, 0, tzinfo=MADRID)
    assert food_log_date(instante) == date(2026, 12, 9)
    assert activity_date(instante) == date(2026, 12, 10)


# --- Peso a fecha --------------------------------------------------------------


def test_weight_on_takes_the_last_weighing_before_or_on_the_day():
    pesadas = [(date(2026, 11, 1), 82.0), (date(2026, 12, 1), 80.0), (date(2026, 12, 20), 79.0)]
    assert weight_on(pesadas, date(2026, 12, 9)) == (80.0, date(2026, 12, 1))
    assert weight_on(pesadas, date(2026, 12, 1)) == (80.0, date(2026, 12, 1))


def test_weight_on_never_uses_the_future():
    pesadas = [(date(2026, 12, 20), 79.0)]
    assert weight_on(pesadas, date(2026, 12, 9)) is None


def test_weight_on_does_not_reach_too_far_back():
    pesadas = [(date(2026, 1, 1), 85.0)]
    assert weight_on(pesadas, date(2026, 12, 9)) is None
