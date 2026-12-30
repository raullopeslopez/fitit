"""Lo que un modelo dice haber visto en un vídeo, comprobado antes de usarlo."""

import pytest

from app.recipe_import import seconds_of
from app.recipe_video import MAX_INGREDIENTS, MAX_TEXT, parse_video_recipe


def _raw(*ingredients, **extra):
    return {"servings": None, "ingredients": list(ingredients), "steps": [], **extra}


def test_lo_que_no_trae_ingredientes_no_es_una_receta():
    for raw in (_raw(), _raw(steps=["Mezcla"]), {}, [], None, "hola", {"ingredients": "pollo"}):
        assert parse_video_recipe(raw) is None


def test_un_ingrediente_mal_formado_no_tira_los_demas():
    recipe = parse_video_recipe(
        _raw({"text": "  500 g de   pollo "}, "sal", {"text": ""}, {"text": 3}, None)
    )
    assert [i.text for i in recipe.ingredients] == ["500 g de pollo"]


def test_sin_decir_si_hay_cantidad_se_entiende_que_no():
    """Dudar cae del lado de «estímala y márcala», no del de darla por dicha."""
    recipe = parse_video_recipe(_raw({"text": "yogur"}, {"text": "sal", "amount_given": "true"}))
    assert [i.amount_given for i in recipe.ingredients] == [False, False]
    assert recipe.ingredients[0].seen_in is None


@pytest.mark.parametrize(
    ("said", "kept"), [(4, 4), (2.5, 2.5), (0, None), (-1, None), (900, None), ("4", None), (True, None)]
)
def test_las_raciones_que_no_pueden_ser_no_se_dan(said, kept):
    assert parse_video_recipe(_raw({"text": "yogur"}, servings=said)).servings == kept


def test_tiene_topes():
    recipe = parse_video_recipe(_raw(*[{"text": "x" * 5000}] * 500, steps=["y" * 5000] * 500))
    assert len(recipe.ingredients) == MAX_INGREDIENTS
    assert len(recipe.ingredients[0].text) == MAX_TEXT
    assert max(len(s) for s in recipe.steps) == MAX_TEXT


@pytest.mark.parametrize(
    ("iso", "seconds"),
    [("PT49S", 49), ("PT2M53S", 173), ("PT3M", 180), ("PT1H1S", 3601), ("P1DT1S", 86401),
     ("P0D", None), ("", None), (None, None), ("raro", None)],
)
def test_la_duracion_de_youtube(iso, seconds):
    assert seconds_of(iso) == seconds
