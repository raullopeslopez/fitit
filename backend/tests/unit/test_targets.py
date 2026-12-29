"""La derivación del objetivo, sin base de datos de por medio.

Los escenarios fijan lo que se ve desde fuera; esto fija los bordes, que es
donde una estimación se convierte en una cifra que nadie puede desmentir.
"""


import pytest

from app.targets import (
    KCAL_PER_KG,
    factor_actividad,
    gasto_medido,
    gasto_por_formula,
    mifflin,
)


def test_mifflin_hombre_y_mujer_no_dan_lo_mismo():
    hombre = mifflin(sex="male", kg=78, cm=178, age=35)
    mujer = mifflin(sex="female", kg=78, cm=178, age=35)
    assert hombre - mujer == pytest.approx(166)


def test_el_factor_sale_de_lo_que_la_app_ya_sabe():
    """Los días que entrenas, no un «nivel de actividad» que rellena el usuario."""
    assert factor_actividad(0) < factor_actividad(2) < factor_actividad(4) < factor_actividad(6)


def test_sin_los_datos_del_cuerpo_se_dice_que_falta_en_vez_de_estimar():
    gasto = gasto_por_formula(sex=None, kg=78, cm=None, age=35, dias_entreno=3)
    assert gasto.kcal is None
    assert set(gasto.missing) == {"altura", "sexo"}


def test_medir_necesita_ventana_suficiente():
    """Menos de dos semanas mide el agua de la semana, no el gasto."""
    assert gasto_medido(kcal_por_dia=[2500] * 5, dias=5, delta_kg=0) is None


def test_sin_pesadas_no_hay_medicion():
    assert gasto_medido(kcal_por_dia=[2500] * 20, dias=20, delta_kg=None) is None


def test_comer_lo_mismo_sin_moverse_es_tu_mantenimiento():
    gasto = gasto_medido(kcal_por_dia=[2600] * 21, dias=21, delta_kg=0)
    assert gasto.kcal == 2600
    assert gasto.source == "measured"


def test_bajar_de_peso_significa_que_gastas_mas_de_lo_que_comias():
    gasto = gasto_medido(kcal_por_dia=[2000] * 21, dias=21, delta_kg=-1)
    assert gasto.kcal == round(2000 + KCAL_PER_KG / 21, 0)


def test_subir_significa_lo_contrario():
    gasto = gasto_medido(kcal_por_dia=[3000] * 21, dias=21, delta_kg=1)
    assert gasto.kcal < 3000
