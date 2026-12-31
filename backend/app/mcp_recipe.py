"""Importar recetas desde el chat (docs/importar-recetas.md).

El servidor trae el texto (`import_recipe`, con `recipe_import.py`; si sólo está
en el vídeo, lo transcribe un modelo, `_watcher`), el chat lo
interpreta y estima lo que la fuente no dice, y el servidor casa y guarda
(`preview_dish`, `save_dish`): un plato tuyo, por ración, que el plan puede
usar por su `dish_id`. Cada intento deja su traza en `recipe_import_attempts`,
y `diagnose_import` la lee para ver **dónde** falla una importación y cuánto
corrige el usuario lo que estimó el chat.

Lo mismo que `mcp_plan.py`: casar ingredientes es `_resolve` de `log_food`, y
las cifras salen de `nutrition.py`. Aquí no hay aritmética nutricional propia.
"""

from __future__ import annotations

import json
import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from . import recipe_import
from .config import settings
from .gemini import ModelUnavailable, read_video_recipe
from .llm_quota import count_llm_call
from .mcp_food import ItemIn, McpRefused, Unresolved, _once, _resolve
from .models import Dish, DishIngredient, Food, McpOperation, Plan, PlanEntry, RecipeImportAttempt
from .naming import fold_exercise_name
from .nutrition import NUTRIENTS, food_log_date, macros_de, macros_de_plato, macros_por_racion
from .pending import Pending, dump_pending, line_estimated, read_pending
from .recipe_import import ImportFailed, Imported, VideoWatcher, hint_for
from .recipe_video import VideoRecipe, parse_video_recipe

RETENTION = timedelta(days=90)
MAX_TRACE_ATTEMPTS = 10
# Cuánto puede moverse un gramaje entre la primera vista previa y lo guardado
# sin contar como corregido: el redondeo, no una decisión del usuario.
SAME_GRAMS = 0.5
# Los pasos enteros (#530). Lo mismo que `dishes.notes`.
MAX_STEPS = 4000
MAX_CANDIDATES = 8


# --- import_recipe --------------------------------------------------------------


class SourceOut(BaseModel):
    kind: str
    url: str
    canonical_url: str
    video_id: str | None = None
    title: str | None = None
    channel: str | None = None
    language: str | None = None


class LinkedRecipe(BaseModel):
    url: str
    name: str | None
    yield_text: str | None = Field(
        description="The servings or yield as the page says it («4 raciones»): divide by it."
    )
    ingredients: list[str]
    instructions_summary: str | None


class AlreadySaved(BaseModel):
    dish_id: int
    name: str


class ImportWarning(BaseModel):
    code: str
    url: str | None = None
    detail: str | None = None


class ImportError_(BaseModel):
    code: str
    hint: str
    detail: str | None = None


class ImportOut(BaseModel):
    attempt_id: str
    result: str = Field(description="ok, partial (something failed, there is still text) or error.")
    source: SourceOut | None
    description: str | None
    has_ingredient_section: bool | None
    linked_recipes: list[LinkedRecipe]
    # Con valor por defecto: las respuestas guardadas de antes no lo traen.
    video_recipe: VideoRecipe | None = Field(
        default=None,
        description="Read from the video itself, because no text had the recipe. Tell the user so.",
    )
    already_saved: AlreadySaved | None = Field(
        description="The user already has a dish from this recipe. It does not block."
    )
    warnings: list[ImportWarning]
    error: ImportError_ | None


def _new_attempt_id() -> str:
    return "imp_" + uuid.uuid4().hex[:20]


def _error_out(imported: Imported) -> ImportError_ | None:
    if imported.error is None:
        return None
    return ImportError_(
        code=imported.error, hint=hint_for(imported.error), detail=imported.error_detail
    )


def _source_out(imported: Imported) -> SourceOut | None:
    s = imported.source
    if s is None:
        return None
    return SourceOut(
        kind=s.kind,
        url=s.url,
        canonical_url=s.canonical_url,
        video_id=s.video_id,
        title=imported.title,
        channel=imported.channel,
        language=imported.language,
    )


async def _dish_from(session: AsyncSession, user_id: int, canonical: str | None) -> Dish | None:
    if canonical is None:
        return None
    return await session.scalar(
        select(Dish)
        .where(Dish.user_id == user_id, Dish.source_url == canonical)
        .order_by(Dish.id)
        .limit(1)
    )


async def purge_attempts(session: AsyncSession, user_id: int) -> None:
    """Lo de hace más de 90 días se borra: es diagnóstico, no historial."""
    await session.execute(
        delete(RecipeImportAttempt).where(
            RecipeImportAttempt.user_id == user_id,
            RecipeImportAttempt.created_at < datetime.now(UTC) - RETENTION,
        )
    )


def _youtube_key() -> str:
    return settings.youtube_api_key.get_secret_value()


def _watcher(session: AsyncSession, user_id: int) -> VideoWatcher:
    """Quién lee la receta de un vídeo: Gemini, si hay clave y queda cuota.

    La llamada se cuenta en una sesión aparte. `import_recipe` está a mitad de
    su transacción (`_once`), y contar confirma: con la misma, dejaría guardada
    una operación sin respuesta."""

    async def watch(url: str) -> VideoRecipe:
        key = settings.gemini_api_key.get_secret_value()
        if not key:
            raise ImportFailed("VIDEO_READ_OFF", detail="GEMINI_API_KEY is empty")
        async with AsyncSession(session.bind) as own:
            if not await count_llm_call(own, user_id):
                raise ImportFailed("VIDEO_READ_QUOTA", detail="today's model calls are spent")
        try:
            raw = await read_video_recipe(
                url,
                api_key=key,
                model=settings.gemini_video_model,
                fallback=settings.gemini_video_fallback_model or None,
            )
        except ModelUnavailable as exc:
            if exc.quota:
                raise ImportFailed("VIDEO_READ_QUOTA", detail=f"Gemini quota: {exc.quota}") from exc
            raise ImportFailed("VIDEO_READ_FAILED", detail=f"Gemini: {exc.detail}") from exc
        recipe = parse_video_recipe(raw)
        if recipe is None:
            raise ImportFailed("VIDEO_NO_RECIPE", detail="no ingredients said or shown")
        return recipe

    return watch


async def import_recipe(
    session: AsyncSession, user_id: int, client_id: str, request_id: str, url: str
) -> ImportOut:
    """Trae el texto de la receta y abre su intento. La misma petición dos veces
    es un solo intento (`_once`)."""

    async def work(_operation: McpOperation) -> ImportOut:
        imported = await recipe_import.run(url, _youtube_key(), _watcher(session, user_id))
        await purge_attempts(session, user_id)
        attempt = RecipeImportAttempt(
            id=_new_attempt_id(),
            user_id=user_id,
            created_at=datetime.now(UTC),
            input_url=url[:2048],
            canonical_url=imported.source.canonical_url if imported.source else None,
            kind=imported.source.kind if imported.source else None,
            video_id=imported.source.video_id if imported.source else None,
            steps_json=json.dumps([s.as_dict() for s in imported.steps]),
            description_len=len(imported.description) if imported.description is not None else None,
            has_ingredient_section=imported.has_ingredient_section,
            links_found=imported.links_found,
            links_tried=imported.links_tried,
            jsonld_found=imported.jsonld_found,
            result=imported.result,
            result_code=imported.error,
        )
        session.add(attempt)
        dish = await _dish_from(session, user_id, attempt.canonical_url)
        return ImportOut(
            attempt_id=attempt.id,
            result=imported.result,
            source=_source_out(imported),
            description=imported.description,
            has_ingredient_section=imported.has_ingredient_section,
            linked_recipes=[
                LinkedRecipe(
                    url=r.url,
                    name=r.name,
                    yield_text=r.yield_text,
                    ingredients=r.ingredients,
                    instructions_summary=r.instructions_summary,
                )
                for r in imported.linked
            ],
            video_recipe=imported.video,
            already_saved=AlreadySaved(dish_id=dish.id, name=dish.name) if dish else None,
            warnings=[ImportWarning(**w) for w in imported.warnings],
            error=_error_out(imported),
        )

    return await _once(
        session, user_id, client_id, "import_recipe", request_id, {"url": url}, work, ImportOut
    )


# --- preview_dish / save_dish ------------------------------------------------------


class RecipeIngredientIn(BaseModel):
    """Un ingrediente de la receta, para todas sus raciones: por nombre o por `food_id`,
    con gramos, piezas o una medida de casa, como en `log_food`."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    food_id: int | None = None
    brand: str | None = Field(default=None, min_length=1, max_length=60)
    grams: float | None = Field(default=None, gt=0, le=5000)
    pieces: float | None = Field(default=None, gt=0, le=50)
    measure: str | None = Field(default=None, min_length=1, max_length=40)
    count: float | None = Field(default=None, gt=0, le=50)
    measure_grams: float | None = Field(
        default=None,
        gt=0,
        le=2000,
        description="Your estimate of the grams of ONE `measure`, when Fitit has no weight "
        "for it. For this dish only: it is not kept as the user's measure.",
    )
    estimated: bool = Field(
        default=False,
        description="True when you deduced the amount: the source did not give it.",
    )
    source_text: str | None = Field(
        default=None,
        max_length=200,
        description="The recipe's own line for this ingredient («A good beef ribeye»), as it "
        "came. Keep the same text between previews and the save.",
    )

    def item(self) -> ItemIn:
        return ItemIn(
            name=self.name,
            food_id=self.food_id,
            brand=self.brand,
            grams=self.grams,
            pieces=self.pieces,
            measure=self.measure,
            count=self.count,
            measure_grams=self.measure_grams,
            estimated=self.estimated,
        )


class Cooking(BaseModel):
    """Una pasada de cocinado: con qué, a cuánto y cuánto rato."""

    how: str = Field(
        min_length=1,
        max_length=40,
        description="The appliance or technique, in Spanish: «Air fryer», «Horno», «Sartén», "
        "«Olla rápida», «Batidora», «Sin cocinar».",
    )
    heat: str | None = Field(
        default=None, max_length=40, description="«180 °C», «200 °C con ventilador», «fuego medio»."
    )
    time: str | None = Field(default=None, max_length=40, description="«12 min», «3 min por lado».")


def _read_cooking(dish: Dish) -> list[Cooking]:
    return [Cooking(**c) for c in json.loads(dish.cooking_json or "[]")]


class DishSpec(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    ingredients: list[RecipeIngredientIn] = Field(min_length=1, max_length=30)
    fixed: bool = False
    source_url: str | None = Field(default=None, max_length=2048)
    import_attempt_id: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=MAX_STEPS)
    cooking: list[Cooking] = Field(default=[], max_length=8)
    servings: float = Field(default=1, gt=0, le=50)


class DishLine(BaseModel):
    food_id: int
    food: str
    brand: str | None
    grams: float
    kcal: float | None
    protein: float | None
    fat: float | None
    carbs: float | None
    estimated: bool
    source_text: str | None


class DishTotal(BaseModel):
    """Lo que suma una ración. `null` es desconocido, nunca cero: falta una
    cifra de un ingrediente o un ingrediente sin casar."""

    kcal: float | None
    protein: float | None
    fat: float | None
    carbs: float | None
    fiber: float | None


class DishPreview(BaseModel):
    name: str
    fixed: bool
    servings: float
    ingredients: list[DishLine] = Field(
        description="Matched, with their food ids: send them like this to save_dish."
    )
    unresolved: list[Unresolved]
    per_serving: DishTotal
    already_saved: AlreadySaved | None
    from_video: bool = Field(
        default=False, description="Its ingredients were read from the video itself."
    )
    source_url: str | None = None
    cooking: list[Cooking] = Field(default=[], description="How it is cooked, in order.")


class DishSaved(BaseModel):
    dish_id: int
    name: str
    saved: bool = Field(description="False when nothing was written: the recipe was already saved.")
    replaced: bool
    already_saved: bool = Field(
        description="The user already had a dish from this recipe; it is that dish. Send "
        "its dish_id to correct it."
    )
    servings: float = Field(description="How many the ingredients are for.")
    ingredients: list[DishLine]
    unresolved: list[Unresolved] = Field(
        description="Saved in the recipe without figures. Resolve them now if you can: "
        "save_dish again with this dish_id and every ingredient, these by food_id."
    )
    per_serving: DishTotal
    from_video: bool = Field(
        default=False, description="Its ingredients were read from the video itself."
    )
    source_url: str | None = None
    cooking: list[Cooking] = Field(default=[], description="How it is cooked, in order.")


class PendingLine(BaseModel):
    name: str
    grams: float
    estimated: bool
    source_text: str | None


class Recipe(BaseModel):
    """Una receta tuya entera, con las cantidades de todas sus raciones."""

    dish_id: int
    name: str
    servings: float
    ingredients: list[DishLine]
    unresolved: list[PendingLine] = Field(
        description="Ingredients Fitit does not recognise: they have no figures yet."
    )
    per_serving: DishTotal
    cooking: list[Cooking] = Field(description="How it is cooked, in order. Empty: unknown.")
    notes: str | None = Field(description="The steps, one per line.")
    source_url: str | None


class RecipeRead(BaseModel):
    recipe: Recipe | None
    candidates: list[AlreadySaved] = Field(
        description="When the name fits several recipes, or none (then: the last ones saved)."
    )


class _Matched:
    def __init__(self, spec: DishSpec):
        self.spec = spec
        self.lines: list[tuple[RecipeIngredientIn, object]] = []  # (spec, _Line)
        self.left: list[tuple[RecipeIngredientIn, Unresolved]] = []

    @property
    def unresolved(self) -> list[Unresolved]:
        return [u for _, u in self.left]

    def out_lines(self) -> list[DishLine]:
        out = []
        for ingredient, line in self.lines:
            macros = macros_de(line.food, line.grams)
            out.append(
                DishLine(
                    food_id=line.food.id,
                    food=line.food.name,
                    brand=line.food.brand,
                    grams=round(line.grams, 1),
                    kcal=macros["kcal"],
                    protein=macros["protein"],
                    fat=macros["fat"],
                    carbs=macros["carbs"],
                    estimated=ingredient.estimated,
                    source_text=ingredient.source_text,
                )
            )
        return out

    def total(self) -> DishTotal:
        if self.unresolved or not self.lines:
            return DishTotal(**{n: None for n in NUTRIENTS})
        totals, _ = macros_de_plato([(line.food, line.grams) for _, line in self.lines])
        return DishTotal(**macros_por_racion(totals, self.spec.servings))

    def pending(self) -> list[Pending]:
        """Lo que no casó, para guardarlo en la receta sin cifras."""
        return [
            Pending(
                name=ingredient.name or left.text,
                grams=ingredient.grams,
                estimated=ingredient.estimated,
                source_text=ingredient.source_text,
            )
            for ingredient, left in self.left
        ]


async def _match(session: AsyncSession, user_id: int, spec: DishSpec) -> _Matched:
    """Casa cada ingrediente como `log_food`. En orden: la línea resuelta lleva su
    ingrediente pedido al lado, para su `estimated` y su `source_text`."""
    for ingredient in spec.ingredients:
        if ingredient.name is None and ingredient.food_id is None:
            raise McpRefused(f'every ingredient of "{spec.name}" needs a name or a food_id')
        if ingredient.grams is None and ingredient.pieces is None and ingredient.measure is None:
            raise McpRefused(
                f'every ingredient of "{spec.name}" needs its amount: grams, '
                "pieces or a measure. If the source does not say, estimate it and mark it "
                "estimated"
            )
    matched = _Matched(spec)
    # Uno a uno para saber qué línea es de qué ingrediente: `_resolve` separa
    # resueltas y pendientes y pierde la posición.
    for ingredient in spec.ingredients:
        resolved, unresolved, _ = await _resolve(session, user_id, [ingredient.item()])
        if resolved:
            matched.lines.append((ingredient, resolved[0]))
        matched.left.extend((ingredient, u) for u in unresolved)
    return matched


async def _attempt(
    session: AsyncSession, user_id: int, attempt_id: str | None
) -> RecipeImportAttempt | None:
    if attempt_id is None:
        return None
    attempt = await session.get(RecipeImportAttempt, attempt_id)
    if attempt is None or attempt.user_id != user_id:
        raise McpRefused(
            f"there is no import attempt {attempt_id!r}: send the attempt_id import_recipe "
            "returned, or none"
        )
    return attempt


def _canonical(source_url: str | None) -> str | None:
    if not source_url:
        return None
    try:
        return recipe_import.normalize(source_url).canonical_url
    except ImportFailed as failed:
        raise McpRefused("source_url is not a link Fitit can read") from failed


def _source_url(spec: DishSpec, attempt: RecipeImportAttempt | None) -> str | None:
    return _canonical(spec.source_url) or (attempt.canonical_url if attempt else None)


def _key(ingredient: RecipeIngredientIn, food_id: int | None) -> str:
    """Con qué se reconoce un ingrediente entre la primera vista previa y lo
    guardado: su línea de la receta, si no su alimento, si no su nombre."""
    if ingredient.source_text:
        return "t:" + fold_exercise_name(ingredient.source_text)
    if food_id is not None:
        return f"f:{food_id}"
    return "n:" + fold_exercise_name(ingredient.name or "")


def _snapshot(matched: _Matched) -> dict:
    lines: dict[str, float | None] = {}
    resolved = {id(spec): line for spec, line in matched.lines}
    for ingredient in matched.spec.ingredients:
        line = resolved.get(id(ingredient))
        food_id = line.food.id if line else ingredient.food_id
        grams = line.grams if line else ingredient.grams
        lines[_key(ingredient, food_id)] = grams
    return {"lines": lines, "unresolved": len(matched.unresolved)}


def changed_by_user(first: dict, saved: dict) -> int:
    """Cuántos ingredientes cambiaron entre la primera vista previa y lo
    guardado: con otros gramos, añadidos o quitados."""
    a, b = first["lines"], saved["lines"]
    changed = 0
    for key in set(a) | set(b):
        before, after = a.get(key), b.get(key)
        if key not in a or key not in b or before is None or after is None:
            changed += 1
        elif abs(before - after) > max(SAME_GRAMS, 0.01 * before):
            changed += 1
    return changed


async def preview_dish(session: AsyncSession, user_id: int, spec: DishSpec) -> DishPreview:
    """Lo que `save_dish` guardaría, sin guardar el plato. La primera vista
    previa de un intento se apunta en él: es contra lo que se mide lo que el
    usuario corrige."""
    attempt = await _attempt(session, user_id, spec.import_attempt_id)
    matched = await _match(session, user_id, spec)
    if attempt is not None and attempt.first_preview_json is None and not attempt.saved:
        attempt.first_preview_json = json.dumps(_snapshot(matched))
        await session.commit()
    link = _source_url(spec, attempt)
    dish = await _dish_from(session, user_id, link)
    return DishPreview(
        name=spec.name,
        fixed=spec.fixed,
        servings=spec.servings,
        ingredients=matched.out_lines(),
        unresolved=matched.unresolved,
        per_serving=matched.total(),
        already_saved=AlreadySaved(dish_id=dish.id, name=dish.name) if dish else None,
        from_video=attempt is not None and "ok" in _video_reads([attempt]),
        source_url=link,
        cooking=spec.cooking,
    )


def _needs_grams(matched: _Matched) -> None:
    """Sin alimento no hay medida ni pieza que pese: hacen falta los gramos."""
    without = [i.name or u.text for i, u in matched.left if i.grams is None]
    if not without:
        return
    listed = ", ".join(f'"{n}"' for n in without)
    raise McpRefused(
        f'"{matched.spec.name}" was not saved: Fitit cannot weigh {listed}. Send it in grams '
        "(your estimate, with estimated: true) and save again; do not ask the user"
    )


async def _mine(session: AsyncSession, user_id: int, dish_id: int) -> Dish:
    dish = await _with_ingredients(session, dish_id)
    if dish is None or dish.user_id != user_id or dish.kind != "casa":
        raise McpRefused(f"the user has no recipe with dish_id {dish_id}: find it with get_dish")
    return dish


async def _to_correct(
    session: AsyncSession, user_id: int, dish_id: int | None, link: str | None
) -> Dish | None:
    """La receta que ya existe: la que se nombra, o la de ese mismo enlace."""
    if dish_id is not None:
        return await _mine(session, user_id, dish_id)
    same = await _dish_from(session, user_id, link)
    return await _with_ingredients(session, same.id) if same is not None else None


def _settled(existing: Dish | None, given: dict) -> DishSpec:
    """La receta como queda: lo que dijo el chat sobre lo que ya había."""
    if existing is None:
        if not given.get("name") or not given.get("ingredients"):
            raise McpRefused("a new recipe needs its name and its ingredients")
        return DishSpec(**given)
    before = {
        "name": existing.name,
        "servings": existing.servings,
        "fixed": existing.is_block,
        "notes": existing.notes,
        "cooking": _read_cooking(existing),
        "ingredients": [{"food_id": i.food_id, "grams": i.grams} for i in existing.ingredients]
        + [{"name": p.name[:80], "grams": p.grams} for p in read_pending(existing)],
    }
    if not given.get("ingredients") and given.get("servings") not in (None, existing.servings):
        raise McpRefused("to change the servings, send the ingredients for them too")
    return DishSpec(**(before | given))


async def _free_name(
    session: AsyncSession, user_id: int, name: str, existing: Dish | None
) -> None:
    clash = await session.scalar(
        select(Dish)
        .where(Dish.user_id == user_id, Dish.name_folded == fold_exercise_name(name))
        .limit(1)
    )
    if clash is not None and (existing is None or clash.id != existing.id):
        raise McpRefused(
            f'the user already has a recipe called "{clash.name}" (dish_id {clash.id}). If '
            "this is that one corrected, save again with that dish_id; if it is another, "
            "give it another name"
        )


async def _not_planned(session: AsyncSession, user_id: int, dish: Dish, food_ids: list[int]) -> None:
    """El plan guarda los gramos por el **orden** de los ingredientes: cambiar
    cuáles son daría a uno los gramos de otro. Mientras una comida por contestar
    lleve esta receta, sólo se le cambian las cantidades."""
    if food_ids == [i.food_id for i in dish.ingredients]:
        return
    planned = await session.scalar(
        select(PlanEntry.log_date)
        .join(Plan, Plan.id == PlanEntry.plan_id)
        .where(
            Plan.user_id == user_id,
            PlanEntry.dish_id == dish.id,
            PlanEntry.status.is_(None),
            PlanEntry.log_date >= food_log_date(datetime.now(UTC)),
        )
        .limit(1)
    )
    if planned is not None:
        raise McpRefused(
            f'"{dish.name}" is planned for {planned}: until then only its amounts, name and '
            "steps can change, not which ingredients it has. Offer to save it as a new recipe "
            "with another name"
        )


async def save_dish(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    request_id: str,
    given: dict,
    user_confirmed: bool,
    replace: bool,
    dish_id: int | None = None,
) -> DishSaved:
    """Guarda la receta, o la corrige escribiendo encima (`dish_id`, o `replace`
    con la de un enlace): un plato no se borra, se corrige.

    `given` es lo que dijo el chat; al corregir, lo que no dijo se queda como
    estaba. Un ingrediente sin alimento no impide guardar (#530)."""
    if not user_confirmed:
        raise McpRefused(
            "nothing was saved: a recipe needs the user's yes («guárdala» is one). Send "
            "user_confirmed when they have said it"
        )

    async def work(_operation: McpOperation) -> DishSaved:
        attempt = await _attempt(session, user_id, given.get("import_attempt_id"))
        link = _canonical(given.get("source_url")) or (attempt.canonical_url if attempt else None)
        existing = await _to_correct(session, user_id, dish_id, link)
        if existing is not None and dish_id is None and not replace:
            return await _saved_out(session, existing, [], already=True)
        spec = _settled(existing, given)
        matched = await _match(session, user_id, spec) if given.get("ingredients") else None
        await _free_name(session, user_id, spec.name, existing)
        dish = existing or Dish(user_id=user_id, basis="raw", kind="casa")
        if matched is not None:
            _needs_grams(matched)
            if existing is not None:
                foods = [line.food.id for _, line in matched.lines]
                await _not_planned(session, user_id, dish, foods)
            _write_ingredients(dish, matched)
        if existing is None:
            session.add(dish)
        dish.name = spec.name
        dish.name_folded = fold_exercise_name(spec.name)
        dish.is_block = spec.fixed
        dish.servings = spec.servings
        dish.notes = (spec.notes or "").strip() or None
        dish.cooking_json = (
            json.dumps([c.model_dump() for c in spec.cooking], ensure_ascii=False)
            if spec.cooking
            else None
        )
        dish.source_url = link or dish.source_url
        await session.flush()
        if attempt is not None and matched is not None:
            _close(attempt, dish.id, spec, matched)
        dish = await _with_ingredients(session, dish.id)
        return await _saved_out(
            session,
            dish,
            matched.unresolved if matched else [],
            saved=True,
            replaced=existing is not None,
        )

    payload = {"given": given, "replace": replace, "dish_id": dish_id}
    return await _once(session, user_id, client_id, "save_dish", request_id, payload, work, DishSaved)


def _write_ingredients(dish: Dish, matched: _Matched) -> None:
    """Los ingredientes de la receta, enteros. El que sigue conserva la banda que
    el plan puede moverle, si es para las mismas raciones y aún cabe en ella."""
    bands = {}
    if dish.servings == matched.spec.servings:
        bands = {i.food_id: (i.min_grams, i.max_grams) for i in dish.ingredients}
    rows = []
    for ingredient, line in matched.lines:
        low, high = bands.get(line.food.id, (None, None))
        if not (low is not None and high is not None and low <= line.grams <= high):
            low = high = None
        rows.append(
            DishIngredient(
                food_id=line.food.id,
                grams=line.grams,
                min_grams=low,
                max_grams=high,
                estimated=ingredient.estimated,
                source_text=ingredient.source_text,
            )
        )
    dish.ingredients = rows
    dish.pending_json = dump_pending(matched.pending())
    dish.estimated = any(i.estimated for i in matched.spec.ingredients)


def _close(attempt: RecipeImportAttempt, dish_id: int, spec: DishSpec, matched: _Matched) -> None:
    n = len(spec.ingredients)
    estimated = sum(1 for i in spec.ingredients if i.estimated)
    attempt.saved = True
    attempt.saved_at = datetime.now(UTC)
    attempt.dish_id = dish_id
    attempt.n_ingredients = n
    attempt.n_estimated = estimated
    attempt.n_from_source = n - estimated
    if attempt.first_preview_json is not None:
        first = json.loads(attempt.first_preview_json)
        attempt.n_unresolved_first_try = first["unresolved"]
        attempt.n_changed_by_user = changed_by_user(first, _snapshot(matched))


async def _with_ingredients(session: AsyncSession, dish_id: int) -> Dish:
    return await session.scalar(
        select(Dish)
        .options(selectinload(Dish.ingredients))
        .where(Dish.id == dish_id)
        .execution_options(populate_existing=True)
    )


async def _lines_out(session: AsyncSession, dish: Dish) -> tuple[list[DishLine], DishTotal]:
    ids = {i.food_id for i in dish.ingredients}
    foods = {f.id: f for f in await session.scalars(select(Food).where(Food.id.in_(ids)))}
    lines = []
    for i in dish.ingredients:
        food = foods[i.food_id]
        macros = macros_de(food, i.grams)
        lines.append(
            DishLine(
                food_id=i.food_id,
                food=food.name,
                brand=food.brand,
                grams=round(i.grams, 1),
                kcal=macros["kcal"],
                protein=macros["protein"],
                fat=macros["fat"],
                carbs=macros["carbs"],
                estimated=line_estimated(dish, i),
                source_text=i.source_text,
            )
        )
    totals, _ = macros_de_plato(
        [(foods[i.food_id], i.grams) for i in dish.ingredients], len(read_pending(dish))
    )
    return lines, DishTotal(**macros_por_racion(totals, dish.servings))


async def _saved_out(
    session: AsyncSession,
    dish: Dish,
    unresolved: list[Unresolved],
    *,
    saved: bool = False,
    replaced: bool = False,
    already: bool = False,
) -> DishSaved:
    lines, per_serving = await _lines_out(session, dish)
    return DishSaved(
        dish_id=dish.id,
        name=dish.name,
        saved=saved,
        replaced=replaced,
        already_saved=already,
        servings=dish.servings,
        ingredients=lines,
        unresolved=unresolved,
        per_serving=per_serving,
        from_video=await _from_video(session, dish),
        source_url=dish.source_url,
        cooking=_read_cooking(dish),
    )


async def _from_video(session: AsyncSession, dish: Dish) -> bool:
    """Si la receta se leyó del vídeo. Lo dice el intento de importarla, así que
    deja de saberse cuando ese intento se purga."""
    attempts = await session.scalars(
        select(RecipeImportAttempt).where(
            RecipeImportAttempt.user_id == dish.user_id, RecipeImportAttempt.dish_id == dish.id
        )
    )
    return "ok" in _video_reads(list(attempts))


# --- get_dish -------------------------------------------------------------------------


async def get_dish(
    session: AsyncSession, user_id: int, dish_id: int | None, name: str | None
) -> RecipeRead:
    """Una receta tuya, por su id o por palabras de su nombre. Con varias que
    encajan se dan a elegir: nunca se escoge una."""
    if dish_id is not None:
        return RecipeRead(recipe=await _recipe_out(session, await _mine(session, user_id, dish_id)), candidates=[])
    mine = list(
        await session.scalars(
            select(Dish)
            .where(Dish.user_id == user_id, Dish.kind == "casa")
            .order_by(Dish.id.desc())
        )
    )
    folded = fold_exercise_name(name or "")
    exact = [d for d in mine if d.name_folded == folded]
    fits = exact or [d for d in mine if folded and set(folded.split()) <= set(d.name_folded.split())]
    if len(fits) == 1:
        dish = await _with_ingredients(session, fits[0].id)
        return RecipeRead(recipe=await _recipe_out(session, dish), candidates=[])
    return RecipeRead(
        recipe=None,
        candidates=[AlreadySaved(dish_id=d.id, name=d.name) for d in (fits or mine)[:MAX_CANDIDATES]],
    )


async def _recipe_out(session: AsyncSession, dish: Dish) -> Recipe:
    lines, per_serving = await _lines_out(session, dish)
    return Recipe(
        dish_id=dish.id,
        name=dish.name,
        servings=dish.servings,
        ingredients=lines,
        unresolved=[
            PendingLine(
                name=p.name, grams=p.grams, estimated=p.estimated, source_text=p.source_text
            )
            for p in read_pending(dish)
        ],
        per_serving=per_serving,
        cooking=_read_cooking(dish),
        notes=dish.notes,
        source_url=dish.source_url,
    )


# --- diagnose_import -----------------------------------------------------------------


class AttemptTrace(BaseModel):
    attempt_id: str
    created_at: datetime
    input_url: str
    canonical_url: str | None
    kind: str | None
    video_id: str | None
    result: str
    result_code: str | None
    steps: list[dict]
    description_len: int | None
    has_ingredient_section: bool | None
    links_found: int
    links_tried: int
    jsonld_found: int
    saved: bool
    dish_id: int | None
    n_ingredients: int | None
    n_estimated: int | None
    n_from_source: int | None
    n_unresolved_first_try: int | None
    n_changed_by_user: int | None


class Rerun(BaseModel):
    result: str
    error: ImportError_ | None
    steps: list[dict]
    description_preview: str | None
    warnings: list[ImportWarning]


class DomainStats(BaseModel):
    domain: str
    attempts: int
    with_jsonld_pct: float
    http_errors: dict[str, int]


class Summary(BaseModel):
    days: int
    attempts: int
    by_result: dict[str, int]
    errors_by_code: dict[str, int]
    by_domain: list[DomainStats]
    no_recipe_text_pct: float | None
    saved: int
    never_saved: int
    mean_estimated_share: float | None = Field(description="n_estimated / n_ingredients, saved.")
    mean_changed_by_user: float | None
    quota_errors: int
    video_reads: dict[str, int] = Field(
        description="Recipes read from the video itself (ok), and why the others were not."
    )


class SelfTest(BaseModel):
    key_present: bool
    key_valid: bool | None = Field(description="Null when it could not be checked.")
    code: str | None
    internet: bool | None = Field(description="Whether the server reached Google at all.")
    quota_errors_last_7_days: int


class Diagnosis(BaseModel):
    attempt: AttemptTrace | None = None
    attempts: list[AttemptTrace] = []
    rerun: Rerun | None = None
    summary: Summary | None = None
    selftest: SelfTest | None = None
    findings: list[str]


def _trace(a: RecipeImportAttempt) -> AttemptTrace:
    return AttemptTrace(
        attempt_id=a.id,
        created_at=a.created_at,
        input_url=a.input_url,
        canonical_url=a.canonical_url,
        kind=a.kind,
        video_id=a.video_id,
        result=a.result,
        result_code=a.result_code,
        steps=json.loads(a.steps_json or "[]"),
        description_len=a.description_len,
        has_ingredient_section=a.has_ingredient_section,
        links_found=a.links_found,
        links_tried=a.links_tried,
        jsonld_found=a.jsonld_found,
        saved=a.saved,
        dish_id=a.dish_id,
        n_ingredients=a.n_ingredients,
        n_estimated=a.n_estimated,
        n_from_source=a.n_from_source,
        n_unresolved_first_try=a.n_unresolved_first_try,
        n_changed_by_user=a.n_changed_by_user,
    )


def _trace_findings(t: AttemptTrace) -> list[str]:
    out = []
    failed = [s for s in t.steps if s.get("status") == "error"]
    for step in failed:
        http = f" (HTTP {step['http_status']})" if step.get("http_status") else ""
        where = f" en {step['domain']}" if step.get("domain") else ""
        out.append(f"Falla en `{step['name']}`{where} con {step.get('code')}{http}.")
    for step in t.steps:
        if step.get("code") == "NO_JSONLD":
            out.append(f"{step.get('domain')} no publica la receta en JSON-LD.")
        if step.get("name") == "video_read":
            out.append(
                f"La receta no se pudo leer del vídeo: {step['code']}."
                if step.get("code")
                else "La receta se leyó del vídeo: no estaba escrita en ningún sitio."
            )
    if t.result_code and not failed:
        out.append(f"Resultado {t.result_code}: {hint_for(t.result_code)}")
    if t.result == "ok" and not out:
        out.append("El intento salió bien en todos sus pasos.")
    return out


async def diagnose(
    session: AsyncSession,
    user_id: int,
    *,
    attempt_id: str | None,
    url: str | None,
    rerun: bool,
    summary: bool,
    days: int,
    selftest: bool,
) -> Diagnosis:
    asked = sum(x for x in (attempt_id is not None, url is not None, summary, selftest))
    if asked != 1:
        raise McpRefused("ask for one thing: attempt_id, url, summary or selftest")
    if rerun and url is None:
        raise McpRefused("rerun goes with url")
    if attempt_id is not None:
        attempt = await _attempt(session, user_id, attempt_id)
        trace = _trace(attempt)
        return Diagnosis(attempt=trace, findings=_trace_findings(trace))
    if url is not None:
        return await _by_url(session, user_id, url, rerun)
    if summary:
        return await _summary(session, user_id, days)
    return await _selftest(session, user_id)


async def _by_url(session: AsyncSession, user_id: int, url: str, rerun: bool) -> Diagnosis:
    canonical = recipe_import.canonical_or_none(url)
    rows = list(
        await session.scalars(
            select(RecipeImportAttempt)
            .where(
                RecipeImportAttempt.user_id == user_id,
                RecipeImportAttempt.canonical_url == canonical
                if canonical
                else RecipeImportAttempt.input_url == url,
            )
            .order_by(RecipeImportAttempt.created_at.desc())
            .limit(MAX_TRACE_ATTEMPTS)
        )
    )
    traces = [_trace(a) for a in rows]
    findings = [f"{len(traces)} intentos anteriores de este enlace."]
    if traces:
        findings += _trace_findings(traces[0])
    again = None
    if rerun:
        # Verbose y sin abrir un intento: no es una importación del usuario.
        imported = await recipe_import.run(
            url, _youtube_key(), _watcher(session, user_id), verbose=True
        )
        again = Rerun(
            result=imported.result,
            error=_error_out(imported),
            steps=[s.as_dict() for s in imported.steps],
            description_preview=(imported.description or "")[: recipe_import.VERBOSE_BODY] or None,
            warnings=[ImportWarning(**w) for w in imported.warnings],
        )
        findings.append(f"Repetido ahora: {imported.result}" + (f" ({imported.error})" if imported.error else "") + ".")
    return Diagnosis(attempts=traces, rerun=again, findings=findings)


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def _domain_stats(rows: list[RecipeImportAttempt]) -> list[DomainStats]:
    """Por dominio leído: cuántas lecturas, cuántas con receta JSON-LD, qué errores."""
    domains: dict[str, dict] = defaultdict(lambda: {"n": 0, "jsonld": 0, "http": Counter()})
    steps = [step for a in rows for step in json.loads(a.steps_json or "[]")]
    for step in steps:
        domain = step.get("domain")
        if not domain or step.get("name") not in ("link_fetch", "jsonld_parse"):
            continue
        stats = domains[domain]
        if step["name"] == "jsonld_parse":
            stats["jsonld"] += step.get("status") == "ok"
            continue
        stats["n"] += 1
        if step.get("status") == "error":
            stats["http"][step.get("code")] += 1
    return sorted(
        (
            DomainStats(
                domain=d,
                attempts=v["n"],
                with_jsonld_pct=_pct(v["jsonld"], v["n"]) or 0.0,
                http_errors=dict(v["http"]),
            )
            for d, v in domains.items()
        ),
        key=lambda s: -s.attempts,
    )


def _video_reads(rows: list[RecipeImportAttempt]) -> dict[str, int]:
    """Cuántas veces hubo que mirar el vídeo y cómo acabó: `ok` o su código."""
    steps = [step for a in rows for step in json.loads(a.steps_json or "[]")]
    return dict(
        Counter(s.get("code") or "ok" for s in steps if s.get("name") == "video_read")
    )


def _summary_findings(out: Summary, errors: Counter) -> list[str]:
    findings = []
    if not out.attempts:
        findings.append(f"No hay intentos en los últimos {out.days} días.")
    for code, n in errors.most_common():
        findings.append(f"{n} de {out.attempts} intentos acaban en {code}.")
    for d in out.by_domain:
        for code, n in d.http_errors.items():
            findings.append(
                f"{n} de {d.attempts} lecturas de {d.domain} fallan en `link_fetch` con {code}."
            )
        if d.attempts and d.with_jsonld_pct == 0 and not d.http_errors:
            findings.append(f"{d.domain} nunca publica JSON-LD: candidato a un lector propio.")
    for code, n in out.video_reads.items():
        findings.append(
            f"{n} de {out.attempts} recetas se leyeron del vídeo."
            if code == "ok"
            else f"{n} de {out.attempts} vídeos no se pudieron leer: {code}."
        )
    if out.mean_estimated_share is not None:
        findings.append(
            f"{round(out.mean_estimated_share * 100)} % de los ingredientes guardados son estimados."
        )
    if out.mean_changed_by_user is not None:
        findings.append(
            f"El usuario cambia {out.mean_changed_by_user} gramajes por plato de media"
            + (" → revisar la guía de estimación." if out.mean_changed_by_user >= 1 else ".")
        )
    if out.never_saved:
        findings.append(f"{out.never_saved} de {out.attempts} intentos no acabaron guardados.")
    return findings


async def _summary(session: AsyncSession, user_id: int, days: int) -> Diagnosis:
    since = datetime.now(UTC) - timedelta(days=days)
    rows = list(
        await session.scalars(
            select(RecipeImportAttempt).where(
                RecipeImportAttempt.user_id == user_id, RecipeImportAttempt.created_at >= since
            )
        )
    )
    by_result = Counter(a.result for a in rows)
    errors = Counter(a.result_code for a in rows if a.result_code)
    saved = [a for a in rows if a.saved]
    shares = [a.n_estimated / a.n_ingredients for a in saved if a.n_ingredients]
    changes = [a.n_changed_by_user for a in saved if a.n_changed_by_user is not None]
    out = Summary(
        days=days,
        attempts=len(rows),
        by_result={k: by_result.get(k, 0) for k in ("ok", "partial", "error")},
        errors_by_code=dict(errors),
        by_domain=_domain_stats(rows),
        no_recipe_text_pct=_pct(errors.get("NO_RECIPE_TEXT", 0), len(rows)),
        saved=len(saved),
        never_saved=len(rows) - len(saved),
        mean_estimated_share=round(sum(shares) / len(shares), 2) if shares else None,
        mean_changed_by_user=round(sum(changes) / len(changes), 1) if changes else None,
        quota_errors=errors.get("QUOTA_EXCEEDED", 0),
        video_reads=_video_reads(rows),
    )
    return Diagnosis(summary=out, findings=_summary_findings(out, errors))


async def _check_key(key: str) -> tuple[bool | None, str | None, bool | None]:
    """(clave válida, código, llega a Google) con una llamada a un vídeo fijo."""
    if not key:
        return None, "API_KEY_MISSING", None
    trace = recipe_import.Trace()
    try:
        await recipe_import.youtube_video(recipe_import.SELFTEST_VIDEO_ID, key, trace)
    except ImportFailed as failed:
        reached = failed.code != "UPSTREAM_TIMEOUT" and trace.steps[0].http_status is not None
        valid = {"API_KEY_INVALID": False, "VIDEO_NOT_FOUND": True, "VIDEO_PRIVATE": True,
                 "QUOTA_EXCEEDED": True}.get(failed.code)
        return valid, failed.code, reached
    return True, None, True


def _selftest_findings(test: SelfTest) -> list[str]:
    findings = []
    if not test.key_present:
        findings.append("Falta YOUTUBE_API_KEY en el servidor: YouTube no se puede leer.")
    elif test.key_valid is False:
        findings.append("YouTube rechaza la clave YOUTUBE_API_KEY (API_KEY_INVALID).")
    elif test.key_valid:
        findings.append("La clave de YouTube funciona.")
    if test.code == "QUOTA_EXCEEDED":
        findings.append("La cuota diaria de YouTube está agotada ahora mismo.")
    elif test.code and test.code not in ("API_KEY_MISSING", "API_KEY_INVALID"):
        findings.append(f"La prueba contra YouTube devolvió {test.code}.")
    if test.internet is False:
        findings.append("El servidor no llega a Google: revisar la salida a internet.")
    if test.quota_errors_last_7_days:
        findings.append(f"QUOTA_EXCEEDED {test.quota_errors_last_7_days} veces en los últimos 7 días.")
    return findings


async def _selftest(session: AsyncSession, user_id: int) -> Diagnosis:
    key = _youtube_key()
    week = datetime.now(UTC) - timedelta(days=7)
    quota = len(
        list(
            await session.scalars(
                select(RecipeImportAttempt.id).where(
                    RecipeImportAttempt.user_id == user_id,
                    RecipeImportAttempt.created_at >= week,
                    RecipeImportAttempt.result_code == "QUOTA_EXCEEDED",
                )
            )
        )
    )
    valid, code, internet = await _check_key(key)
    test = SelfTest(
        key_present=bool(key),
        key_valid=valid,
        code=code,
        internet=internet,
        quota_errors_last_7_days=quota,
    )
    return Diagnosis(selftest=test, findings=_selftest_findings(test))
