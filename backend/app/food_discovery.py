"""Qué alimentos podrían responder a una pregunta: el motor de candidatos (#421).

«¿Qué meriendo con proteína?» empieza aquí: una lista corta de alimentos de
verdad que pasan **todos** los filtros, cada uno diciendo de dónde viene, qué no
se sabe de él y si ya lo conoces. Después la ordena el ranking (#422) y el chat
compone alternativas con cantidades (#423). Decisiones y contrato:
`docs/descubrimiento.md`.

Reglas que este módulo hace cumplir:

- **Filtrar antes de ordenar, y en SQL.** Todo filtro que la base puede
  comprobar va en la consulta; el orden de aquí es provisional (lo tuyo y lo
  que comes primero) y sólo sirve para que el corte sea estable.
- **Un nulo no pasa un filtro sobre él.** Pedir «≥ 10 g de proteína» con la
  proteína desconocida no es un sí; cuántos se quedaron fuera por eso se dice
  (`excluded_unknown`). Fuera del filtro, el nulo sale como `null`, nunca `0`.
- **Una restricción expresa es un filtro duro.** Nunca se relaja para llenar la
  lista: si no queda nada, se dice por qué.
- **Sin categoría no es «no es de esta familia».** El catálogo comercial no
  tiene familia; ahí la familia cae al nombre y el candidato lo dice
  (`matched_by = 'name'`). Nada se clasifica con un modelo.
- **No escribe nada.** Ni diario, ni alimentos, ni despensa.
- **Ni LLM ni web.** Sólo la base.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import and_, case, exists, false, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, noload

from . import discovery_metrics as metrics
from . import discovery_ranking as ranking
from .despensa import alimentos_en_casa
from .discovery_amounts import maybe_countable
from .food_groups import FAMILIAS, familia
from .food_search import _sin_repetidos, _word_matches, query_words
from .models import Food, FoodPackage, LogEntry, visible_foods
from .naming import fold_exercise_name as fold
from .nutrition import food_log_date
from .product_identity import brand_terms, identity_of, state_of

DEFAULT_K = 10
MAX_K = 30
MAX_BATCH = 3
# Cuántas filas se traen para quitar repetidos y cortar en k. Con los filtros ya
# aplicados en SQL, trescientas sobran: el baseline (#420) da < 10 ms con el
# catálogo de producción entero.
SCAN = 300
# Por debajo, «proteína por 100 kcal» es un cociente entre casi-ceros: el
# bicarbonato (0,1 g / 0,4 kcal) daba 25 y salía como merienda proteica (#426).
# 20 kcal deja fuera especias, caldos y aditivos y no toca nada que se coma por
# su proteína (la clara de huevo, lo más magro, tiene ~48).
RATIO_MIN_KCAL = 20
WINDOW_DAYS = 28

# Lo que no se come solo: ingredientes y ayudas de cocina. La gelatina neutra
# (89 g de proteína por 100 g) y el café molido pasaban cualquier filtro de
# proteína y salían como merienda (#426); el umbral de kcal de arriba no los
# para porque sí tienen calorías. Donde CIQUAL clasifica, manda su grupo 10
# («Ingredientes y ayudas culinarias»). El catálogo comercial no trae grupo, y
# ahí decide el nombre, como en `FAMILY_WORDS`: frases que sólo nombran el
# ingrediente («gelatina neutra», no «gelatina», que también es un postre). El
# nombre se mira también en lo clasificado: el café molido de CIQUAL está entre
# las bebidas. Pedirlo por su nombre (`like`) lo devuelve: no se esconde, sólo
# no se propone.
INGREDIENT_GROUP = "10"
INGREDIENT_WORDS: tuple[str, ...] = (
    "gelatina neutra",
    "gelatina en polvo",
    "gelatina en hojas",
    "hojas de gelatina",
    "gelatina, seca",
    "cafe molido",
    "cafe, molido",
    "cafe en grano",
    "cafe soluble",
    "levadura",
    "bicarbonato",
    "curcuma",
    "pimenton",
    "especias",
    "pastilla de caldo",
    "caldo concentrado",
)

# Qué parece una merienda (#426). «¿Qué meriendo con proteína?» devolvía filete de
# pavo crudo y bacalao: la comida pedida sólo filtraba el historial, y a lo nuevo
# no se le preguntaba nada. Ahora lo nuevo tiene que parecerlo: por su subgrupo de
# CIQUAL (fruta, frutos secos, yogures, quesos, barritas) o, sin él, por cómo
# **empieza** el nombre, que en español es lo que la cosa es: «queso fresco» lo es
# y «pizza cuatro quesos» no. Es una lista corta a propósito: dejarse una merienda
# cuesta menos que proponer merluza. Los dulces no están: no se proponen solos.
# Lo que ya meriendas pasa siempre, y también lo que se pide por su nombre o su
# familia.
SNACK_SUBGROUPS: tuple[str, ...] = ("0204", "0205", "0502", "0503", "0708")
SNACK_STARTS: tuple[str, ...] = (
    "yogur",
    "skyr",
    "kefir",
    "bifidus",
    "queso",
    "quesito",
    "cuajada",
    "requeson",
    "natillas",
    "flan",
    "gelatina",
    "batido",
    "smoothie",
    "petit",
    "postre lacteo",
    "pudding",
    "barrita",
    "tortitas de",
    "muesli",
    "granola",
    "frutos secos",
    "nuez",
    "nueces",
    "almendra",
    "avellana",
    "cacahuete",
    "pistacho",
    "anacardo",
    "manzana",
    "platano",
    "mandarina",
    "naranja",
    "pera",
    "fresa",
    "uva",
    "kiwi",
    "melocoton",
    "pina",
    "melon",
    "arandano",
    "macedonia de fruta",
    "compota",
    "jamon",
    "fiambre",
    "lomo embuchado",
    "cecina",
    "hummus",
    "sandwich",
    "bocadillo",
    "huevo, duro",
    "huevos cocidos",
)
# Empieza como una merienda y es para cocinar o para beber.
NOT_SNACK_WORDS: tuple[str, ...] = ("rallad", "en polvo", "para fundir", "con gas", "helado")

Mode = Literal["habitual", "hibrido", "descubrimiento"]
Nutrient = Literal["kcal", "protein", "fat", "carbs", "fiber"]
NUTRIENTS: tuple[str, ...] = ("kcal", "protein", "fat", "carbs", "fiber")
_COLUMN = {
    "kcal": Food.kcal_100g,
    "protein": Food.protein_100g,
    "fat": Food.fat_100g,
    "carbs": Food.carbs_100g,
    "fiber": Food.fiber_100g,
}

# El nombre de una familia en lo que no tiene clasificación. Es la caída por
# texto de `docs/descubrimiento.md` §4.2: imprecisa a propósito hacia el lado
# seguro (excluir «leche de avena» con «lactosa» es mejor que dejar pasar un
# yogur), y el candidato dice siempre que casó por el nombre.
FAMILY_WORDS: dict[str, tuple[str, ...]] = {
    "lacteo": (
        "leche",
        "yogur",
        "queso",
        "skyr",
        "kefir",
        "cuajada",
        "requeson",
        "nata",
        "mantequilla",
        "batido",
        "natillas",
        "flan",
        "petit",
    ),
    "carne": (
        "pollo",
        "pavo",
        "ternera",
        "cerdo",
        "lomo",
        "jamon",
        "cordero",
        "conejo",
        "chorizo",
        "salchicha",
        "hamburguesa",
        "carne",
        "pechuga",
    ),
    "pescado": (
        "pescado",
        "atun",
        "salmon",
        "merluza",
        "bacalao",
        "sardina",
        "caballa",
        "boqueron",
        "gamba",
        "langostino",
        "mejillon",
        "calamar",
        "pulpo",
        "surimi",
    ),
    "huevo": ("huevo", "clara", "tortilla"),
    "frutos_secos": (
        "almendra",
        "nuez",
        "nueces",
        "avellana",
        "cacahuete",
        "pistacho",
        "anacardo",
        "pipa",
        "semilla",
    ),
    "legumbre": ("lenteja", "garbanzo", "alubia", "judia", "soja", "guisante", "hummus"),
    "cereal": ("arroz", "pasta", "avena", "macarron", "espagueti", "cuscus", "quinoa", "cereal"),
    "fruta": (
        "manzana",
        "platano",
        "naranja",
        "pera",
        "fresa",
        "uva",
        "kiwi",
        "melocoton",
        "fruta",
    ),
    "verdura": (
        "lechuga",
        "tomate",
        "espinaca",
        "brocoli",
        "calabacin",
        "pimiento",
        "verdura",
        "ensalada",
    ),
    "tuberculo": ("patata", "boniato", "batata"),
}

# Restricciones que se saben comprobar por familia, además de por nombre. Lo que
# no está aquí («cerdo», «gluten») se comprueba sólo por nombre y lo dice.
RESTRICTIONS: dict[str, str] = {
    "lactosa": "lacteo",
    "lacteo": "lacteo",
    "lacteos": "lacteo",
    "leche": "lacteo",
    "carne": "carne",
    "pescado": "pescado",
    "marisco": "pescado",
    "huevo": "huevo",
    "huevos": "huevo",
    "frutos secos": "frutos_secos",
    "legumbre": "legumbre",
    "legumbres": "legumbre",
}

Family = Literal[tuple(FAMILIAS)]  # type: ignore[valid-type]


class Range(BaseModel):
    min: float | None = Field(default=None, ge=0)
    max: float | None = Field(default=None, ge=0)


class DiscoverIn(BaseModel):
    """Una pregunta. Todos los filtros son opcionales y se combinan con «y»."""

    mode: Mode = "hibrido"
    per_100g: dict[Nutrient, Range] = Field(default_factory=dict)
    protein_per_100kcal_min: float | None = Field(default=None, ge=0)
    family: Family | None = None
    like: str | None = Field(default=None, min_length=1, max_length=80)
    brand: str | None = Field(default=None, min_length=1, max_length=60)
    state: Literal["raw", "cooked", "cold_cut"] | None = None
    has_package: bool | None = None
    exclude: list[str] = Field(default_factory=list, max_length=10)
    meal_slot: Literal["desayuno", "comida", "cena", "snack"] | None = None
    window_days: int = Field(default=WINDOW_DAYS, ge=7, le=90)
    k: int = Field(default=DEFAULT_K, ge=1, le=MAX_K)


class DiscoverBatchIn(BaseModel):
    """Varias preguntas a la vez, con un solo límite para todas."""

    queries: list[DiscoverIn] = Field(min_length=1, max_length=MAX_BATCH)

    @model_validator(mode="after")
    def _one_limit(self):
        total = sum(q.k for q in self.queries)
        if total > MAX_K:
            raise ValueError(f"the batch asks for {total} candidates; at most {MAX_K} in all")
        return self


class Per100gOut(BaseModel):
    kcal: float | None
    protein: float | None
    fat: float | None
    carbs: float | None
    fiber: float | None


class CandidateOut(BaseModel):
    food_id: int
    name: str
    brand: str | None
    kind: Literal["product", "generic"]
    mine: bool
    provenance: str  # ciqual | off | manual | chat | ...
    source_kind: str | None
    per_100g: Per100gOut
    basis: str | None  # la base de las cifras (`nutrient_basis` o `kcal_basis`)
    family: str | None
    matched_by: Literal["family", "name"] | None
    state: str | None
    package_grams: float | None
    novelty: Literal["known", "not_recently", "new_to_you"]
    times_eaten: int
    last_eaten: date | None
    availability: Literal["known", "probable", "unknown"]
    restriction_check: Literal["passed", "name_only"] | None
    uncertainty: list[str]
    reasons: list[str] = Field(default_factory=list)  # por qué está aquí (#422)


class DiscoverOut(BaseModel):
    candidates: list[CandidateOut]
    passed_filters: int
    excluded_unknown: dict[str, int]
    reasons: list[str]
    ranking: str = ranking.VERSION


class DiscoverBatchOut(BaseModel):
    results: list[DiscoverOut]


@dataclass
class _History:
    times: int = 0  # en la ventana
    ever: bool = False
    last: date | None = None
    this_week: bool = False
    last_week: bool = False


@dataclass
class _Exclusion:
    families: set[str] = field(default_factory=set)
    words: set[str] = field(default_factory=set)
    all_known: bool = True


def _exclusion(terms: list[str]) -> _Exclusion:
    out = _Exclusion()
    for term in terms:
        folded = fold(term).strip()
        if not folded:
            continue
        fam = RESTRICTIONS.get(folded)
        if fam is None:
            out.all_known = False
            out.words.update(w for forms in query_words(folded) for w in forms)
        else:
            out.families.add(fam)
            out.words.update(FAMILY_WORDS[fam])
    return out


def _name_has(words) -> object:
    return or_(*(Food.name_folded.contains(w) for w in words)) if words else false()


def _family_clause(fam: str):
    """Exacta donde hay clasificación; por nombre sólo donde no la hay. Un
    alimento de CIQUAL clasificado en otro subgrupo no es de esta familia,
    se llame como se llame."""
    return or_(
        Food.subgroup_code.in_(FAMILIAS[fam]),
        and_(Food.subgroup_code.is_(None), _name_has(FAMILY_WORDS[fam])),
    )


def _not_ingredient():
    """Fuera lo que no se come solo (ver `INGREDIENT_WORDS`). Sin grupo pasa:
    sin clasificar no es «es ingrediente»; lo que lo delate lo coge el nombre."""
    return and_(
        or_(Food.group_code.is_(None), func.trim(Food.group_code) != INGREDIENT_GROUP),
        not_(_name_has(INGREDIENT_WORDS)),
    )


def _snack(had: list[int]):
    """Lo que has merendado alguna vez, o lo que parece una merienda."""
    looks = and_(
        or_(
            func.trim(Food.subgroup_code).in_(SNACK_SUBGROUPS),
            *(Food.name_folded.startswith(w) for w in SNACK_STARTS),
        ),
        not_(_name_has(NOT_SNACK_WORDS)),
    )
    return or_(Food.id.in_(had), looks)


def _base_filters(user_id: int, q: DiscoverIn, excl: _Exclusion) -> list:
    """Los filtros que no son de cifras: quién lo ve, qué es y qué se excluye."""
    where = [visible_foods(user_id)]
    if q.family:
        where.append(_family_clause(q.family))
    if q.like:
        where.extend(_word_matches(forms) for forms in query_words(fold(q.like)))
    else:
        where.append(_not_ingredient())
    if q.brand:
        said = fold(q.brand)
        where.append(
            or_(
                *(Food.brand_folded.contains(t) for t in brand_terms(q.brand)),
                Food.retailer_folded.contains(said),
            )
        )
    if q.has_package is not None:
        packaged = or_(
            Food.package_grams.is_not(None),
            exists().where(FoodPackage.food_id == Food.id),
        )
        where.append(packaged if q.has_package else not_(packaged))
    if excl.families:
        codes = [c for fam in excl.families for c in FAMILIAS[fam]]
        # `subgroup_code IS NULL` pasa: sin clasificar no es «es lácteo»; lo
        # que lo delate lo coge el nombre, justo debajo.
        where.append(or_(Food.subgroup_code.is_(None), Food.subgroup_code.not_in(codes)))
    if excl.words:
        where.append(not_(_name_has(excl.words)))
        where.append(
            or_(
                Food.brand_folded.is_(None),
                not_(or_(*(Food.brand_folded.contains(w) for w in excl.words))),
            )
        )
    return where


def _nutrient_filters(q: DiscoverIn) -> list:
    """Cada límite exige la cifra: una comparación con `NULL` no es cierta en
    SQL, pero se escribe el `IS NOT NULL` para que nadie tenga que saberlo."""
    where = []
    for name, rng in q.per_100g.items():
        col = _COLUMN[name]
        if rng.min is None and rng.max is None:
            continue
        where.append(col.is_not(None))
        if rng.min is not None:
            where.append(col >= rng.min)
        if rng.max is not None:
            where.append(col <= rng.max)
    if q.protein_per_100kcal_min is not None:
        where += [
            Food.protein_100g.is_not(None),
            Food.kcal_100g >= RATIO_MIN_KCAL,
            Food.protein_100g * 100 >= q.protein_per_100kcal_min * Food.kcal_100g,
        ]
    return where


def _filtered_nutrients(q: DiscoverIn) -> list[str]:
    names = [n for n, r in q.per_100g.items() if r.min is not None or r.max is not None]
    if q.protein_per_100kcal_min is not None:
        names += [n for n in ("protein", "kcal") if n not in names]
    return names


async def _history(session, user_id: int, q: DiscoverIn, today: date) -> dict[int, _History]:
    """Todo lo que has comido, agrupado: cuántas veces en la ventana y si alguna
    vez. Sin límite inferior de fecha a propósito: «no en la ventana» y «nunca»
    son dos novedades distintas (#422). Una sola consulta agregada."""
    since = today - timedelta(days=q.window_days - 1)
    week = today - timedelta(days=6)
    prev = today - timedelta(days=13)
    stmt = (
        select(
            LogEntry.food_id,
            func.sum(case((LogEntry.log_date >= since, 1), else_=0)),
            func.max(LogEntry.log_date),
            func.sum(case((LogEntry.log_date >= week, 1), else_=0)),
            func.sum(case((and_(LogEntry.log_date >= prev, LogEntry.log_date < week), 1), else_=0)),
        )
        .where(
            LogEntry.user_id == user_id,
            LogEntry.food_id.is_not(None),
            LogEntry.log_date <= today,
            *([LogEntry.meal_slot == q.meal_slot] if q.meal_slot else []),
        )
        .group_by(LogEntry.food_id)
    )
    return {
        food_id: _History(int(times or 0), True, last, bool(this_w), bool(last_w))
        for food_id, times, last, this_w, last_w in (await session.execute(stmt)).all()
    }


def _matched_by(food: Food, q: DiscoverIn) -> str | None:
    if not q.family:
        return None
    return "family" if familia(food.subgroup_code) == q.family else "name"


def _candidate(food, q, excl, history, at_home) -> CandidateOut:
    h = history.get(food.id, _History())
    per = Per100gOut(
        kcal=food.kcal_100g,
        protein=food.protein_100g,
        fat=food.fat_100g,
        carbs=food.carbs_100g,
        fiber=food.fiber_100g,
    )
    fam = familia(food.subgroup_code)
    uncertainty = [f"{n}_unknown" for n in NUTRIENTS if getattr(per, n) is None]
    if food.subgroup_code is None:
        uncertainty.append("family_unknown")
    if food.needs_review:
        uncertainty.append("needs_review")
    if food.kcal_estimated:
        uncertainty.append("kcal_estimated")
    if food.id in at_home:
        availability = "known"
    elif h.this_week and h.last_week:
        availability = "probable"
    else:
        availability = "unknown"
    restriction = None
    if q.exclude:
        # Comprobada de verdad sólo si todas las restricciones se saben por
        # familia y el alimento la tiene; si no, sólo se miró el nombre.
        restriction = "passed" if excl.all_known and food.subgroup_code is not None else "name_only"
    return CandidateOut(
        food_id=food.id,
        name=food.name,
        brand=food.brand,
        kind=identity_of(food).kind,
        mine=food.user_id is not None,
        provenance=food.source,
        source_kind=food.source_kind,
        per_100g=per,
        basis=food.nutrient_basis or food.kcal_basis,
        family=fam,
        matched_by=_matched_by(food, q),
        state=state_of(food)[0],
        package_grams=food.package_grams,
        novelty="known" if h.times else ("not_recently" if h.ever else "new_to_you"),
        times_eaten=h.times,
        last_eaten=h.last,
        availability=availability,
        restriction_check=restriction,
        uncertainty=uncertainty,
    )


@dataclass
class _Pool:
    """Todos los candidatos ya ordenados, antes de cortar en k."""

    candidates: list[CandidateOut]
    foods: dict[int, Food]
    passed: int
    excluded_unknown: dict[str, int]
    reasons: list[str]


async def _pool(
    session: AsyncSession,
    user_id: int,
    q: DiscoverIn,
    today: date,
    *,
    countable_first: bool = False,
) -> _Pool:
    history = await _history(session, user_id, q, today)
    known = sorted(fid for fid, h in history.items() if h.times)
    reasons: list[str] = []

    if q.mode == "habitual" and not known:
        return _Pool([], {}, 0, {}, ["no_history_in_window"])

    excl = _exclusion(q.exclude)
    base = _base_filters(user_id, q, excl)
    if q.meal_slot == "snack" and not q.like and not q.family:
        base.append(_snack(sorted(history)))
    if q.mode == "habitual":
        base.append(Food.id.in_(known))
    elif q.mode == "descubrimiento" and known:
        base.append(Food.id.not_in(known))
    where = and_(*base, *_nutrient_filters(q))

    # El orden de la consulta sólo decide qué entra en las `SCAN` filas que se
    # ordenan de verdad (`discovery_ranking`): lo que comes y lo tuyo primero,
    # y después lo que tiene más cifras.
    order = []
    if known and q.mode == "hibrido":
        order.append(case((Food.id.in_(known), 0), else_=1))
    if countable_first:
        # Con el catálogo entero pasan más de `SCAN`, y lo que no se puede contar
        # llenaba el cupo: el Skyr de 150 g no llegaba a mirarse (#426).
        order.append(case((maybe_countable(user_id), 0), else_=1))
    completeness = sum(case((_COLUMN[n].is_(None), 0), else_=1) for n in NUTRIENTS)
    order += [
        Food.user_id.is_(None),
        completeness.desc(),
        func.length(Food.name_folded),
        Food.name_folded,
        Food.id,
    ]
    rows = list(
        (
            await session.execute(
                select(Food)
                .options(defer(Food.nutrients_json), noload(Food.packages))
                .where(where)
                .order_by(*order)
                .limit(SCAN)
            )
        )
        .scalars()
        .all()
    )
    if q.state:
        # El estado se deriva al leer (`state_of`): en la base es nulo en todo el
        # catálogo comercial. Estricto: un estado desconocido no pasa.
        rows = [f for f in rows if state_of(f)[0] == q.state]
        passed = len(rows)
        if passed == SCAN:
            reasons.append("count_capped")
    else:
        passed = (
            await session.execute(select(func.count()).select_from(Food).where(where))
        ).scalar_one()

    excluded_unknown: dict[str, int] = {}
    filtered = _filtered_nutrients(q)
    if filtered:
        counts = (
            await session.execute(
                select(
                    *(func.sum(case((_COLUMN[n].is_(None), 1), else_=0)) for n in filtered)
                ).where(and_(*base))
            )
        ).one()
        excluded_unknown = {n: int(c or 0) for n, c in zip(filtered, counts) if c}

    rows = _sin_repetidos(rows)
    at_home = await alimentos_en_casa(session, user_id) if rows else set()
    ranked = _ranked([_candidate(f, q, excl, history, at_home) for f in rows], rows, q, today)
    return _Pool(ranked, {f.id: f for f in rows}, passed, excluded_unknown, reasons)


def _cut_reasons(reasons: list[str], got: int, k: int) -> list[str]:
    if not got and "no_history_in_window" not in reasons:
        return [*reasons, "nothing_passed_filters"]
    if 0 < got < k:
        return [*reasons, "fewer_than_k"]
    return reasons


async def discover(
    session: AsyncSession, user_id: int, q: DiscoverIn, *, today: date | None = None
) -> DiscoverOut:
    pool = await _pool(session, user_id, q, today or food_log_date(datetime.now(UTC)))
    candidates = pool.candidates[: q.k]
    out = DiscoverOut(
        candidates=candidates,
        passed_filters=pool.passed,
        excluded_unknown=pool.excluded_unknown,
        reasons=_cut_reasons(pool.reasons, len(candidates), q.k),
    )
    metrics.note(
        mode=q.mode,
        pool=len(pool.candidates),
        passed=pool.passed,
        returned=len(candidates),
        reasons=out.reasons,
    )
    return out


def _goals(q: DiscoverIn) -> ranking.Goals:
    return ranking.Goals(
        per_100g={
            n: (r.min, r.max)
            for n, r in q.per_100g.items()
            if r.min is not None or r.max is not None
        },
        protein_per_100kcal_min=q.protein_per_100kcal_min,
    )


def _group(c: CandidateOut) -> str:
    """Para la variedad: la familia, y si no se sabe, la primera palabra del
    nombre («yogur», «skyr»), que es lo que hace que dos productos se repitan."""
    return c.family or "w:" + (fold(c.name).split() or [""])[0]


def _ranked(candidates: list[CandidateOut], rows: list[Food], q: DiscoverIn, today: date):
    foods = {f.id: f for f in rows}
    scored = [
        ranking.Scored(
            food_id=c.food_id,
            group=_group(c),
            per_100g=c.per_100g.model_dump(),
            times_eaten=c.times_eaten,
            last_eaten=c.last_eaten,
            novelty=c.novelty,
            availability=c.availability,
            needs_review=bool(foods[c.food_id].needs_review),
            kcal_estimated=bool(foods[c.food_id].kcal_estimated),
        )
        for c in candidates
    ]
    by_id = {c.food_id: c for c in candidates}
    out = []
    for s in ranking.rank(scored, mode=q.mode, goals=_goals(q), today=today):
        c = by_id[s.food_id]
        c.reasons = list(s.reasons)
        out.append(c)
    return out


async def discover_batch(
    session: AsyncSession, user_id: int, batch: DiscoverBatchIn, *, today: date | None = None
) -> DiscoverBatchOut:
    return DiscoverBatchOut(
        results=[await discover(session, user_id, q, today=today) for q in batch.queries]
    )
