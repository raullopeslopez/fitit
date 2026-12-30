"""Lo que un modelo dice haber visto en el vídeo de una receta, comprobado.

El vídeo lo mira `gemini.read_video_recipe`; aquí se decide si lo que devuelve
se puede usar. Es contenido ajeno dos veces —lo escribió un modelo mirando lo
que grabó un desconocido—, así que se recorta y se tira lo que no encaja. Quien
lo interpreta y estima lo que falta es el chat (docs/importar-recetas.md).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

MAX_INGREDIENTS = 40
MAX_STEPS = 40
MAX_TEXT = 300
MAX_SERVINGS = 50


class VideoIngredient(BaseModel):
    text: str = Field(description="The ingredient as the video gives it: use it as `source_text`.")
    amount_given: bool = Field(
        description="False: the video gives no amount; estimate it and mark it `estimated`."
    )
    seen_in: Literal["speech", "screen"] | None = None


class VideoRecipe(BaseModel):
    servings: float | None = Field(description="Null when the video does not say.")
    ingredients: list[VideoIngredient]
    steps: list[str]


def _text(value) -> str:
    return " ".join(value.split())[:MAX_TEXT] if isinstance(value, str) else ""


def _items(value) -> list:
    return value if isinstance(value, list) else []


def _servings(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if 0 < value <= MAX_SERVINGS else None


def parse_video_recipe(raw) -> VideoRecipe | None:
    """La receta, o `None` si no hay ningún ingrediente que leer.

    `amount_given` sólo es cierto si el modelo lo dice con un `true`: ante la
    duda, la cantidad se estima y queda marcada, en vez de darse por dicha."""
    if not isinstance(raw, dict):
        return None
    ingredients = [
        VideoIngredient(
            text=text,
            amount_given=item.get("amount_given") is True,
            seen_in=item.get("seen_in") if item.get("seen_in") in ("speech", "screen") else None,
        )
        for item in _items(raw.get("ingredients"))
        if isinstance(item, dict) and (text := _text(item.get("text")))
    ][:MAX_INGREDIENTS]
    if not ingredients:
        return None
    return VideoRecipe(
        servings=_servings(raw.get("servings")),
        ingredients=ingredients,
        steps=[step for s in _items(raw.get("steps")) if (step := _text(s))][:MAX_STEPS],
    )
