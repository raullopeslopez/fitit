"""Lo que no cabe en 100 g (#412): `nutrition.grams_beyond_100`.

Es la comprobación dura de coherencia que comparten la app y el chat. La de las
kcal (`kcal_disagreement`) es una sospecha; ésta, un imposible.
"""

from app.nutrition import grams_beyond_100


def test_parts_that_fit_in_100_g_pass():
    assert grams_beyond_100(7, 2, 16, 5) is None


def test_parts_beyond_100_g_are_refused_with_their_sum():
    assert grams_beyond_100(60, 30, 40) == 130


def test_label_rounding_is_not_an_impossibility():
    assert grams_beyond_100(0, 100, 0, 1.5) is None


def test_an_unknown_nutrient_does_not_count_as_zero_nor_block():
    # NULL no es 0: no suma, pero tampoco hace imposible lo que se sabe.
    assert grams_beyond_100(None, None, 99) is None
    assert grams_beyond_100(None, 80, 40) == 120


def test_fibre_inside_carbs_is_not_counted_twice():
    assert grams_beyond_100(10, 5, 80, 15, carb_convention="by_difference") is None
    assert grams_beyond_100(10, 5, 80, 15) == 110


def test_per_100_ml_is_not_decided():
    # Un sirope pesa más que su volumen: 110 g de hidratos en 100 ml es posible.
    assert grams_beyond_100(0, 0, 110, basis="100ml") is None
