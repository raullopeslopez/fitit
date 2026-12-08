"""Cocina y grasa añadida (#414, docs/cocina.md): la aritmética y lo que Fitit
sabe —o no— del perfil de un alimento.

El aceite sintético es el de `tests/sinteticos.py` de #415 (V27–V30): 0,91 g/ml,
aceite de oliva a 20 °C. No es un dato personal ni de producción.
"""

from types import SimpleNamespace

import pytest

from app.cooking import (
    COOKED,
    RAW,
    FatRefused,
    basis_check,
    check_added_fat,
    density_of,
    fat_left_out,
    fat_in_profile,
    profile_state,
)
from app.nutrition import DENSIDAD_ACEITE, gramos_de_volumen, gramos_repartidos

ACEITE_DENSIDAD_G_ML = 0.91


def food(name, fat=None):
    return SimpleNamespace(name=name, fat_100g=fat)


# --- Volumen a masa -----------------------------------------------------------------


def test_ten_ml_of_oil_are_9_1_g_at_the_documented_density():
    assert DENSIDAD_ACEITE.g_ml == ACEITE_DENSIDAD_G_ML
    assert gramos_de_volumen(10, DENSIDAD_ACEITE) == 9.1


def test_the_oil_density_says_where_it_comes_from():
    assert "INFOODS" in DENSIDAD_ACEITE.fuente


def test_without_a_density_a_volume_has_no_grams():
    # Sin densidad no se toma el volumen como agua: no se sabe, no es 1 g/ml.
    assert gramos_de_volumen(10, None) is None


@pytest.mark.parametrize(
    "name",
    ["Aceite de oliva virgen extra", "Aceite de girasol", "aceite en spray"],
)
def test_a_cooking_oil_has_the_documented_density(name):
    assert density_of(food(name, 100)) is DENSIDAD_ACEITE


@pytest.mark.parametrize(
    "name, fat",
    [
        ("Aceitunas verdes", 12),  # no es aceite
        ("Atún en aceite", 9),  # lleva aceite, no lo es
        ("Leche entera", 3.6),
        ("Aceite de oliva con trufa", 40),  # dice aceite y su grasa dice que no
    ],
)
def test_anything_else_has_no_density(name, fat):
    assert density_of(food(name, fat)) is None


# --- Reparto entre raciones -----------------------------------------------------------


def test_oil_for_two_servings_puts_half_in_each():
    assert gramos_repartidos(9.1, 2) == 4.55


def test_eating_two_of_four_servings_is_half():
    assert gramos_repartidos(20, 4, 2) == 10


def test_a_split_cannot_eat_more_servings_than_there_are():
    with pytest.raises(ValueError):
        gramos_repartidos(20, 2, 3)


def test_a_split_needs_servings():
    with pytest.raises(ValueError):
        gramos_repartidos(20, 0)


# --- Lo que dice el perfil ----------------------------------------------------------


@pytest.mark.parametrize(
    "name, state",
    [
        ("Pollo, pechuga, sin piel, cruda", RAW),
        ("Arroz blanco, cocido", COOKED),
        ("Patatas fritas", COOKED),
        ("Lentejas estofadas", COOKED),
        ("Pechuga de pollo troceada", None),  # el producto no lo dice: #409
        ("Yogur natural", None),
    ],
)
def test_the_profile_state_comes_only_from_what_the_food_says(name, state):
    assert profile_state(food(name)) == state


@pytest.mark.parametrize(
    "name, fat",
    [
        ("Patatas fritas", True),
        ("Calamares a la romana, fritos", True),
        ("Tomate frito", True),
        ("Pechuga de pollo troceada", None),  # no se sabe: no es False
        ("Arroz blanco, cocido", None),
    ],
)
def test_a_fried_profile_already_has_its_frying_fat(name, fat):
    assert fat_in_profile(food(name)) is fat


# --- Crudo o cocinado -----------------------------------------------------------------


def test_cooked_grams_of_a_raw_profile_do_not_match():
    assert basis_check(COOKED, food("Pollo, pechuga, sin piel, cruda")) == "mismatch"


def test_raw_grams_of_a_raw_profile_match():
    assert basis_check(RAW, food("Pollo, pechuga, sin piel, cruda")) == "match"


def test_when_only_one_side_is_known_it_is_pending():
    assert basis_check(COOKED, food("Pechuga de pollo troceada")) == "pending"
    assert basis_check(None, food("Arroz blanco, cocido")) == "pending"


def test_when_nobody_knows_either_there_is_nothing_to_say():
    assert basis_check(None, food("Yogur natural")) is None


# --- Grasa añadida -------------------------------------------------------------------


def test_cooking_oil_for_a_fried_profile_would_count_the_fat_twice():
    with pytest.raises(FatRefused) as refused:
        check_added_fat("cooking", [food("Patatas fritas")])
    assert "Patatas fritas" in str(refused.value)
    assert "extra" in str(refused.value)


def test_extra_oil_on_a_fried_profile_says_it_goes_on_top():
    fat = check_added_fat("extra", [food("Patatas fritas")])
    assert fat.scope == "extra"
    assert fat.for_foods == ["Patatas fritas"]
    assert "on top of" in fat.note
    assert not fat.estimated


def test_oil_in_the_pan_is_an_estimate_not_total_absorption():
    fat = check_added_fat("cooking", [food("Pechuga de pollo troceada")])
    assert fat.estimated
    assert "absorbed" in fat.note


def test_oil_that_was_all_eaten_is_as_declared():
    fat = check_added_fat("eaten", [food("Ensalada")])
    assert not fat.estimated


# --- El estado del producto (#409) manda sobre el nombre -------------------------


def test_the_written_state_of_the_product_wins_over_its_name():
    arroz = SimpleNamespace(name="Arroz basmati", fat_100g=1, state="cooked")
    assert profile_state(arroz) == "cooked"


def test_a_cold_cut_is_neither_raw_nor_cooked_to_weigh():
    fiambre = SimpleNamespace(name="Pechuga de pollo cruda", fat_100g=2, state="cold_cut")
    assert profile_state(fiambre) is None


def test_without_a_written_state_the_name_still_says_it():
    pollo = SimpleNamespace(name="Pechuga de pollo cruda", fat_100g=2, state=None)
    assert profile_state(pollo) == "raw"


# --- «Comer fuera»: sin aceite de más para un frito (2026-12-08) ------------------


def test_eating_out_drops_the_oil_of_a_food_whose_figures_include_frying_fat():
    # La línea no lo dice; el alimento con el que casó, sí.
    lines = [
        ("200 g patatas", food("Patatas fritas", 15)),
        ("15 g aceite", food("Aceite de oliva", 100)),
    ]
    assert fat_left_out(lines) == [1]


def test_eating_out_drops_an_oil_line_that_matched_no_food():
    lines = [("200 g calamares fritos", None), ("15 g aceite de girasol", None)]
    assert fat_left_out(lines) == [1]


def test_eating_out_keeps_oil_when_something_else_could_take_it():
    lines = [
        ("200 g patatas fritas", None),
        ("100 g ensalada verde", None),
        ("10 g aceite de oliva", None),
    ]
    assert fat_left_out(lines) == []


def test_eating_out_keeps_oil_with_nothing_fried():
    lines = [("250 g lentejas", food("Lentejas", 1)), ("15 g aceite de oliva", None)]
    assert fat_left_out(lines) == []


def test_eating_out_keeps_a_sauce_next_to_a_fried_dish():
    # Mayonesa con las patatas no es la grasa de freírlas: es otra cosa que se comió.
    lines = [("200 g patatas fritas", None), ("20 g mayonesa", None)]
    assert fat_left_out(lines) == []
