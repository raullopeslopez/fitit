"""Tus medidas de casa: «mi cuenco de lentejas son 350 g» (#410).

Una medida tuya es una fila de `portions` con tu `user_id`, sobre cualquier
alimento que veas, también del catálogo (docs/registro-por-voz.md). Este módulo
es la única puerta para escribirlas, la use la app (`POST/DELETE
/foods/{id}/portions`) o un chat (`log_food`, `correct_measure`):

- `keep_estimate`: la primera vez que un chat estima «un plato» de algo, esa
  estimación queda como tuya. **Nunca pisa** una que ya tengas: una estimación
  casual o una vez distinta no es una corrección.
- `set_user_portion`: corregirla a propósito («mi cuenco es de 350 g»).
- `reset_user_portion`: olvidarla. Vuelve a valer la del alimento, si la tiene;
  si no, Fitit vuelve a pedir el peso.

Ninguna toca lo ya apuntado: `log_entries` congela los gramos y no apunta a
`portions`, así que cambiar o borrar una medida no mueve ningún día pasado.
Las del alimento (`user_id IS NULL`) no se escriben por aquí: se corrigen con
el alimento (`PATCH /foods/{id}`), y las del catálogo no se corrigen.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from .models import Food, Portion, visible_portions
from .naming import fold_exercise_name
from .quantity import mark_portion_declared, mark_portion_estimated

# Las medidas de cocina tienen tamaño estándar (`nutrition.MEDIDAS`, en ml; con
# densidad documentada pesan por ella, `gramos_de_medida`); el resto («plato», «cuenco», «cucharón») es tuyo y de cada uno.
STANDARD_MEASURES = {
    "cucharada": "cda",
    "cucharadas": "cda",
    "cda": "cda",
    "cucharadita": "cdta",
    "cucharaditas": "cdta",
    "cdta": "cdta",
    "taza": "taza",
    "tazas": "taza",
    "vaso": "vaso",
    "vasos": "vaso",
}


def measure_label(text: str) -> str:
    """Cómo se guarda una medida dicha por voz: en minúsculas y sin espacios de más."""
    return " ".join(text.lower().split())


def standard_measure(label: str) -> str | None:
    """La clave de `MEDIDAS` si `label` es una medida de cocina, o `None`."""
    return STANDARD_MEASURES.get(measure_label(label))


def _singular(word: str) -> str:
    """«pulsaciones» → «pulsacion», «platos» → «plato», «cucharones» → «cucharon».
    Basta para medidas de casa dichas en plural; no es un lematizador."""
    if len(word) > 4 and word.endswith("es") and word[-3] in "nrldj":
        return word[:-2]
    if len(word) > 3 and word.endswith("s"):
        return word[:-1]
    return word


def _same(a: str, b: str) -> bool:
    """La misma medida: plegada, y en singular o en plural («6 pulsaciones» con
    la calibración «pulsación», #414)."""
    fa, fb = fold_exercise_name(a), fold_exercise_name(b)
    return fa == fb or _singular(fa) == _singular(fb)


def user_portion(food: Food, user_id: int, label: str) -> Portion | None:
    """Tu medida de ese nombre sobre `food`, sin contar la del alimento."""
    return next(
        (p for p in food.portions if p.user_id == user_id and _same(p.label, label)), None
    )


def food_portion(food: Food, label: str) -> Portion | None:
    """La medida de ese nombre que trae el alimento (`user_id IS NULL`)."""
    return next((p for p in food.portions if p.user_id is None and _same(p.label, label)), None)


def portion_for(food: Food, user_id: int, label: str) -> Portion | None:
    """La medida de ese nombre que vale para ti: la tuya antes que la del alimento."""
    named = [p for p in visible_portions(food, user_id) if _same(p.label, label)]
    named.sort(key=lambda p: p.user_id is None)
    return named[0] if named else None


def keep_estimate(
    session: AsyncSession, food: Food, user_id: int, label: str, grams: float
) -> Portion | None:
    """Guarda la estimación de un chat como medida tuya, sólo si aún no la tienes.

    Si ya la tenías, no la toca: la medida cambia por una corrección explícita
    (`set_user_portion`), nunca por la estimación de una ingesta. Devuelve la
    fila nueva, o `None` si no hizo nada."""
    if user_portion(food, user_id, label) is not None:
        return None
    row = Portion(food_id=food.id, label=label, grams=grams, user_id=user_id)
    # La estimó el chat: sigue siendo estimación hasta que la confirmes (#411).
    mark_portion_estimated(row)
    session.add(row)
    food.portions.append(row)
    return row


@dataclass
class MeasureChange:
    """Lo que hizo una corrección: cuánto pesaba la tuya antes (`None`: no la
    había) y la fila que queda (`None` al olvidarla)."""

    before: float | None
    portion: Portion | None


def set_user_portion(
    session: AsyncSession, food: Food, user_id: int, label: str, grams: float
) -> MeasureChange:
    """Corrige a propósito tu medida de `food`: la crea o le cambia los gramos.

    Es la corrección explícita («mi cuenco es de 350 g», o pesarlo una vez en
    la app). Repetirla con los mismos gramos no hace nada nuevo. La etiqueta se
    compara plegada («Cuenco» y «cuenco» son la misma) y se queda como estaba."""
    mine = user_portion(food, user_id, label)
    if mine is None:
        mine = Portion(food_id=food.id, label=label, grams=grams, user_id=user_id)
        session.add(mine)
        food.portions.append(mine)
        before = None
    else:
        before = mine.grams
        mine.grams = grams
    # La has dicho tú (#411): cierta desde ya, también si antes la estimó el
    # chat. Lo ya apuntado con ella no cambia.
    mark_portion_declared(mine)
    return MeasureChange(before=before, portion=mine)


def reset_user_portion(
    session: AsyncSession, food: Food, user_id: int, label: str
) -> MeasureChange:
    """Olvida tu medida de `food`. Sin ella vuelve a valer la del alimento; si
    tampoco la hay, la próxima vez se vuelve a pedir el peso.

    Sólo borra la tuya: ni la del alimento ni la de otra persona. Olvidar una
    que no tienes no hace nada (`before` es `None`)."""
    mine = user_portion(food, user_id, label)
    if mine is None:
        return MeasureChange(before=None, portion=None)
    food.portions.remove(mine)
    return MeasureChange(before=mine.grams, portion=None)
