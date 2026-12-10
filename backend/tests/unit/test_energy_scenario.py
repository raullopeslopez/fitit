"""Escenario condicional: ingesta − gasto habitual (#445, `docs/energia-v2.md` §2)."""

from __future__ import annotations

import pytest

from app.energy_scenario import Scenario, round10, scenario
from tests.sinteticos_energia import ESCENARIO

BASE = ESCENARIO["antes_de_cenar"]["kwargs"]


def _s(**cambios) -> Scenario:
    return scenario(**{**BASE, **cambios})


def test_ejemplo_de_la_epica():
    s = _s()
    assert s.kind == "intake_minus_habitual"
    assert s.kcal == -1090  # 1823 − 2910 = −1087
    assert s.intake_kcal == 1823
    assert s.reference_kcal == 2910
    assert s.reference_source == "measured"
    assert s.reference_limitations == []
    assert s.target_remaining_kcal == 746
    assert s.day_status == "open"
    assert s.assumptions == ["intake_as_recorded", "habitual_expenditure", "activity_not_added"]
    assert s.unknown_reasons == []


def test_forma_json_del_contrato():
    assert set(_s().model_dump()) == {
        "kind", "kcal", "intake_kcal", "reference_kcal", "reference_source",
        "reference_limitations", "target_remaining_kcal", "day_status",
        "assumptions", "unknown_reasons",
    }


@pytest.mark.parametrize("nombre", sorted(ESCENARIO))
def test_fixtures_sinteticos(nombre):
    fx = ESCENARIO[nombre]
    s = scenario(**fx["kwargs"])
    for campo, valor in fx["espera"].items():
        assert getattr(s, campo) == valor, campo


def test_dia_cerrado_tambien_sale():
    s = _s(day_open=False)
    assert s.day_status == "closed"
    assert s.kcal == -1090


def test_signo_positivo_es_por_encima_del_habitual():
    assert _s(intake_kcal=3200.0).kcal == 290
    assert _s(intake_kcal=2910.0).kcal == 0


def test_sin_entradas_no_es_cero_comido():
    s = _s(intake_kcal=None, has_entries=False)
    assert s.kcal is None
    assert s.intake_kcal is None
    assert s.target_remaining_kcal is None
    assert s.unknown_reasons == ["no_entries"]
    # Aunque llegue un 0 sin entradas, sigue sin ser «0 comido».
    s = _s(intake_kcal=0.0, has_entries=False)
    assert s.kcal is None
    assert s.intake_kcal is None


def test_kcal_desconocida_no_es_un_suelo():
    s = _s(unknown_kcal=2)
    assert s.kcal is None
    assert s.unknown_reasons == ["intake_has_unknown_kcal"]
    assert s.target_remaining_kcal is None
    assert s.intake_kcal == 1823  # lo registrado, como energy.intake_kcal


def test_entradas_todas_sin_kcal_no_son_sin_entradas():
    s = _s(intake_kcal=None, unknown_kcal=2)
    assert s.kcal is None
    assert s.unknown_reasons == ["intake_has_unknown_kcal"]
    assert s.target_remaining_kcal is None


def test_sin_referencia():
    s = _s(reference_kcal=None, reference_source=None)
    assert s.kcal is None
    assert s.reference_kcal is None
    assert s.reference_source is None
    assert s.unknown_reasons == ["reference_unknown"]
    assert s.target_remaining_kcal == 746  # el objetivo no depende de la referencia


def test_causas_se_juntan():
    s = _s(intake_kcal=None, has_entries=False, reference_kcal=None, reference_source=None)
    assert s.unknown_reasons == ["no_entries", "reference_unknown"]
    s = _s(unknown_kcal=1, reference_kcal=None, reference_source=None)
    assert s.unknown_reasons == ["intake_has_unknown_kcal", "reference_unknown"]


def test_sin_objetivo_sigue_calculando():
    s = _s(target_kcal=None)
    assert s.target_remaining_kcal is None
    assert s.kcal == -1090


def test_target_remaining_negativo_si_te_pasaste():
    assert _s(intake_kcal=2700.0).target_remaining_kcal == -131


def test_redondeo_una_sola_vez_con_cifras_sin_redondear():
    # 1824,6 − 2910,4 = −1085,8 → −1090. Redondeando antes cada cifra saldría
    # 1825 − 2910 = −1085 → −1080: un redondeo doble se nota aquí.
    assert _s(intake_kcal=1824.6, reference_kcal=2910.4).kcal == -1090


def test_mitades_a_par_en_la_resta():
    assert _s(intake_kcal=1825.0, reference_kcal=2910.0).kcal == -1080  # −1085
    assert _s(intake_kcal=1815.0, reference_kcal=2910.0).kcal == -1100  # −1095


def test_reference_kcal_a_10():
    assert _s(reference_kcal=2914.0).reference_kcal == 2910
    assert _s(reference_kcal=2915.0).reference_kcal == 2920  # 291,5 → 292 (par)
    assert _s(reference_kcal=2925.0).reference_kcal == 2920  # 292,5 → 292 (par)


def test_target_remaining_es_entero_exacto():
    s = _s(target_kcal=2569.0, intake_kcal=1823.0)
    assert s.target_remaining_kcal == 746
    assert isinstance(s.target_remaining_kcal, int)


@pytest.mark.parametrize(
    "valor, esperado",
    [(5, 0), (15, 20), (25, 20), (-5, 0), (-15, -20), (-1085, -1080), (-1095, -1100),
     (-1087, -1090), (4.9, 0), (5.1, 10)],
)
def test_round10_mitades_a_par(valor, esperado):
    assert round10(valor) == esperado


def test_limitaciones_de_la_referencia_pasan_tal_cual():
    lim = ["measured_mean_unknown_kcal_as_zero"]
    s = _s(reference_source="formula", reference_limitations=lim)
    assert s.reference_limitations == lim
    assert s.reference_source == "formula"
    assert s.kcal == -1090


def test_no_comparte_la_lista_de_limitaciones():
    lim: list[str] = []
    s = _s(reference_limitations=lim)
    s.reference_limitations.append("x")
    assert lim == []
