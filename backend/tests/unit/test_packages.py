"""Formatos comerciales: de «medio bote» a gramos, o pendiente (#413).

Reglas puras de `app/packages.py`, con formatos sintéticos: ni base ni red.
docs/formatos-comerciales.md cuenta el porqué de cada una.
"""

from types import SimpleNamespace

import pytest

from app import packages
from app.packages import Pending, Resolved


def fmt(
    id=1, *, net=None, unit="g", drained=None, units=None, source=None, confirmed=None,
    label=None, each=None,
):
    return SimpleNamespace(
        unit_grams=each,
        reference=None,
        id=id,
        label=label,
        net_quantity=net,
        net_unit=unit if net is not None else None,
        drained_grams=drained,
        units=units,
        source=source,
        confirmed=confirmed,
    )


def food(*formats, basis=None, package_grams=None, user_id=7):
    return SimpleNamespace(
        packages=list(formats), package_basis=basis, package_grams=package_grams, user_id=user_id
    )


# --- Medio envase -------------------------------------------------------------------


def test_half_an_identified_360_g_package_is_180_g():
    got = packages.resolve(food(fmt(net=360, source="off")), 0.5)
    assert isinstance(got, Resolved)
    assert got.grams == 180
    assert got.quantity.source == "package"
    assert got.quantity.estimated is False
    assert got.basis == "net"
    assert got.grams_per_package == 360


def test_a_package_nobody_sourced_or_confirmed_is_not_called_certain():
    got = packages.resolve(food(fmt(net=360)), 0.5)
    assert got.grams == 180
    assert got.quantity.estimated is None


def test_a_confirmed_package_is_certain_without_a_source():
    got = packages.resolve(food(fmt(net=360, confirmed=True)), 1)
    assert got.quantity.estimated is False


def test_the_old_package_grams_column_still_counts_as_one_net_format():
    """Lo de antes de #413: `foods.package_grams` sin filas de formato. Son gramos
    (el alta lo valida así), pero nadie dijo de dónde: certeza desconocida."""
    got = packages.resolve(food(package_grams=360), 0.5)
    assert got.grams == 180
    assert got.format.id is None
    assert got.quantity.estimated is None


def test_a_catalogue_package_grams_may_be_millilitres_so_it_is_pending():
    """El import del catálogo cuenta un ml como un g (`volume_as_grams`): esa
    cifra no dice si es masa o volumen, y no se adivina."""
    got = packages.resolve(food(package_grams=1000, user_id=None), 0.5)
    assert isinstance(got, Pending)
    assert got.reason == packages.UNKNOWN_NET


def test_no_format_at_all_is_pending_with_nothing_to_choose():
    got = packages.resolve(food(), 0.5)
    assert isinstance(got, Pending)
    assert got.reason == packages.NO_FORMAT
    assert got.options == []


# --- Neto y escurrido: nunca se mezclan --------------------------------------------


def test_with_figures_per_drained_product_half_a_jar_uses_the_drained_weight():
    got = packages.resolve(food(fmt(net=400, drained=240, source="label"), basis="drained"), 0.5)
    assert got.grams == 120
    assert got.basis == "drained"


def test_with_figures_per_net_content_half_a_jar_uses_the_net_weight():
    got = packages.resolve(food(fmt(net=400, drained=240, source="label"), basis="net"), 0.5)
    assert got.grams == 200
    assert got.basis == "net"


def test_a_drained_weight_with_an_unknown_basis_is_pending_not_guessed():
    got = packages.resolve(food(fmt(net=400, drained=240, source="label")), 0.5)
    assert isinstance(got, Pending)
    assert got.reason == packages.UNKNOWN_BASIS


def test_figures_per_drained_product_without_a_drained_weight_is_pending():
    got = packages.resolve(food(fmt(net=400, source="label"), basis="drained"), 0.5)
    assert isinstance(got, Pending)
    assert got.reason == packages.NO_DRAINED


def test_a_volume_is_never_turned_into_grams():
    got = packages.resolve(food(fmt(net=330, unit="ml", source="off")), 1)
    assert isinstance(got, Pending)
    assert got.reason == packages.VOLUME_ONLY


# --- Varios formatos ----------------------------------------------------------------


def test_two_formats_that_weigh_differently_are_pending_with_both():
    got = packages.resolve(food(fmt(1, net=360), fmt(2, net=570)), 0.5)
    assert isinstance(got, Pending)
    assert got.reason == packages.FORMATS_DIFFER
    assert [(o.id, o.grams_per_package) for o in got.options] == [(1, 360), (2, 570)]


def test_naming_the_format_resolves_it():
    got = packages.resolve(food(fmt(1, net=360), fmt(2, net=570, source="off")), 0.5, package_id=2)
    assert got.grams == 285
    assert got.format.id == 2


def test_a_format_of_another_food_is_pending():
    got = packages.resolve(food(fmt(1, net=360)), 1, package_id=99)
    assert isinstance(got, Pending)
    assert got.reason == packages.UNKNOWN_FORMAT


def test_two_formats_of_the_same_weight_are_not_a_question():
    got = packages.resolve(food(fmt(1, net=360, source="off"), fmt(2, net=360)), 1)
    assert got.grams == 360
    assert got.format.id == 1


# --- Unidades por envase ------------------------------------------------------------


def test_one_unit_of_a_pack_of_four_is_a_quarter_of_its_net_weight():
    got = packages.by_units(food(fmt(net=500, units=4, source="off")), 1)
    assert got.grams == 125
    assert got.quantity.source == "package"
    assert got.count == 0.25


def test_without_units_on_any_format_there_is_nothing_to_say():
    assert packages.by_units(food(fmt(net=500)), 1) is None


def test_two_packs_with_different_unit_weights_are_pending():
    got = packages.by_units(food(fmt(1, net=500, units=4), fmt(2, net=600, units=4)), 1)
    assert isinstance(got, Pending)
    assert got.reason == packages.UNITS_DIFFER


def test_units_of_a_drained_product_with_unknown_basis_are_pending():
    got = packages.by_units(food(fmt(net=300, drained=180, units=3)), 1)
    assert isinstance(got, Pending)
    assert got.reason == packages.UNKNOWN_BASIS


# --- Palabras de envase -------------------------------------------------------------


@pytest.mark.parametrize("word", ["envase", "Bote", "latas", "paquete", "tarrina", "brik", "botella"])
def test_package_words(word):
    assert packages.is_package_word(word)


@pytest.mark.parametrize("word", ["plato", "cuenco", "unidad", "cucharada"])
def test_house_measures_are_not_packages(word):
    assert not packages.is_package_word(word)


# --- Peso declarado de una unidad (#417) ---------------------------------------------


def test_two_units_of_a_360_g_bag_of_12_are_60_g_on_average():
    got = packages.by_units(food(fmt(net=360, units=12, source="label")), 2)
    assert (got.grams, got.unit_grams, got.unit_grams_declared) == (60, 30, False)


def test_a_declared_unit_weight_wins_over_the_average():
    got = packages.by_units(food(fmt(net=360, units=12, each=28, source="label")), 2)
    assert (got.grams, got.unit_grams, got.unit_grams_declared) == (56, 28, True)
    assert got.count == pytest.approx(2 / 12, abs=1e-4)


def test_a_declared_unit_weight_without_a_count_still_weighs_units():
    got = packages.by_units(food(fmt(net=360, each=30, source="label")), 3)
    assert (got.grams, got.count, got.unit_grams_declared) == (90, None, True)


def test_a_declared_unit_weight_is_not_used_against_drained_figures():
    # Las cifras van por escurrido: el peso de la unidad tal cual se vende no vale.
    got = packages.by_units(
        food(fmt(net=400, drained=240, units=4, each=100, source="label"), basis="drained"), 1
    )
    assert (got.grams, got.unit_grams_declared) == (60, False)
