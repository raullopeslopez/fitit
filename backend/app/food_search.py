"""Buscar un alimento: la caja de la app (`GET /foods`) y el chat (`search_foods`).

Un solo servicio para los dos (#409), para que la misma búsqueda no conteste
distinto según por dónde entres. Lo que encuentra y en qué orden:

- **Un código de barras** (8, 12, 13 o 14 cifras) busca ese código, en todas
  sus formas (`gtin_forms`). Es lo único que identifica: sale con
  `match = 'barcode'`.
- **Palabras**: cada una tiene que aparecer en el nombre, la marca, el súper o
  un alias del alimento, en cualquier orden («queso batido hacendado»). Una
  cadena dicha vale por su marca blanca («mercadona» encuentra Hacendado), y
  un plural encuentra el singular («yogures»). Sale con `match = 'name'` si
  el nombre entero es lo escrito y `'partial'` si no: parecerse no es ser.
- Lo mismo dos veces sale una vez (`_sin_repetidos`), pero sólo si de verdad
  es lo mismo: mismo código, o mismo nombre, marca, variante y estado con las
  cifras a un redondeo. Dos variantes nunca se funden.

Nada de FTS: se pliega con `fold_exercise_name()` sobre `name_folded`, como
los ejercicios (CLAUDE.md).
"""

from __future__ import annotations

import re

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, selectinload

from .ingredient_match import singular, is_stopword
from .models import Food, FoodAlias, visible_foods
from .naming import fold_exercise_name as fold
from .product_identity import CHAIN_BRANDS, brand_terms, gtin, gtin_forms, identity_key

# A search box on a phone is a live filter, not a report. Thirty rows is more
# than fits on the screen twice over, and the cap is what keeps "a" from
# dragging three thousand CIQUAL rows across the wire.
SEARCH_LIMIT = 30

# Cuántas filas se traen para ordenar, antes de quedarse con `SEARCH_LIMIT`.
#
# El orden fino se calcula en Python (`_rank`), así que hace falta el conjunto
# de candidatos... salvo que sea absurdo. Con CIQUAL cargado, buscar `a` casa
# con 3.090 de los 3.185 alimentos: 113 ms de ordenación para pintar treinta
# nombres que, con una sola letra escrita, no responden a ninguna pregunta.
# Medido, 2026-08-31.
#
# El corte va por longitud de nombre ascendente y no arbitrariamente: con una
# consulta corta, los nombres cortos son los que más probablemente se buscan
# (`Pan` antes que `Pan de centeno de la panadería de abajo`). Las búsquedas
# reales no lo tocan — `pollo` casa con 74 filas y `pan` con 111.
CANDIDATE_LIMIT = 400

Match = str  # 'barcode' | 'name' | 'partial'


async def search(
    session: AsyncSession, user_id: int, text: str | None, *, brand: str | None = None
) -> list[tuple[Food, Match | None]]:
    """Los alimentos que casan con `text` (y, con `brand`, sólo de esa marca o
    de ese súper), del mejor al peor, cada uno con cómo casó.

    Sin texto ni marca: tu estantería, lo más reciente primero (la caja vacía de
    la app). Con sólo la marca: lo de esa marca, lo tuyo primero.
    """
    raw = (text or "").strip()
    code = gtin(raw)
    if code is not None:
        return [(f, "barcode") for f in await _by_barcode(session, user_id, raw)]

    needle = fold(raw)
    stmt = search_stmt(user_id, needle, brand=brand)
    rows = list((await session.execute(stmt)).unique().scalars().all())
    if not needle:
        if brand:
            rows.sort(key=lambda f: (f.user_id is None, len(f.name), f.name_folded))
            return [(f, None) for f in _sin_repetidos(rows)]
        return [(f, None) for f in rows[:SEARCH_LIMIT]]

    words = query_words(needle)
    plain = _singular_needle(needle)
    alias_hits = set(
        (
            await session.execute(
                select(FoodAlias.food_id).where(
                    or_(*(FoodAlias.alias_folded.contains(n) for n in {needle, plain}))
                )
            )
        )
        .scalars()
        .all()
    )
    rows.sort(key=lambda f: _rank(f, needle, alias_hits, words))
    return [
        (f, "name" if f.name_folded in (needle, plain) else "partial")
        for f in _sin_repetidos(rows)
    ]


async def _by_barcode(session: AsyncSession, user_id: int, code: str) -> list[Food]:
    rows = list(
        (
            await session.execute(
                select(Food)
                .options(selectinload(Food.portions), defer(Food.nutrients_json))
                .where(visible_foods(user_id), Food.barcode.in_(gtin_forms(code)))
                .order_by(Food.id)
            )
        ).scalars()
    )
    # Lo tuyo primero: es lo que corregiste.
    rows.sort(key=lambda f: f.user_id is None)
    return _sin_repetidos(rows)


# --- Las palabras ------------------------------------------------------------------


def query_words(needle: str) -> list[tuple[str, ...]]:
    """Las palabras de lo escrito, cada una con sus formas: tal cual, en singular
    y, si es una cadena, sus marcas blancas. Sin palabras vacías («de», «la»):
    exigir que «de» aparezca dejaba fuera «Queso fresco batido».

    Si todo eran vacías («a», «la»), la búsqueda vuelve a ser la de siempre: lo
    escrito entero.
    """
    words = []
    for word in re.sub(r"[^a-z0-9%]+", " ", needle).split():
        if is_stopword(word):
            continue
        forms = {word, singular(word)}
        words.append(tuple(sorted(forms)))
    return words or [(needle,)]


def _singular_needle(needle: str) -> str:
    return " ".join(singular(w) for w in needle.split())


def search_stmt(user_id: int, needle: str, *, brand: str | None = None):
    """La consulta de la caja de búsqueda.

    Extraída del endpoint para que se pueda compilar y mirar en un test: lo que
    hay que comprobar de ella es qué columnas **no** pide, y eso no se ve desde
    la respuesta HTTP —`FoodOut` no lleva micronutrientes, así que el JSON sale
    igual de bien con la optimización que sin ella—.
    """
    # `nutrients_json` se queda fuera a propósito. Cada byte que viajara aquí se
    # tiraría, y son muchos: una fila de CIQUAL guarda 1,7 KB de vitaminas y
    # ácidos grasos, de modo que una búsqueda de una sola letra (2.822
    # coincidencias sobre el catálogo entero) arrastraba 4,7 MB desde Postgres
    # para pintar treinta nombres. Medido, 2026-08-31.
    stmt = (
        select(Food)
        .options(selectinload(Food.portions), defer(Food.nutrients_json))
        .where(visible_foods(user_id))
    )
    if brand and brand.strip():
        # La marca filtra, no ordena: si no hay nada de esa marca no sale otra
        # (decidido el 2026-12-06). Un súper vale por su marca blanca y por lo
        # que lleva escrito que se vende allí.
        said = fold(brand)
        stmt = stmt.where(
            or_(
                *(Food.brand_folded.contains(t) for t in brand_terms(brand)),
                Food.retailer_folded.contains(said),
            )
        )
    elif not needle:
        # Nada escrito todavía: tu propia estantería, la más reciente primero.
        # Listar el catálogo entero aquí serían tres mil filas que no contestan
        # a ninguna pregunta. Ordenado por id y no por `created_at`: dos
        # alimentos dados de alta en el mismo segundo comparten marca de tiempo,
        # y el id es lo que el orden de inserción es de verdad (mismo
        # razonamiento que `Day.workouts`).
        #
        # Con su tope, como la otra rama: sin él se traía la estantería entera
        # para cortarla a treinta en Python, que es la única consulta del
        # módulo que no se limitaba a sí misma.
        return stmt.where(Food.user_id == user_id).order_by(Food.id.desc()).limit(SEARCH_LIMIT)
    for forms in query_words(needle) if needle else ():
        stmt = stmt.where(_word_matches(forms))
    return stmt.order_by(func.length(Food.name_folded)).limit(CANDIDATE_LIMIT)


def _word_matches(forms: tuple[str, ...]):
    """Una palabra casa si está en el nombre, la marca, el súper o un alias. Una
    cadena («mercadona») casa además con sus marcas blancas."""
    aliases = select(FoodAlias.food_id).where(
        or_(*(FoodAlias.alias_folded.contains(f) for f in forms))
    )
    chains = [b for f in forms for b in CHAIN_BRANDS.get(f, ())]
    return or_(
        *(Food.name_folded.contains(f) for f in forms),
        *(Food.brand_folded.contains(f) for f in (*forms, *chains)),
        *(Food.retailer_folded.contains(f) for f in forms),
        Food.id.in_(aliases),
    )


# --- El orden -----------------------------------------------------------------------


def _bucket(food: Food, needle: str, alias_hits: set[int]) -> int:
    folded = food.name_folded
    if folded == needle:
        return 0
    if folded.startswith(needle):
        return 1
    if f" {needle}" in folded:
        return 2
    if needle in folded:
        return 3
    if food.brand_folded and needle in food.brand_folded:
        # Acierto por marca: te ha traído el alimento, pero no por su nombre.
        # Al mismo nivel que un alias, porque es lo mismo que es — otra forma
        # de llamar a la misma cosa.
        return 4
    return 4 if food.id in alias_hits else 5


def _rank(
    food: Food, needle: str, alias_hits: set[int], words: list[tuple[str, ...]] | None = None
) -> tuple:
    """Best match first: the exact name, then names that start with what was
    typed, then names that merely contain it, and only then alias-only hits.

    Con varias palabras o un plural, lo escrito entero casi nunca está en el
    nombre: cuenta también lo escrito en singular y, si cada palabra está en el
    nombre aunque sea en otro orden, va con los que lo contienen. Las que sólo
    casan repartidas entre nombre, marca y súper van detrás.

    Sorted in Python rather than in SQL because the folding it ranks on has no
    portable SQL form (see app/naming.py), and because the candidate set is
    already capped at what one screen can show.
    """
    bucket = min(_bucket(food, needle, alias_hits), _bucket(food, _singular_needle(needle), alias_hits))
    if bucket >= 4 and words and len(words) > 1:
        if all(any(f in food.name_folded for f in forms) for forms in words):
            bucket = 3
        else:
            bucket = 4
    # Yours ahead of the catalogue's at equal rank: you typed it because the
    # catalogue did not have the thing you meant.
    return (bucket, 0 if food.user_id is not None else 1, len(food.name), food.name_folded)


# --- Lo mismo dos veces ------------------------------------------------------------------


def _sin_repetidos(rows: list[Food]) -> list[Food]:
    """Un mismo código de barras sale una vez, y es el tuyo.

    Con el catálogo del súper importado, el queso batido que diste de alta
    escaneando y el del catálogo son el mismo producto: enseñar los dos es
    preguntarte cuál es cuál. Lo tuyo manda porque es lo que corregiste. El
    código se compara en su forma canónica: con o sin el 0 de relleno es el
    mismo (#409).

    Y el mismo producto del catálogo en dos envases —brik y pack— son dos
    códigos que tienen que poder escanearse, pero una sola fila al buscar. De
    cada grupo sale el más completo, en el sitio del primero que apareció.
    """
    tuyos = {gtin(f.barcode) or f.barcode for f in rows if f.barcode and f.user_id is not None}
    filas = [
        f
        for f in rows
        if not (f.user_id is None and f.barcode and (gtin(f.barcode) or f.barcode) in tuyos)
    ]
    grupo = _grupos_del_catalogo(filas)
    fuera, sacados = [], set()
    for f in filas:
        g = grupo.get(f.id)
        if g is None:
            fuera.append(f)
        elif id(g) not in sacados:
            sacados.add(id(g))
            fuera.append(max(g, key=_completitud))
    return fuera


# Cuánto pueden separarse dos fichas del catálogo y seguir siendo el mismo
# producto (2026-12-06). El import de OFF trae el mismo pollo como 133 kcal de la
# etiqueta y como 132,69 recalculadas de una ración: es redondeo, no otra receta.
# Dos recetas con el mismo nombre (179 contra 134 kcal) quedan muy lejos.
MISMO_PRODUCTO_KCAL = 5
MISMO_PRODUCTO_PROTEINA = 1


def _grupos_del_catalogo(filas: list[Food]) -> dict[int, list[Food]]:
    """Cada fila del catálogo con código, al grupo de las que son el mismo producto:
    misma identidad —nombre, marca, variante y estado (`identity_key`)— y cifras
    iguales o a un redondeo de distancia. Dos variantes («natural», «con
    fresa») nunca caen en el mismo grupo, aunque sus cifras coincidan (#409)."""
    por_identidad: dict[tuple, list[list[Food]]] = {}
    grupo: dict[int, list[Food]] = {}
    for f in filas:
        if f.user_id is not None or not f.barcode:
            continue
        grupos = por_identidad.setdefault(identity_key(f), [])
        g = next((g for g in grupos if any(_mismo_producto(f, o) for o in g)), None)
        if g is None:
            g = []
            grupos.append(g)
        g.append(f)
        grupo[f.id] = g
    return grupo


def _mismo_producto(a: Food, b: Food) -> bool:
    if (a.kcal_100g, a.protein_100g) == (b.kcal_100g, b.protein_100g):
        return True
    # Una cifra desconocida no se da por cercana: `NULL` no es `0`, ni tampoco
    # «parecido a lo que diga el otro».
    if None in (a.kcal_100g, b.kcal_100g, a.protein_100g, b.protein_100g):
        return False
    return (
        abs(a.kcal_100g - b.kcal_100g) <= MISMO_PRODUCTO_KCAL
        and abs(a.protein_100g - b.protein_100g) <= MISMO_PRODUCTO_PROTEINA
    )


def _completitud(f: Food) -> int:
    """Cuánto sabe la ficha: cifras medidas y el envase, que necesita la compra."""
    cifras = (f.kcal_100g, f.protein_100g, f.fat_100g, f.carbs_100g, f.fiber_100g)
    return sum(v is not None for v in cifras) + (f.package_grams is not None)
