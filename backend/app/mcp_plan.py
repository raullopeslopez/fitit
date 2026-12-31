"""El chat como nutricionista: la primera consulta y el plan (docs/mcp-diseno.md §9).

Para el chat, el plan es lo que en la base es una `Pauta`: qué plato va en cada
comida de cada día, igual todas las semanas hasta que haya otro. Lo que la app
llama plan —la semana con sus gramos— es lo que sale de él.

Lo mismo que `mcp_food.py` para la comida: cada herramienta llama a lo que ya
hace la app y no tiene lógica propia. Aquí se lee el perfil —objetivos, días de
entreno, lo que sueles comer, tus platos, la pauta y la ficha—, se guarda la
ficha y se propone y guarda el plan. El modelo pregunta y propone qué comer;
Fitit dice cuánto (el generador del plan, `routers/plans.py`) y lo guarda.
"""

from collections import defaultdict
from datetime import date, timedelta
from statistics import median
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .mcp_food import ItemIn, McpRefused, Unresolved, _once, _resolve
from .models import Day, Dish, Food, LogEntry, McpOperation, Pauta, PautaEntry, Plan, PlanEntry, User
from .naming import fold_exercise_name
from .planner import PlanImposible
from .routers.plan_import import _plato_de
from .routers.plans import (
    Semana,
    _objetivos,
    lista_de_la_semana,
    nutrientes_de_filas,
    planificar_desde,
    poner_plato,
    proponer_semana,
)
from .routers.targets import read_target
from .schemas import DishIngredientIn, MealSlot, PautaDishIn
from .shops import shops_of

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
# Un día dentro del 2 % de su objetivo está en su objetivo: es menos de lo que
# mueven el redondeo de los gramos y una ración a ojo.
ON_TARGET = 0.02
Weekday = Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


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


class PlanMeal(BaseModel):
    weekday: str
    slot: str
    dish_id: int | None
    dish: str | None
    cooking: bool = Field(default=False, description="A cooking slot: a meal with no dish yet.")


class PlanOut(BaseModel):
    active_from: date
    meals: list[PlanMeal]


class Profile(BaseModel):
    notes: str | None
    shops: list[str] = Field(description="Where the user shops, the main one first.")
    shops_from_diary: bool = Field(
        description="True: they never said it, Fitit read it in their diary."
    )
    target: TargetOut
    training_days: list[str]
    habits: Habits
    dishes: list[DishBrief]
    plan: PlanOut | None


class NotesOut(BaseModel):
    notes: str | None
    characters: int


# --- El perfil --------------------------------------------------------------------


async def read_profile(session: AsyncSession, user_id: int, today: date) -> Profile:
    """Todo lo que un nutricionista querría tener delante. Sólo lee: el objetivo
    sale de `read_target`, que no congela el de hoy."""
    user = await session.get(User, user_id)
    shops = await shops_of(session, user_id)
    return Profile(
        notes=user.profile_notes,
        shops=shops.names,
        shops_from_diary=shops.from_diary,
        target=TargetOut(
            kcal=await read_target(session, user_id, today, user.objetivo_kcal),
            protein=user.objetivo_proteina,
            fat=user.objetivo_grasa,
            carbs=user.objetivo_hidratos,
        ),
        training_days=await _training_days(session, user_id, today),
        habits=await _habits(session, user_id, today),
        dishes=await _dishes(session, user_id),
        plan=await _latest_plan(session, user_id),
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


async def _latest_plan(session: AsyncSession, user_id: int) -> PlanOut | None:
    """La pauta más reciente, que es el plan que manda desde su lunes."""
    pauta = await session.scalar(
        select(Pauta).where(Pauta.user_id == user_id).order_by(Pauta.id.desc()).limit(1)
    )
    if pauta is None:
        return None
    await session.refresh(pauta, ["entries"])
    dish_names = {
        d.id: d.name
        for d in await session.scalars(
            select(Dish).where(Dish.id.in_({e.dish_id for e in pauta.entries} - {None}))
        )
    }
    return PlanOut(
        active_from=pauta.active_from,
        meals=[
            PlanMeal(
                weekday=WEEKDAYS[e.weekday],
                slot=e.slot,
                dish_id=e.dish_id,
                dish=dish_names.get(e.dish_id),
                cooking=e.dish_id is None,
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


# --- La pauta: lo que el chat manda ------------------------------------------------


class IngredientIn(BaseModel):
    """Un ingrediente de un plato nuevo: por nombre al proponerlo, por `food_id`
    al guardarlo, con sus gramos o sus piezas."""

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=80,
        description="The food as said in the conversation, for the preview. Fitit matches it "
        "like log_food and returns its food_id.",
    )
    food_id: int | None = Field(
        default=None, description="The food id the preview returned. Required to save."
    )
    grams: float | None = Field(default=None, gt=0, le=5000)
    pieces: float | None = Field(
        default=None, gt=0, le=50, description="Units instead of grams («2 huevos»)."
    )


class NewDishIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    ingredients: list[IngredientIn] = Field(
        default_factory=list,
        max_length=30,
        description="The recipe for one serving. Fitit scales it to each meal's part of the day.",
    )
    fixed: bool = Field(
        default=False,
        description="A dish the user cooks for pleasure and eats as it is (a ramen, the family "
        "stew): its grams are never scaled, and the other meals of the day make room for it.",
    )


class MealIn(BaseModel):
    """Qué plato va en una comida, todos los días o los que se digan."""

    slot: MealSlot
    weekdays: list[Weekday] | None = Field(
        default=None, min_length=1, description="The days this applies to. Omit for every day."
    )
    dish_id: int | None = Field(default=None, description="One of the user's dishes.")
    dish: str | None = Field(
        default=None, max_length=160, description="The name of a new dish given in `dishes`."
    )
    cooking: bool = Field(
        default=False,
        description="A cooking slot instead of a dish: the meal keeps its part of the day and "
        "is filled later, talking, with plan_dish.",
    )


# --- La pauta: lo que Fitit devuelve -----------------------------------------------


class IngredientOut(BaseModel):
    food_id: int
    name: str
    grams: float


class MealOut(BaseModel):
    slot: str
    dish: str | None = Field(description="Null in a cooking slot.")
    dish_id: int | None
    cooking: bool = Field(
        default=False,
        description="A cooking slot: no dish yet, and its kcal and protein are the part of the "
        "day it keeps. Fill it with plan_dish.",
    )
    new: bool = Field(description="A dish from `dishes`, created when the plan is saved.")
    counted: bool = Field(
        description="False while the dish has ingredients Fitit could not pin down: it keeps "
        "its part of the day and adds nothing until they are resolved."
    )
    fixed: bool = Field(
        default=False, description="A fixed dish: it keeps its recipe and the day makes room."
    )
    ingredients: list[IngredientOut]
    kcal: float | None
    protein: float | None


class DayOut(BaseModel):
    date: date
    weekday: str
    planned: bool = Field(description="Saving the plan schedules this day.")
    meals: list[MealOut]
    kcal: float | None = Field(description="The counted meals. Null if one of them is unknown.")
    protein: float | None
    target_kcal: float | None
    off_target_kcal: float | None = Field(
        default=None,
        description="How far the day lands from its target, when it is more than 2% off: "
        "positive is over (a fixed dish too big for its day), negative is short. Tell the user.",
    )


class NewDishOut(BaseModel):
    name: str
    existing_id: int | None = Field(
        description="One of the user's dishes already has this name: it is that dish, with its "
        "own recipe, and these ingredients are ignored."
    )
    ingredients: list[IngredientOut] = Field(
        description="Matched, with their food ids: send them like this to save_plan."
    )
    unresolved: list[Unresolved]


class PlanPreview(BaseModel):
    starts_on: date = Field(description="Tomorrow: the first day the plan would schedule.")
    active_from: date
    complete: bool = Field(description="False while a new dish has unresolved ingredients.")
    days: list[DayOut] = Field(description="The whole week of `starts_on`, Monday to Sunday.")
    new_dishes: list[NewDishOut]


class PlanSaved(BaseModel):
    plan_id: int
    active_from: date
    starts_on: date
    dishes: list[DishBrief] = Field(description="The dishes of `dishes`, with their ids.")
    days: list[DayOut] = Field(description="What is planned now, from `starts_on` to Sunday.")


# --- La pauta: comprobarla ---------------------------------------------------------


def _days_text(weekdays: list[int]) -> str:
    """«every day», «Monday», «Monday and Friday», «Monday, Tuesday and Friday»."""
    if len(weekdays) == 7:
        return "every day"
    names = [WEEKDAYS[w].capitalize() for w in sorted(weekdays)]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


Week = dict[tuple[int, str], int | str | None]


def _week(meals: list[MealIn], dishes: list[NewDishIn]) -> Week:
    """Cada comida de la semana con su plato: un id tuyo, el nombre (plegado) de
    un plato nuevo o `None`, un hueco de cocina. Las cuatro comidas de los siete
    días, una vez cada una.

    Lo que la pauta calla no lo rellena nadie: el generador elegiría platos de
    los que no se habló. Y dos platos para la misma comida no se resuelven
    quedándose con uno: el chat anunciaría uno y se apuntaría otro.
    """
    new = {fold_exercise_name(d.name) for d in dishes}
    if len(new) < len(dishes):
        raise McpRefused("two new dishes have the same name; give each dish once")
    week: Week = {}
    twice: dict[str, list[int]] = defaultdict(list)
    for meal in meals:
        given = (meal.dish_id is not None) + (meal.dish is not None) + meal.cooking
        if given != 1:
            raise McpRefused(
                "each meal needs one of dish_id (one of the user's dishes), dish (the name of a "
                f"new dish in dishes) or cooking (a cooking slot); the {meal.slot} has "
                + ("more than one" if given else "none")
            )
        dish = _meal_dish(meal)
        if isinstance(dish, str) and dish not in new:
            raise McpRefused(f'"{meal.dish}" is not one of the new dishes; add it to dishes')
        for weekday in {WEEKDAYS.index(w) for w in meal.weekdays or WEEKDAYS}:
            if (weekday, meal.slot) in week:
                twice[meal.slot].append(weekday)
            week[(weekday, meal.slot)] = dish
    if twice:
        slot, weekdays = next(iter(twice.items()))
        raise McpRefused(f"the {slot} of {_days_text(weekdays)} has two dishes; give one")
    for slot in SLOTS:
        missing = [w for w in range(7) if (w, slot) not in week]
        if missing:
            raise McpRefused(
                f"the {slot} of {_days_text(missing)} has no dish and no cooking slot; a plan "
                "says every meal of every day"
            )
    return week


def _meal_dish(meal: MealIn) -> int | str | None:
    if meal.cooking:
        return None
    return meal.dish_id if meal.dish is None else fold_exercise_name(meal.dish)


async def _my_dishes(session: AsyncSession, user_id: int, ids: set[int]) -> dict[int, Dish]:
    """Tus platos de casa con esos ids. Uno ajeno, o un sitio donde comes fuera,
    no es un plato que se pueda planificar."""
    mine = {
        d.id: d
        for d in await session.scalars(
            select(Dish).where(Dish.id.in_(ids), Dish.user_id == user_id, Dish.kind == "casa")
        )
    }
    if missing := sorted(ids - set(mine)):
        raise McpRefused(
            f"there is no such dish among the user's dishes: {missing}; read get_profile for "
            "their ids"
        )
    if unknown := [d for d in mine.values() if d.pending_json]:
        raise McpRefused(
            f'"{unknown[0].name}" has an ingredient Fitit does not recognise, so its figures '
            "are unknown: resolve it first (get_dish, then save_dish with its dish_id)"
        )
    return mine


class _NewDish:
    """Un plato de `dishes` tal y como queda tras casarlo: el tuyo del mismo
    nombre, o sus ingredientes casados y lo que no se pudo casar."""

    def __init__(self, spec: NewDishIn, existing: Dish | None):
        self.spec = spec
        self.existing = existing
        self.ingredients: list[tuple[Food, float]] = []
        self.unresolved: list[Unresolved] = []

    @property
    def pending(self) -> bool:
        return bool(self.unresolved)

    def out(self) -> NewDishOut:
        return NewDishOut(
            name=self.spec.name,
            existing_id=self.existing.id if self.existing else None,
            ingredients=[
                IngredientOut(food_id=food.id, name=food.name, grams=round(grams, 1))
                for food, grams in self.ingredients
            ],
            unresolved=self.unresolved,
        )


async def _new_dishes(
    session: AsyncSession, user_id: int, dishes: list[NewDishIn]
) -> dict[str, _NewDish]:
    """Los platos nuevos, por su nombre plegado. Un nombre que ya tienes es ese
    plato (`_plato_de`); los demás casan sus ingredientes como `log_food`."""
    out = {}
    for spec in dishes:
        folded = fold_exercise_name(spec.name)
        existing = await session.scalar(
            select(Dish).where(Dish.user_id == user_id, Dish.name_folded == folded).limit(1)
        )
        dish = out[folded] = _NewDish(spec, existing)
        if existing is not None and existing.kind != "casa":
            # Un sitio donde comes fuera no lo cocina nadie: el generador no lo
            # baraja y pondría otro plato en su lugar sin decirlo.
            raise McpRefused(f'"{existing.name}" is a place where the user eats out, not a dish')
        if existing is not None:
            continue
        if not spec.ingredients:
            raise McpRefused(
                f'"{spec.name}" has no ingredients: give each one with its grams or pieces'
            )
        for ingredient in spec.ingredients:
            if ingredient.name is None and ingredient.food_id is None:
                raise McpRefused(f'every ingredient of "{spec.name}" needs a name or a food_id')
            if ingredient.grams is None and ingredient.pieces is None:
                raise McpRefused(f'every ingredient of "{spec.name}" needs its grams or pieces')
        resolved, dish.unresolved, _ = await _resolve(
            session,
            user_id,
            [ItemIn(**ingredient.model_dump()) for ingredient in spec.ingredients],
        )
        dish.ingredients = [(line.food, line.grams) for line in resolved]
    return out


async def _create(session: AsyncSession, user_id: int, dish: _NewDish, slots: set[str]) -> Dish:
    """El plato, dado de alta como los de una pauta en PDF (`_plato_de`)."""
    if dish.existing is not None:
        return dish.existing
    try:
        created = await _plato_de(
            session,
            user_id,
            PautaDishIn(
                name=dish.spec.name,
                slots=[s for s in SLOTS if s in slots],
                ingredients=[
                    DishIngredientIn(food_id=food.id, grams=grams)
                    for food, grams in dish.ingredients
                ],
            ),
        )
    except HTTPException as refusal:
        raise McpRefused(str(refusal.detail)) from refusal
    # Intocable es `is_block`, la decisión 21 de dieta-planificada.md §39: el
    # generador no le toca los gramos y el resto del día compensa.
    created.is_block = dish.spec.fixed
    await session.flush()
    return created


class _Pauta:
    """Una pauta del chat camino de la base: comprobada, con sus platos nuevos
    casados, dada de alta y con la semana propuesta. Lo comparten la vista
    previa —que lo deshace todo al acabar— y el guardado."""

    def __init__(self, session: AsyncSession, user_id: int, starts_on: date):
        self.session = session
        self.user_id = user_id
        self.starts_on = starts_on
        self.monday = starts_on - timedelta(days=starts_on.weekday())
        self.new: dict[str, _NewDish] = {}
        self.dishes: dict[int, Dish] = {}
        self.created: dict[str, Dish] = {}
        self.week: Week = {}
        self.pauta: Pauta | None = None

    async def build(self, meals: list[MealIn], dishes: list[NewDishIn]) -> None:
        self.week = _week(meals, dishes)
        ids = {d for d in self.week.values() if isinstance(d, int)}
        self.dishes = await _my_dishes(self.session, self.user_id, ids)
        self.new = await _new_dishes(self.session, self.user_id, dishes)
        for folded, dish in self.new.items():
            if dish.pending:
                continue
            slots = {slot for (_, slot), d in self.week.items() if d == folded}
            self.created[folded] = await _create(self.session, self.user_id, dish, slots)
        self.pauta = Pauta(
            user_id=self.user_id,
            active_from=self.monday,
            # Un plato nuevo a medio casar no entra: la vista previa reserva su
            # comida aparte (`pending_meals`) y el guardado no llega hasta aquí.
            entries=[
                PautaEntry(weekday=weekday, slot=slot, dish_id=self._dish_id(dish))
                for (weekday, slot), dish in sorted(self.week.items())
                if dish is None or self._dish_id(dish) is not None
            ],
        )
        self.session.add(self.pauta)
        await self.session.flush()

    def _dish_id(self, dish: int | str | None) -> int | None:
        if dish is None or isinstance(dish, int):
            return dish
        created = self.created.get(dish)
        return created.id if created else None

    @property
    def pending_meals(self) -> frozenset[tuple[int, str]]:
        """Las comidas cuyo plato nuevo aún tiene ingredientes sin casar."""
        return frozenset(
            key for key, dish in self.week.items() if isinstance(dish, str) and self.new[dish].pending
        )

    def _new_ids(self) -> set[int]:
        """Los platos dados de alta por este plan (no los tuyos que ya existían)."""
        return {self.created[f].id for f, d in self.new.items() if f in self.created and not d.existing}

    async def days(
        self, semana: Semana, filas, *, saved: bool, desde: date | None = None
    ) -> list[DayOut]:
        """Cada día de la semana con sus comidas, sus gramos y lo que suman. Sin
        guardar (`saved`), un plato nuevo aún no tiene id."""
        pending = self.pending_meals
        meals = await _meals_out(
            self.session,
            self.user_id,
            [f for f in filas if (f.log_date.weekday(), f.slot) not in pending],
            new_ids=self._new_ids(),
            saved=saved,
        )
        for weekday, slot in pending:
            meals[self.monday + timedelta(days=weekday)][slot] = MealOut(
                slot=slot,
                dish=self.new[self.week[(weekday, slot)]].spec.name,
                dish_id=None,
                new=True,
                counted=False,
                ingredients=[],
                kcal=None,
                protein=None,
            )
        return [
            _day(
                dia,
                [meals[dia][s] for s in SLOTS if s in meals[dia]],
                planned=dia >= self.starts_on,
                target=semana.objetivos.get(dia, {}).get("kcal"),
            )
            for dia in semana.dias
            if desde is None or dia >= desde
        ]


async def _meals_out(
    session: AsyncSession, user_id: int, filas, *, new_ids: set[int] = frozenset(), saved=True
) -> dict[date, dict[str, MealOut]]:
    """Las comidas de esas filas del plan, por día y hueco, con sus gramos y lo
    que suman. Sin guardar (`saved`), un plato nuevo (`new_ids`) aún no tiene id."""
    por_fila = await nutrientes_de_filas(session, filas, user_id)
    ids = {f.dish_id for f in filas if f.dish_id is not None}
    dishes = {d.id: d for d in await session.scalars(select(Dish).where(Dish.id.in_(ids)))}
    meals: dict[date, dict[str, MealOut]] = defaultdict(dict)
    for fila, (kcal, items, macros) in zip(filas, por_fila):
        # Un hueco de cocina no tiene plato y cuenta con la parte que guarda.
        dish = dishes.get(fila.dish_id)
        new = fila.dish_id in new_ids
        meals[fila.log_date][fila.slot] = MealOut(
            slot=fila.slot,
            dish=dish.name if dish else None,
            dish_id=fila.dish_id if saved or not new else None,
            cooking=dish is None,
            new=new,
            counted=True,
            fixed=bool(dish and dish.is_block),
            ingredients=[
                IngredientOut(food_id=i.food_id, name=i.food_name, grams=round(i.grams, 1))
                for i in items
            ],
            kcal=_rounded(kcal, 0),
            protein=_rounded((macros or {}).get("protein"), 1),
        )
    return meals


def _rounded(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)


def _day(dia: date, meals: list[MealOut], *, planned: bool, target: float | None) -> DayOut:
    # Lo que no cuenta —un plato a medio casar— queda fuera de la suma a
    # propósito: guarda su parte del día y no aporta nada hasta resolverse. Lo
    # que sí cuenta y no se sabe (una comida sin kcal) deja el día sin total:
    # sumarlo como cero daría un día más ligero de lo que es.
    counted = [m for m in meals if m.counted]
    kcal = [m.kcal for m in counted]
    protein = [m.protein for m in counted]
    total = round(sum(kcal)) if None not in kcal else None
    off = total - target if total is not None and target else None
    return DayOut(
        date=dia,
        weekday=WEEKDAYS[dia.weekday()],
        planned=planned,
        meals=meals,
        kcal=total,
        protein=round(sum(protein), 1) if None not in protein else None,
        target_kcal=target,
        off_target_kcal=round(off) if off is not None and abs(off) > target * ON_TARGET else None,
    )


def _cannot_plan(refusal: PlanImposible) -> McpRefused:
    return McpRefused(f"Fitit cannot plan the {refusal.slot or 'week'}: {refusal.motivo}")


# --- La pauta: la vista previa y el guardado ---------------------------------------


async def preview_plan(
    session: AsyncSession,
    user_id: int,
    today: date,
    meals: list[MealIn],
    dishes: list[NewDishIn],
) -> PlanPreview:
    """La semana que saldría con este plan, con las cantidades de Fitit. No
    guarda nada: hace lo mismo que guardarla, dentro de una transacción que se
    deshace al acabar, para que lo que se enseña sea lo que se guardaría."""
    pauta = _Pauta(session, user_id, today + timedelta(days=1))
    await pauta.build(meals, dishes)
    try:
        # Una pauta del chat fija todas las comidas, así que la semilla no elige
        # nada: la vista previa y el guardado dan los mismos gramos.
        semana = await proponer_semana(
            session, user_id, pauta.monday, reservados=pauta.pending_meals
        )
    except PlanImposible as refusal:
        raise _cannot_plan(refusal) from refusal
    preview = PlanPreview(
        starts_on=pauta.starts_on,
        active_from=pauta.monday,
        complete=not pauta.pending_meals,
        days=await pauta.days(semana, semana.filas(), saved=False),
        new_dishes=[d.out() for d in pauta.new.values()],
    )
    await session.rollback()
    return preview


async def save_plan(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    request_id: str,
    today: date,
    meals: list[MealIn],
    dishes: list[NewDishIn],
    user_confirmed: bool,
) -> PlanSaved:
    """Guarda el plan y planifica con él desde mañana. Todo o nada: con un
    ingrediente sin casar no se guarda ni el plato ni el plan."""
    if not user_confirmed:
        raise McpRefused(
            "the plan needs the user's yes: show them the preview with Fitit's amounts, wait "
            "for their OK and save it with user_confirmed"
        )
    if any(i.food_id is None for d in dishes for i in d.ingredients):
        raise McpRefused(
            "every ingredient needs its food id from the preview: preview the plan and send "
            "the ingredients it returns"
        )
    payload = {
        "meals": [m.model_dump(mode="json") for m in meals],
        "dishes": [d.model_dump(mode="json") for d in dishes],
    }

    async def work(_operation: McpOperation) -> PlanSaved:
        pauta = _Pauta(session, user_id, today + timedelta(days=1))
        await pauta.build(meals, dishes)
        if pending := [u.text for d in pauta.new.values() for u in d.unresolved]:
            raise McpRefused(
                f"these ingredients are not pinned down: {pending}; preview the plan again"
            )
        try:
            plan, semana = await planificar_desde(session, user_id, pauta.starts_on)
        except PlanImposible as refusal:
            raise _cannot_plan(refusal) from refusal
        ahead = sorted(
            (f for f in plan.entries if f.log_date >= pauta.starts_on),
            key=lambda f: (f.log_date, SLOTS.index(f.slot)),
        )
        return PlanSaved(
            plan_id=pauta.pauta.id,
            active_from=pauta.monday,
            starts_on=pauta.starts_on,
            dishes=[
                DishBrief(id=d.id, name=d.name, slots=d.slots.split(",") if d.slots else [])
                for d in pauta.created.values()
            ],
            days=await pauta.days(semana, ahead, saved=True, desde=pauta.starts_on),
        )

    return await _once(session, user_id, client_id, "save_plan", request_id, payload, work, PlanSaved)


# --- Un plato en una comida que no ha pasado ----------------------------------------


class PlanDishOut(BaseModel):
    date: date
    slot: str
    dish_id: int
    dish: str
    before: DayOut = Field(description="The day as it was planned.")
    after: DayOut = Field(description="The day as it is planned now.")


async def _plan_day(session: AsyncSession, user_id: int, day: date) -> DayOut:
    """Lo que el plan dice de ese día, con lo que suma y su objetivo."""
    filas = list(
        await session.scalars(
            select(PlanEntry)
            .join(Plan, Plan.id == PlanEntry.plan_id)
            .where(Plan.user_id == user_id, PlanEntry.log_date == day)
        )
    )
    meals = (await _meals_out(session, user_id, filas)).get(day, {})
    target = (await _objetivos(session, user_id, [day]))[day].get("kcal")
    return _day(day, [meals[s] for s in SLOTS if s in meals], planned=True, target=target)


# Lo que le falta a un ingrediente sin casar, dicho para que el chat lo arregle.
_UNRESOLVED = {
    "ambiguous": "is ambiguous",
    "missing": "is not in Fitit (look it up and create it with create_food)",
    "needs_amount": "needs its grams or pieces",
}


def _not_pinned_down(dish: NewDishIn, unresolved: list[Unresolved]) -> McpRefused:
    lines = []
    for u in unresolved:
        line = f'"{u.text}" {_UNRESOLVED[u.status]}'
        if u.candidates:
            line += ": " + ", ".join(f"{c.name} (food_id {c.id})" for c in u.candidates)
        lines.append(line)
    return McpRefused(
        f'nothing was planned and "{dish.name}" was not created; ' + "; ".join(lines)
        + ". Ask the user, then plan it again with each ingredient's food_id"
    )


async def _meal_to_plan(
    session: AsyncSession, user_id: int, today: date, day: date, slot: str
) -> PlanEntry:
    """La comida del plan que se va a cambiar. Lo pasado y lo ya contestado no
    se replanifica: lo comido se corrige en el diario."""
    meal = f"the {slot} of {day.isoformat()}"
    if day < today:
        raise McpRefused(
            f"{meal} has already passed: what was eaten is corrected in the diary "
            "(edit_entry), not in the plan"
        )
    fila = await session.scalar(
        select(PlanEntry)
        .join(Plan, Plan.id == PlanEntry.plan_id)
        .where(Plan.user_id == user_id, PlanEntry.log_date == day, PlanEntry.slot == slot)
    )
    if fila is None:
        raise McpRefused(f"nothing is planned for {meal}: save a plan first (save_plan)")
    if fila.status is not None:
        raise McpRefused(
            f"{meal} has already been said ({fila.status}): what was eaten is corrected in "
            "the diary (edit_entry), not in the plan"
        )
    return fila


async def _dish_to_plan(
    session: AsyncSession, user_id: int, slot: str, dish_id: int | None, new: NewDishIn | None
) -> Dish:
    """Uno de tus platos, o uno nuevo dado de alta aquí mismo como los de un plan
    (`_create`). Con un ingrediente sin casar no se da de alta nada."""
    if new is not None:
        dish = (await _new_dishes(session, user_id, [new]))[fold_exercise_name(new.name)]
        if dish.pending:
            raise _not_pinned_down(new, dish.unresolved)
        dish_id = (await _create(session, user_id, dish, {slot})).id
    await _my_dishes(session, user_id, {dish_id})
    return await session.scalar(
        select(Dish)
        .options(selectinload(Dish.ingredients))
        .where(Dish.id == dish_id)
        .execution_options(populate_existing=True)
    )


async def plan_dish(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    request_id: str,
    today: date,
    day: date,
    slot: str,
    dish_id: int | None,
    dish: NewDishIn | None = None,
) -> PlanDishOut:
    """Pone un plato en una comida del plan que no ha pasado: lo mismo que
    «Otros platos» (`poner_plato`), que en un hueco de cocina lo ajusta a la
    parte que guarda. Cambia lo que el plan dice, no el diario, y la comida
    sigue por confirmar. El plato es uno tuyo (`dish_id`) o uno nuevo (`dish`),
    con sus ingredientes casados como en `preview_plan`."""
    if (dish_id is None) == (dish is None):
        raise McpRefused(
            "give dish_id (one of the user's dishes) or dish (a new one with its "
            "ingredients), just one"
        )

    async def work(_operation: McpOperation) -> PlanDishOut:
        fila = await _meal_to_plan(session, user_id, today, day, slot)
        chosen = await _dish_to_plan(session, user_id, slot, dish_id, dish)
        before = await _plan_day(session, user_id, day)
        await poner_plato(session, user_id, fila, chosen)
        await session.flush()
        return PlanDishOut(
            date=day,
            slot=slot,
            dish_id=chosen.id,
            dish=chosen.name,
            before=before,
            after=await _plan_day(session, user_id, day),
        )

    payload = {
        "day": day.isoformat(),
        "slot": slot,
        "dish_id": dish_id,
        "dish": dish.model_dump(mode="json") if dish else None,
    }
    return await _once(
        session, user_id, client_id, "plan_dish", request_id, payload, work, PlanDishOut
    )


# --- La lista de la compra --------------------------------------------------------


class ShoppingItem(BaseModel):
    food_id: int
    name: str
    brand: str | None
    grams: float = Field(description="Grams to buy for the week, bone or peel included.")
    packages: int | None = Field(
        description="Whole packages to buy, when Fitit knows the pack size; null: sold by weight."
    )
    package_grams: float | None
    aisle: str
    shop: str | None = Field(
        description="Which of the user's shops to buy it at; null when they have not said."
    )


class ShoppingList(BaseModel):
    week_start: date
    planned: bool
    note: str | None = None
    items: list[ShoppingItem]


async def _week_to_buy(session: AsyncSession, user_id: int, today: date) -> date:
    """La semana que se va a comprar: la que viene si ya tiene plan —el domingo se
    compra para el lunes—; si no, la que está en curso si lo tiene; y si ninguna,
    la que viene, que es la que habría que planificar."""
    this_monday = today - timedelta(days=today.weekday())
    coming = this_monday + timedelta(days=7)
    planned = set(
        await session.scalars(
            select(Plan.week_start).where(
                Plan.user_id == user_id, Plan.week_start.in_((this_monday, coming))
            )
        )
    )
    if coming not in planned and this_monday in planned:
        return this_monday
    return coming


async def shopping_list(
    session: AsyncSession, user_id: int, today: date, week: date | None
) -> ShoppingList:
    """La lista de la app, tal cual: la misma función que `GET /plans/{semana}/shopping`.
    Sólo lee; mandarla a Taski es de la app."""
    week_start = (
        week - timedelta(days=week.weekday())
        if week is not None
        else await _week_to_buy(session, user_id, today)
    )
    por_pasillo = await lista_de_la_semana(session, user_id, week_start)
    if por_pasillo is None:
        # Sin plan no hay lista: no es «no hace falta nada», y el chat lo dice.
        return ShoppingList(
            week_start=week_start,
            planned=False,
            note=f"There is no plan for the week of {week_start.isoformat()}: "
            "no shopping list can come from it.",
            items=[],
        )
    return ShoppingList(
        week_start=week_start,
        planned=True,
        items=[
            ShoppingItem(
                food_id=a.food_id,
                name=a.name,
                brand=a.brand,
                grams=a.grams,
                packages=a.packs,
                package_grams=a.package_grams,
                aisle=aisle,
                shop=a.shop,
            )
            for aisle, articulos in por_pasillo.items()
            for a in articulos
        ],
    )
