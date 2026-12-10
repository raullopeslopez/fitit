"""Integridad, exhaustividad y cierre del día alimentario, por separado (#448).

Fixtures de `docs/energia-v2.md` §6, política B (§7, decisión 2). Todo
inventado: ningún dato real.
"""

from dataclasses import FrozenInstanceError

import pytest

from app.intake_completeness import IntakeCompleteness, intake_completeness
from app.targets import COMIDAS_MINIMAS


def _dia(**kw):
    datos = dict(
        meals_logged=3,
        plan_meals=0,
        plan_said=0,
        plan_unknown=0,
        week_answered_no=False,
        unknown_kcal=0,
        day_finished=True,
    )
    datos.update(kw)
    return intake_completeness(**datos)


def test_dos_comidas_dichas_cierra_declarado():
    r = _dia(meals_logged=2, plan_meals=3, plan_said=3)
    assert r.integrity is True
    assert r.exhaustive is True
    assert r.finished is True
    assert r.completeness == "declared"
    assert r.closed_for_balance is True
    assert r.reasons == ()


def test_cuatro_con_hueco_no_cierra():
    """Un «no sé» del plan es un hueco declarado: cuatro comidas no lo tapan."""
    r = _dia(meals_logged=4, plan_meals=4, plan_said=4, plan_unknown=1)
    assert r.integrity is True
    assert r.exhaustive is False
    assert r.completeness == "unknown"
    assert r.closed_for_balance is False
    assert r.reasons == ("plan_meal_unknown",)


def test_kcal_desconocida_rompe_la_integridad_y_nada_mas():
    r = _dia(meals_logged=2, plan_meals=3, plan_said=3, unknown_kcal=1)
    assert r.integrity is False
    assert r.exhaustive is True
    assert r.completeness == "declared"
    assert r.closed_for_balance is False
    assert r.reasons == ("intake_has_unknown_kcal",)


def test_dia_abierto_no_cierra_aunque_este_todo_dicho():
    r = _dia(meals_logged=2, plan_meals=3, plan_said=3, day_finished=False)
    assert r.finished is False
    assert r.exhaustive is True
    assert r.closed_for_balance is False
    assert r.reasons == ("day_open",)


@pytest.mark.parametrize(
    "kw", [dict(meals_logged=4), dict(meals_logged=2, plan_meals=3, plan_said=3)]
)
def test_semana_respondida_no_nunca_es_exhaustiva(kw):
    r = _dia(week_answered_no=True, **kw)
    assert r.exhaustive is False
    assert r.completeness == "unknown"
    assert r.closed_for_balance is False
    assert r.reasons == ("week_answered_no",)


def test_sin_plan_tres_comidas_se_infiere():
    r = _dia(meals_logged=COMIDAS_MINIMAS)
    assert r.exhaustive is True
    assert r.completeness == "inferred_from_meals"
    assert r.closed_for_balance is True
    assert r.reasons == ()


def test_sin_plan_dos_comidas_es_desconocido():
    r = _dia(meals_logged=COMIDAS_MINIMAS - 1)
    assert r.exhaustive is False
    assert r.completeness == "unknown"
    assert r.closed_for_balance is False
    assert r.reasons == ("too_few_meals",)


def test_plan_a_medio_decir_con_tres_comidas_se_infiere_como_dias_medibles():
    """Lo que hace `_dias_medibles`: el plan a medio decir no resta, cae a las
    tres comidas («una puerta más, nunca menos días»)."""
    r = _dia(meals_logged=3, plan_meals=4, plan_said=1)
    assert r.exhaustive is True
    assert r.completeness == "inferred_from_meals"
    assert r.closed_for_balance is True


def test_plan_a_medio_decir_con_dos_comidas_no_cierra():
    r = _dia(meals_logged=2, plan_meals=4, plan_said=1)
    assert r.exhaustive is False
    assert r.completeness == "unknown"
    assert r.reasons == ("too_few_meals",)


def test_sin_entradas_no_cierra_aunque_el_plan_este_dicho():
    """Como `_dias_medibles`: un día sin filas en el diario no tiene suma."""
    r = _dia(meals_logged=0, plan_meals=3, plan_said=3)
    assert r.exhaustive is True
    assert r.closed_for_balance is False
    assert r.reasons == ("no_entries",)


def test_las_razones_se_acumulan_en_orden_estable():
    r = _dia(meals_logged=1, unknown_kcal=2, day_finished=False)
    assert r.reasons == ("day_open", "intake_has_unknown_kcal", "too_few_meals")


def test_el_resultado_es_inmutable():
    r = _dia()
    assert isinstance(r, IntakeCompleteness)
    with pytest.raises(FrozenInstanceError):
        r.closed_for_balance = False


@pytest.mark.parametrize(
    "kw",
    [
        dict(meals_logged=-1),
        dict(unknown_kcal=-1),
        dict(plan_meals=2, plan_said=3),
        dict(plan_meals=3, plan_said=1, plan_unknown=2),
    ],
)
def test_datos_imposibles_se_rechazan(kw):
    with pytest.raises(ValueError):
        _dia(**kw)


def test_entradas_sin_comida_no_son_un_dia_vacio():
    # `meal_slot` nulo: hay entradas, aunque no sumen comidas. No es «no_entries»,
    # y sin plan que lo diga tampoco cierra: faltan comidas.
    r = intake_completeness(
        meals_logged=0,
        plan_meals=0,
        plan_said=0,
        plan_unknown=0,
        week_answered_no=False,
        unknown_kcal=0,
        day_finished=True,
        has_entries=True,
    )
    assert r.reasons == ("too_few_meals",)
    assert not r.closed_for_balance
