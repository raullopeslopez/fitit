"""El contrato de identidad de producto (docs/identidad-producto.md), en puro."""

from types import SimpleNamespace

import pytest

from app.naming import fold_exercise_name
from app.product_identity import (
    COLD_CUT,
    COOKED,
    RAW,
    brand_terms,
    gtin,
    gtin_forms,
    identity_of,
    may_stand_for,
    requested_state,
    same_identity,
    state_of,
)


def food(name, brand=None, **extra):
    return SimpleNamespace(
        name=name,
        name_folded=fold_exercise_name(name),
        brand=brand,
        brand_folded=fold_exercise_name(brand) if brand else None,
        **extra,
    )


# --- El código ------------------------------------------------------------------


@pytest.mark.parametrize(
    "written",
    ["8480000123456", "08480000123456", " 8480000123456 "],
)
def test_one_ean_written_three_ways_is_one_code(written):
    assert gtin(written) == "8480000123456"


def test_a_upc_a_is_the_ean_13_with_its_leading_zero():
    assert gtin("012345678905") == "0012345678905"


def test_a_real_gtin_14_keeps_its_fourteen_digits():
    assert gtin("18480000123453") == "18480000123453"


@pytest.mark.parametrize("value", ["yogur", "123", "84800001234567890", "", None])
def test_what_is_not_a_barcode_has_no_gtin(value):
    assert gtin(value) is None
    assert gtin_forms(value) == ()


def test_every_stored_form_of_the_code_is_looked_up():
    assert set(gtin_forms("8480000123456")) == {"8480000123456", "08480000123456"}
    assert set(gtin_forms("12345670")) == {
        "12345670",
        "000012345670",
        "0000012345670",
        "00000012345670",
    }


# --- Marca y súper --------------------------------------------------------------


def test_a_chain_stands_for_its_white_label():
    assert set(brand_terms("Mercadona")) == {"mercadona", "hacendado"}
    assert set(brand_terms("Lidl")) == {"lidl", "milbona"}
    assert set(brand_terms("Alcampo")) == {"auchan", "alcampo"}
    assert brand_terms("Danone") == ("danone",)


def test_a_white_label_says_where_it_is_sold():
    ident = identity_of(food("Queso fresco batido", "Hacendado"))
    assert (ident.retailer, ident.retailer_source) == ("Mercadona", "brand")
    assert ident.kind == "product"


def test_a_brand_nobody_mapped_is_sold_nowhere_in_particular():
    ident = identity_of(food("Yogur natural", "Danone"))
    assert (ident.retailer, ident.retailer_source) == (None, None)


def test_a_retailer_written_on_the_food_wins():
    ident = identity_of(food("Yogur natural", "Danone", retailer="Eroski"))
    assert (ident.retailer, ident.retailer_source) == ("Eroski", "declared")


def test_a_food_without_brand_or_code_is_generic():
    assert identity_of(food("Pollo, carne, cruda")).kind == "generic"


# --- Estado ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "state"),
    [
        ("Pollo, carne, cruda", RAW),
        ("Pollo, pechuga, asada", COOKED),
        ("Fiambre de pollo o pechuga de pollo en lonchas", COLD_CUT),
        ("Pechuga de pollo en lonchas", COLD_CUT),
        ("Jamón cocido", COLD_CUT),
        ("Pollo troceado", None),
        ("Queso fresco batido 0%", None),
    ],
)
def test_the_state_comes_from_the_name_when_nobody_wrote_it(name, state):
    assert state_of(food(name))[0] == state


def test_ciqual_charcuteria_is_cold_cut_whatever_its_name():
    assert state_of(food("Asado de ave en salazón", subgroup_code="040400")) == (
        COLD_CUT,
        "inferred",
    )


def test_a_written_state_wins_over_the_name():
    assert state_of(food("Pechuga de pavo 92%", state=COLD_CUT)) == (COLD_CUT, "declared")


@pytest.mark.parametrize(
    ("said", "state"),
    [
        ("pollo", None),
        ("pollo troceado", None),
        ("pollo fresco", RAW),
        ("fiambre de pollo", COLD_CUT),
        ("pechuga de pavo en lonchas", COLD_CUT),
        ("pollo asado", COOKED),
    ],
)
def test_what_is_asked_for_says_its_state(said, state):
    assert requested_state(said) == state


def test_a_cold_cut_never_stands_alone_for_plain_chicken():
    lonchas = food("Pechuga de pollo en lonchas", "Hacendado")
    assert may_stand_for(None, lonchas) is False
    assert may_stand_for(RAW, lonchas) is False
    assert may_stand_for(COLD_CUT, lonchas) is True


def test_fresh_chicken_never_stands_for_a_cold_cut():
    assert may_stand_for(COLD_CUT, food("Pollo troceado", "Hacendado")) is False
    assert may_stand_for(None, food("Pollo troceado", "Hacendado")) is True


def test_raw_and_cooked_are_not_swapped_when_said():
    assert may_stand_for(RAW, food("Pollo, pechuga, asada")) is False
    assert may_stand_for(COOKED, food("Pollo, pechuga, asada")) is True


# --- Mismo producto -------------------------------------------------------------


def test_same_name_and_brand_in_another_variant_is_another_product():
    a = food("Yogur griego", "Hacendado", variant="natural")
    b = food("Yogur griego", "Hacendado", variant="con fresa")
    assert not same_identity(a, b)
    assert same_identity(a, food("Yogur griego", "Hacendado", variant="Natural"))


def test_same_name_and_brand_in_another_state_is_another_product():
    fresh = food("Pechuga de pollo", "Hacendado", state=RAW)
    cold = food("Pechuga de pollo", "Hacendado", state=COLD_CUT)
    assert not same_identity(fresh, cold)
