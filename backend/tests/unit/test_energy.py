"""El motor de gasto activo (#431, docs/actividad.md §7).

Cifras a mano para 80 kg, para que cualquiera pueda rehacerlas: ACSM para andar
y correr (VO2 neto en ml/kg/min × kg × 5 kcal/L), Compendium 2024 para fuerza y
cardio ((MET − 1) × kg × horas). Todo neto sobre reposo, todo en rango.
"""

import pytest

from app.energy import (
    ENERGY_METHOD,
    Estimate,
    block_energy,
    blocks_energy,
    daily_expenditure,
    day_active,
    sets_session_energy,
    steps_energy,
)

KG = 80.0


def blk(kind, minutes, **kw):
    lo, hi = minutes if isinstance(minutes, tuple) else (minutes, minutes)
    return {
        "kind": kind,
        "minutes": (lo, hi),
        "speed_kmh": kw.get("speed"),
        "distance_km": kw.get("distance"),
        "incline_pct": kw.get("incline"),
        "intensity": kw.get("intensity"),
        "in_step_count": kw.get("in_steps"),
    }


def approx(estimate, low, high):
    assert estimate.low == pytest.approx(low, abs=0.5)
    assert estimate.high == pytest.approx(high, abs=0.5)


def test_the_method_is_versioned():
    assert ENERGY_METHOD == "energy/2"


def test_walking_uses_the_acsm_equation():
    e = block_energy(blk("walk", 15, speed=(5.0, 5.5), in_steps=False), KG)
    approx(e, 50.0, 55.0)
    assert e.method == "acsm_walk"


def test_running_by_intervals_is_a_range():
    e = block_energy(blk("run", 15, speed=(6.5, 8.5), in_steps=False), KG)
    approx(e, 130.0, 170.0)
    assert e.method == "acsm_run"


def test_incline_adds_its_vertical_work():
    approx(block_energy(blk("walk", 60, speed=(5.0, 5.0), incline=10, in_steps=False), KG), 560.0, 560.0)


def test_speed_can_come_from_distance():
    e = block_energy(blk("run", 30, distance=5.0, in_steps=False), KG)  # 10 km/h
    approx(e, 400.0, 400.0)
    assert "speed_from_distance" in e.assumptions


def test_walking_off_the_phone_costs_less_than_the_steps_constant_says():
    """ACSM a 5 km/h da 3,3 kcal/min; 100–130 pasos/min a 0,04 son 4–5,2. Con el
    móvil encima, andar no añade nada a sus pasos: el suelo y el techo son 0."""
    approx(block_energy(blk("walk", 15, speed=(5.0, 5.5), in_steps=True), KG), 0.0, 0.0)


def test_an_unknown_speed_is_assumed_and_said():
    e = block_energy(blk("walk", 30), KG)
    assert "speed_assumed" in e.assumptions
    assert e.low < e.high


def test_strength_without_intensity_takes_the_whole_compendium_range():
    e = block_energy(blk("strength", 15), KG)
    approx(e, 40.0, 100.0)  # MET 3,0–6,0
    assert e.method == "compendium_strength"


def test_strength_intensity_narrows_the_range():
    approx(block_energy(blk("strength", 60, intensity="high"), KG), 320.0, 400.0)  # MET 5–6


def test_cardio_without_intensity_is_wide():
    approx(block_energy(blk("cardio", (20, 30)), KG), 66.7, 320.0)  # MET 3,5–9,0


def test_a_treadmill_in_the_steps_only_adds_what_the_steps_do_not_cover():
    e = block_energy(blk("run", 15, speed=(8.0, 8.0), in_steps=True), KG)
    approx(e, 52.0, 70.0)  # 160 kcal menos 2.250–2.700 pasos a 0,04
    assert "already_in_steps" in e.assumptions


def test_an_unknown_overlap_is_a_range_not_a_sum():
    e = block_energy(blk("run", 15, speed=(8.0, 8.0)), KG)
    approx(e, 52.0, 160.0)
    assert "step_overlap_unknown" in e.assumptions


def test_a_block_off_the_phone_counts_whole():
    approx(block_energy(blk("run", 15, speed=(8.0, 8.0), in_steps=False), KG), 160.0, 160.0)


def test_without_weight_there_is_no_estimate():
    assert block_energy(blk("walk", 15, speed=(5.0, 5.0)), None) is None
    assert steps_energy(8000, None) is None


def test_steps_cost_what_targets_already_says():
    approx(steps_energy(8000, KG), 320.0, 320.0)


def test_a_session_timed_by_its_sets_is_strength_of_unknown_intensity():
    approx(sets_session_energy(40, KG), 106.7, 266.7)


def test_a_session_without_duration_is_unknown_not_45_minutes():
    assert sets_session_energy(None, KG) is None


# --- El día -------------------------------------------------------------------


def test_a_complete_day_adds_steps_and_sessions():
    day = day_active(
        steps=8000,
        sessions=[Estimate(100, 200, "x"), Estimate(50, 50, "y")],
        sessions_without_duration=0,
        kg=KG,
        finished=True,
    )
    approx(day.estimate, 470.0, 570.0)
    assert day.coverage == "complete"


def test_missing_steps_make_it_partial_and_a_floor():
    day = day_active(steps=None, sessions=[Estimate(100, 200, "x")], sessions_without_duration=0, kg=KG, finished=True)
    assert day.coverage == "partial"
    assert "steps_missing" in day.gaps
    approx(day.estimate, 100.0, 200.0)


def test_a_session_without_duration_makes_it_partial():
    day = day_active(steps=8000, sessions=[], sessions_without_duration=1, kg=KG, finished=True)
    assert day.coverage == "partial"
    assert "session_without_duration" in day.gaps


def test_today_is_never_complete():
    day = day_active(steps=3000, sessions=[], sessions_without_duration=0, kg=KG, finished=False)
    assert day.coverage == "partial"
    assert "day_not_finished" in day.gaps


def test_a_day_without_weight_has_no_estimate():
    day = day_active(steps=8000, sessions=[], sessions_without_duration=0, kg=None, finished=True)
    assert day.estimate is None and day.coverage == "none"
    assert "weight_missing" in day.gaps


# --- Gasto del día frente a gasto medio ----------------------------------------------


def test_measured_mean_moves_with_activity_above_the_usual():
    out = daily_expenditure(
        mean_kcal=2600, mean_source="measured", basal=None,
        active_day=Estimate(700, 800, "d"), active_mean=Estimate(450, 550, "m"),
        day_complete=True, baseline_days=20,
    )
    assert out.method == "mean_adjusted"
    approx(out.estimate, 2750.0, 2950.0)  # 2600 + (700−550 … 800−450)


def test_activity_below_the_usual_lowers_it():
    out = daily_expenditure(
        mean_kcal=2600, mean_source="measured", basal=None,
        active_day=Estimate(200, 200, "d"), active_mean=Estimate(500, 500, "m"),
        day_complete=True, baseline_days=20,
    )
    approx(out.estimate, 2300.0, 2300.0)


def test_the_activity_factor_mean_is_adjusted_the_same_way():
    out = daily_expenditure(
        mean_kcal=2400, mean_source="formula", basal=1700,
        active_day=Estimate(500, 500, "d"), active_mean=Estimate(500, 500, "m"),
        day_complete=True, baseline_days=20,
    )
    assert out.method == "mean_adjusted"
    approx(out.estimate, 2400.0, 2400.0)


def test_without_a_comparable_baseline_it_falls_to_sedentary_basal_plus_activity():
    out = daily_expenditure(
        mean_kcal=2600, mean_source="measured", basal=1700,
        active_day=Estimate(500, 600, "d"), active_mean=Estimate(500, 500, "m"),
        day_complete=True, baseline_days=5,
    )
    assert out.method == "basal_plus_active"
    approx(out.estimate, 2540.0, 2640.0)  # 1700 × 1,2 + actividad


def test_an_incomplete_day_has_no_daily_expenditure():
    out = daily_expenditure(
        mean_kcal=2600, mean_source="measured", basal=1700,
        active_day=Estimate(500, 600, "d"), active_mean=Estimate(500, 500, "m"),
        day_complete=False, baseline_days=20,
    )
    assert out.estimate is None
    assert "day_incomplete" in out.reasons


def test_nothing_to_go_on_is_unknown():
    out = daily_expenditure(
        mean_kcal=None, mean_source=None, basal=None,
        active_day=Estimate(500, 600, "d"), active_mean=None,
        day_complete=True, baseline_days=0,
    )
    assert out.estimate is None and out.method is None


# --- Pasos del día frente a bloques (#446, docs/energia-v2.md D1 y D2) ---------
#
# Un bloque con el móvil encima resta los pasos que el móvil contó en él, y esos
# no pueden ser más que los que el día tiene: el descuento sale de un único
# presupuesto, los pasos registrados, compartido por todos los bloques del día.

# Cinta: 27 min a 8 km/h y 1 %, 80 kg. ACSM: 0,2·133,3 + 0,9·133,3·0,01 = 27,87
# ml/kg/min → 11,15 kcal/min → 300,96 kcal. Su cadencia supondría 4.050–4.860 pasos.
CINTA = blk("run", 27, speed=(8.0, 8.0), incline=1, in_steps=True)
CINTA_KCAL = 300.96


def cinta_day(steps):
    (block,) = blocks_energy([CINTA], KG, steps)
    return block, day_active(steps=steps, sessions=[block], sessions_without_duration=0, kg=KG, finished=True)


def test_cinta_2127_deducts_only_the_steps_the_phone_counted():
    block, day = cinta_day(2127)
    approx(block, CINTA_KCAL - 85.08, CINTA_KCAL - 85.08)  # 2.127 pasos a 0,04
    approx(day.estimate, CINTA_KCAL, CINTA_KCAL)  # antes 192–224
    assert "steps_budget_capped" in block.assumptions
    assert day.coverage == "complete"


def test_cinta_with_zero_steps_counts_whole():
    block, day = cinta_day(0)
    approx(block, CINTA_KCAL, CINTA_KCAL)
    approx(day.estimate, CINTA_KCAL, CINTA_KCAL)  # antes 107–139
    assert day.coverage == "complete"


def test_cinta_without_steps_deducts_nothing_and_stays_partial():
    """Sin fila de pasos no hay pasos que restar: el bloque entero es un suelo
    honesto del día (pasos ≥ lo que el móvil contó del bloque)."""
    block, day = cinta_day(None)
    approx(block, CINTA_KCAL, CINTA_KCAL)
    assert "steps_unknown_not_deducted" in block.assumptions
    assert day.coverage == "partial" and "steps_missing" in day.gaps
    approx(day.estimate, CINTA_KCAL, CINTA_KCAL)


def test_plenty_of_steps_keep_the_cadence_deduction():
    block, day = cinta_day(10000)
    approx(block, CINTA_KCAL - 194.4, CINTA_KCAL - 162.0)  # 4.860 / 4.050 pasos
    assert "steps_budget_capped" not in block.assumptions
    approx(day.estimate, 400 + CINTA_KCAL - 194.4, 400 + CINTA_KCAL - 162.0)


# Dos paseos de 30 min a 5 km/h: 100 kcal cada uno; la cadencia supondría
# 3.000–3.900 pasos cada uno, 6.000–7.800 entre los dos. El día tuvo 4.000.
PASEO = blk("walk", 30, speed=(5.0, 5.0), in_steps=True)


def test_two_blocks_share_one_budget_of_steps():
    blocks = blocks_energy([PASEO, PASEO], KG, 4000)
    for b in blocks:
        approx(b, 20.0, 20.0)  # 2.000 pasos cada uno (80 kcal) de 100
    day = day_active(steps=4000, sessions=blocks, sessions_without_duration=0, kg=KG, finished=True)
    # Antes: 160 de pasos + 0 + 0. Lo descontado no pasa de los 4.000 pasos.
    approx(day.estimate, 200.0, 200.0)


def test_a_block_off_the_phone_does_not_take_from_the_budget():
    fuera = blk("run", 15, speed=(8.0, 8.0), in_steps=False)
    off, cinta = blocks_energy([fuera, CINTA], KG, 2127)
    approx(off, 160.0, 160.0)
    approx(cinta, CINTA_KCAL - 85.08, CINTA_KCAL - 85.08)


def test_unknown_overlap_only_lowers_the_floor_and_within_the_budget():
    nulo = blk("run", 27, speed=(8.0, 8.0), incline=1)
    (b,) = blocks_energy([nulo], KG, 2127)
    approx(b, CINTA_KCAL - 85.08, CINTA_KCAL)
    assert "step_overlap_unknown" in b.assumptions
    (b0,) = blocks_energy([nulo], KG, 0)
    approx(b0, CINTA_KCAL, CINTA_KCAL)


def test_unknown_overlap_shares_the_budget_with_known_blocks():
    nulo = blk("walk", 30, speed=(5.0, 5.0))
    a, b = blocks_energy([PASEO, nulo], KG, 3900)
    # El suelo de los dos reparte 3.900 pasos a medias: 1.950 cada uno (78 kcal).
    assert a.low == pytest.approx(22.0, abs=0.5) and b.low == pytest.approx(22.0, abs=0.5)
    assert b.high == pytest.approx(100.0, abs=0.5)  # sin descuento: quizá no los contó


def test_cardio_on_the_phone_with_zero_steps_counts_whole():
    (b,) = blocks_energy([blk("cardio", 30, intensity="moderate", in_steps=True)], KG, 0)
    approx(b, 160.0, 232.0)  # MET 5,0–6,8


def test_cardio_on_the_phone_deducts_no_more_than_the_steps():
    (b,) = blocks_energy([blk("cardio", 30, intensity="moderate", in_steps=True)], KG, 1000)
    approx(b, 120.0, 232.0)  # el suelo baja como mucho 1.000 pasos (40 kcal)
    (b,) = blocks_energy([blk("cardio", 30, intensity="moderate", in_steps=True)], KG, 20000)
    approx(b, 0.0, 232.0)  # con pasos de sobra, como antes: el suelo a 0


def test_the_block_alone_still_assumes_its_cadence():
    """Sin el día delante, `block_energy` supone que el móvil contó lo que dice
    la cadencia: es la vista del bloque, no la del día."""
    assert blocks_energy([CINTA], KG, None)[0] != block_energy(CINTA, KG)
    approx(block_energy(CINTA, KG), CINTA_KCAL - 194.4, CINTA_KCAL - 162.0)


def test_without_weight_the_blocks_are_unknown():
    assert blocks_energy([CINTA, PASEO], None, 2000) == [None, None]


MIXTO = [
    PASEO,
    CINTA,
    blk("walk", (10, 20), speed=(4.0, 6.0)),
    blk("run", 12, speed=(7.0, 11.0), in_steps=False),
    blk("cardio", 20, in_steps=True),
    blk("strength", 15),
]


@pytest.mark.parametrize("blocks", [[CINTA], [PASEO, PASEO], MIXTO])
def test_more_steps_never_lower_the_day_and_ranges_stay_valid(blocks):
    """Monotonía: un paso más nunca baja el día, y nunca sube más de lo que vale
    ese paso (no se cuenta dos veces). Y siempre low ≤ high."""
    previous = None
    for steps in range(0, 20001, 250):
        parts = blocks_energy(blocks, KG, steps)
        for p in parts:
            assert 0 <= p.low <= p.high
        day = day_active(steps=steps, sessions=parts, sessions_without_duration=0, kg=KG, finished=True).estimate
        if previous is not None:
            assert day.low >= previous.low - 1e-9 and day.high >= previous.high - 1e-9
            assert day.low - previous.low <= 250 * 0.0005 * KG + 1e-9
            assert day.high - previous.high <= 250 * 0.0005 * KG + 1e-9
        previous = day


def test_the_day_deducts_at_most_the_steps_it_had():
    for steps in (0, 1000, 2127, 5000):
        parts = blocks_energy(MIXTO, KG, steps)
        whole = blocks_energy(MIXTO, KG, 0)
        deducted_max = sum(w.low - p.low for w, p in zip(whole, parts))
        deducted_min = sum(w.high - p.high for w, p in zip(whole, parts))
        assert deducted_max <= steps * 0.0005 * KG + 1e-9
        assert deducted_min <= steps * 0.0005 * KG + 1e-9
