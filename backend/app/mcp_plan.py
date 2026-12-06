"""El chat como nutricionista: la primera consulta y la pauta (docs/mcp-diseno.md §9).

Lo mismo que `mcp_food.py` para la comida: cada herramienta llama a lo que ya
hace la app y no tiene lógica propia. Aquí se lee el perfil —objetivos, días de
entreno, lo que sueles comer, tus platos, la pauta y la ficha— y se guarda la
ficha. El modelo pregunta y propone; Fitit dice cuánto y lo guarda.
"""

from collections import defaultdict
from datetime import date, timedelta
from statistics import median

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .mcp_food import McpRefused, _once
from .models import Day, Dish, Food, LogEntry, McpOperation, Pauta, User
from .routers.targets import read_target

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SLOTS = ("desayuno", "comida", "snack", "cena")
# Lo que sueles comer sale de las últimas 8 semanas: lo bastante para que una
# costumbre se repita y lo bastante cerca para que siga siendo tuya.
HABIT_WEEKS = 8
HABITS_PER_MEAL = 5
# Entrenas «los lunes» si entrenaste al menos dos de los últimos cuatro.
TRAINING_WEEKS = 4
TRAINING_MIN_TIMES = 2
MAX_NOTES = 2000
MAX_DISHES = 200


# --- Lo que devuelve --------------------------------------------------------------


class TargetOut(BaseModel):
    """El objetivo de hoy. Lo que no está fijado es `null`, no cero."""

    kcal: float | None
    protein: float | None
    fat: float | None
    carbs: float | None


class UsualFood(BaseModel):
    food_id: int
    name: str
    usual_grams: float
    days: int


class Habits(BaseModel):
    """Lo que más se repite en tu diario, por comida, y en cuántos días se basa."""

    weeks: int
    days_logged: int
    meals: dict[str, list[UsualFood]]


class DishBrief(BaseModel):
    id: int
    name: str
    slots: list[str]


class PautaMeal(BaseModel):
    weekday: str
    slot: str
    dish_id: int
    dish: str


class PautaOut(BaseModel):
    active_from: date
    meals: list[PautaMeal]


class Profile(BaseModel):
    notes: str | None
    target: TargetOut
    training_days: list[str]
    habits: Habits
    dishes: list[DishBrief]
    pauta: PautaOut | None


class NotesOut(BaseModel):
    notes: str | None
    characters: int


# --- El perfil --------------------------------------------------------------------


async def read_profile(session: AsyncSession, user_id: int, today: date) -> Profile:
    """Todo lo que un nutricionista querría tener delante. Sólo lee: el objetivo
    sale de `read_target`, que no congela el de hoy."""
    user = await session.get(User, user_id)
    return Profile(
        notes=user.profile_notes,
        target=TargetOut(
            kcal=await read_target(session, user_id, today, user.objetivo_kcal),
            protein=user.objetivo_proteina,
            fat=user.objetivo_grasa,
            carbs=user.objetivo_hidratos,
        ),
        training_days=await _training_days(session, user_id, today),
        habits=await _habits(session, user_id, today),
        dishes=await _dishes(session, user_id),
        pauta=await _latest_pauta(session, user_id),
    )


async def _training_days(session: AsyncSession, user_id: int, today: date) -> list[str]:
    """Los días de la semana en que sueles entrenar. Un día de entreno es una
    fila de `days`, como cuenta `_dias_entreno` para el gasto."""
    since = today - timedelta(weeks=TRAINING_WEEKS)
    days = await session.scalars(
        select(Day.date).where(Day.user_id == user_id, Day.date >= since, Day.date < today)
    )
    times = defaultdict(int)
    for d in set(days):
        times[d.weekday()] += 1
    return [WEEKDAYS[w] for w in sorted(times) if times[w] >= TRAINING_MIN_TIMES]


async def _habits(session: AsyncSession, user_id: int, today: date) -> Habits:
    """Por comida, los alimentos que más días aparecen y su cantidad habitual
    (la mediana de lo comido cada día). Sin diario no hay costumbres: no se
    adivinan."""
    since = today - timedelta(weeks=HABIT_WEEKS)
    rows = (
        await session.execute(
            select(LogEntry.log_date, LogEntry.meal_slot, LogEntry.food_id, LogEntry.grams,
                   LogEntry.food_name_snapshot, Food.name)
            .outerjoin(Food, Food.id == LogEntry.food_id)
            .where(
                LogEntry.user_id == user_id,
                LogEntry.log_date >= since,
                LogEntry.log_date <= today,
            )
        )
    ).all()
    days_logged = len({r.log_date for r in rows})
    per_day: dict[tuple[str, int], dict[date, float]] = defaultdict(lambda: defaultdict(float))
    names: dict[int, str] = {}
    last: dict[tuple[str, int], date] = {}
    for r in rows:
        if r.food_id is None or r.meal_slot not in SLOTS:
            continue
        key = (r.meal_slot, r.food_id)
        per_day[key][r.log_date] += r.grams
        names[r.food_id] = r.name or r.food_name_snapshot
        last[key] = max(last.get(key, r.log_date), r.log_date)
    meals: dict[str, list[UsualFood]] = {slot: [] for slot in SLOTS}
    for (slot, food_id), grams_by_day in per_day.items():
        meals[slot].append(
            UsualFood(
                food_id=food_id,
                name=names[food_id],
                usual_grams=round(median(grams_by_day.values()), 1),
                days=len(grams_by_day),
            )
        )
    for slot, foods in meals.items():
        foods.sort(key=lambda u: (-u.days, -last[(slot, u.food_id)].toordinal(), u.name))
        del foods[HABITS_PER_MEAL:]
    return Habits(weeks=HABIT_WEEKS, days_logged=days_logged, meals=meals)


async def _dishes(session: AsyncSession, user_id: int) -> list[DishBrief]:
    dishes = await session.scalars(
        select(Dish).where(Dish.user_id == user_id).order_by(Dish.name_folded).limit(MAX_DISHES)
    )
    return [
        DishBrief(id=d.id, name=d.name, slots=d.slots.split(",") if d.slots else [])
        for d in dishes
    ]


async def _latest_pauta(session: AsyncSession, user_id: int) -> PautaOut | None:
    """La pauta más reciente, que es la que manda desde su lunes."""
    pauta = await session.scalar(
        select(Pauta).where(Pauta.user_id == user_id).order_by(Pauta.id.desc()).limit(1)
    )
    if pauta is None:
        return None
    await session.refresh(pauta, ["entries"])
    dish_names = {
        d.id: d.name
        for d in await session.scalars(
            select(Dish).where(Dish.id.in_({e.dish_id for e in pauta.entries}))
        )
    }
    return PautaOut(
        active_from=pauta.active_from,
        meals=[
            PautaMeal(
                weekday=WEEKDAYS[e.weekday], slot=e.slot, dish_id=e.dish_id, dish=dish_names[e.dish_id]
            )
            for e in sorted(pauta.entries, key=lambda e: (e.weekday, SLOTS.index(e.slot)))
        ],
    )


# --- La ficha ---------------------------------------------------------------------


async def save_notes(
    session: AsyncSession, user_id: int, client_id: str, request_id: str, notes: str
) -> NotesOut:
    """Guarda la ficha entera, sustituyendo la anterior. Una ficha más larga de
    la cuenta se rechaza, no se recorta: cortarla perdería justo lo último que
    se apuntó. Vacía, es que no hay ficha."""
    if len(notes) > MAX_NOTES:
        raise McpRefused(
            f"the notes are longer than {MAX_NOTES} characters ({len(notes)}); "
            "keep what matters and send them again"
        )
    kept = notes.strip() or None

    async def work(_operation: McpOperation) -> NotesOut:
        user = await session.get(User, user_id)
        user.profile_notes = kept
        await session.flush()
        return NotesOut(notes=kept, characters=len(kept or ""))

    return await _once(
        session, user_id, client_id, "save_notes", request_id, {"notes": notes}, work, NotesOut
    )
