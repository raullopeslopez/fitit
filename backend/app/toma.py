"""Cómo se lee una toma en el diseño nuevo (#474): nombre corto y familia.

Dos decisiones de producto, tomadas el 2026-12-12 con el canvas delante:

**Nombre corto.** «Aceite · 2 cdas», no «Aceite de oliva virgen extra · 20 g»
(rediseño §2, principio 3). Para el catálogo es su alias más corto que no
comparta ningún otro alimento —«pollo» lo comparten veinte, «contramuslo de
pollo» sólo uno—; sin alias así, lo que va antes de la primera coma, que en
CIQUAL es el alimento y lo de detrás su estado («Patata nueva, cruda»). Lo tuyo
**no se acorta**: lo escribiste tú, y nadie sabe mejor cómo lo llamas.

**Familia de color.** La de `food_groups.familia_color` para lo clasificado. Lo
que no tiene grupo —lo tuyo, lo de Open Food Facts, lo del chat: dos de cada
tres tomas— **hereda por el nombre** la del alimento del catálogo que más se le
parece: el que tiene más palabras, todas dentro del nombre. Si dos igual de
buenos dicen familias distintas («arroz con leche»: ¿arroz o leche?), no se
decide nada y queda en gris. El tono es marca, nunca dato: esto pinta un
círculo y no entra en ninguna cuenta ni en ninguna regla (`food_groups.familia`
sigue devolviendo `None` para lo no clasificado).

Se calcula al leer, no se guarda: así vale también para los alimentos que ya
existían, y el catálogo sólo cambia con los scripts de import.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .food_groups import familia_color
from .models import Food, FoodAlias
from .naming import fold_exercise_name as fold

# Palabras que no dicen qué alimento es.
_VACIAS = frozenset(
    "a al con de del el en la las lo los para por sin su sus un una y o e".split()
)


def palabras(texto: str) -> frozenset[str]:
    return frozenset(
        w for w in re.split(r"[^a-z0-9ñ]+", fold(texto)) if len(w) > 1 and w not in _VACIAS
    )


def _mayuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


# Palabras de otros sitios, y una sigla: valen para buscar, no para leer tu
# diario (#528). Un plátano es un plátano, no un «Guineo».
NO_DE_AQUI = frozenset(
    fold(p)
    for p in (
        "papa papas guineo banana camote batata mani arveja arvejas jugo toronja frijol frijoles chile aove bajocas"
    ).split()
)


def _con_tildes(alias: str, nombre: str) -> str:
    """Los alias se guardan sin tildes; las pone el nombre del alimento, también
    en su plural: «judias verdes» de «Judía verde» son «judías verdes»."""
    escritas = {fold(p): p.lower() for p in re.findall(r"\w+", nombre)}

    def escrita(palabra: str) -> str:
        plegada = fold(palabra)
        if plegada in escritas:
            return escritas[plegada]
        if plegada.endswith("s") and plegada[:-1] in escritas:
            return escritas[plegada[:-1]] + "s"
        return palabra

    return " ".join(escrita(p) for p in alias.split())


def nombre_corto(food: Food, aliases_unicos: Iterable[str]) -> str:
    """El nombre con el que la fila habla del alimento."""
    if food.user_id is not None:
        return food.name
    alias = sorted((a for a in aliases_unicos if not palabras(a) & NO_DE_AQUI), key=lambda a: (len(a), a))
    if alias:
        return _mayuscula(_con_tildes(alias[0], food.name))
    return food.name.split(",")[0].strip() or food.name


def heredar_familia(nombre: str, indice: list[tuple[frozenset[str], str | None]]) -> str | None:
    """La familia del alimento del catálogo que más se parece a `nombre`.

    `indice` son pares (palabras, familia) del catálogo clasificado: el nombre
    hasta la primera coma y cada alias. Gana el que más palabras tiene, todas
    contenidas en `nombre`; empatados con familias distintas, nadie.
    """
    mias = palabras(nombre)
    mejor = 0
    familias: set[str | None] = set()
    for clave, familia in indice:
        if not clave or len(clave) < mejor or not clave <= mias:
            continue
        if len(clave) > mejor:
            mejor, familias = len(clave), set()
        familias.add(familia)
    return familias.pop() if len(familias) == 1 else None


async def _indice_catalogo(session: AsyncSession) -> list[tuple[frozenset[str], str | None]]:
    catalogo = (
        await session.execute(
            select(Food.id, Food.name, Food.group_code, Food.subgroup_code).where(
                Food.user_id.is_(None), Food.subgroup_code.is_not(None)
            )
        )
    ).all()
    familia = {row.id: familia_color(row.group_code, row.subgroup_code) for row in catalogo}
    indice = [(palabras(row.name.split(",")[0]), familia[row.id]) for row in catalogo]
    if familia:
        alias = await session.execute(
            select(FoodAlias.food_id, FoodAlias.alias).where(FoodAlias.food_id.in_(familia))
        )
        indice += [(palabras(a), familia[fid]) for fid, a in alias.all()]
    return indice


async def leer_tomas(session: AsyncSession, food_ids: Iterable[int | None]) -> dict[int, tuple[str, str | None]]:
    """food_id → (nombre corto, familia) para los alimentos dados."""
    ids = {i for i in food_ids if i is not None}
    if not ids:
        return {}
    foods = (await session.scalars(select(Food).where(Food.id.in_(ids)))).all()

    # Los alias del catálogo que sólo tiene un alimento.
    del_catalogo = [f.id for f in foods if f.user_id is None]
    unicos: dict[int, list[str]] = {}
    if del_catalogo:
        alias = (
            await session.execute(
                select(FoodAlias.food_id, FoodAlias.alias, FoodAlias.alias_folded).where(
                    FoodAlias.food_id.in_(del_catalogo)
                )
            )
        ).all()
        plegados = {a.alias_folded for a in alias}
        compartidos = {
            plegado
            for plegado, n in (
                await session.execute(
                    select(FoodAlias.alias_folded, func.count(func.distinct(FoodAlias.food_id)))
                    .where(FoodAlias.alias_folded.in_(plegados))
                    .group_by(FoodAlias.alias_folded)
                )
            ).all()
            if n > 1
        }
        for a in alias:
            if a.alias_folded not in compartidos:
                unicos.setdefault(a.food_id, []).append(a.alias)

    indice = None
    out: dict[int, tuple[str, str | None]] = {}
    for food in foods:
        if food.group_code or food.subgroup_code:
            familia = familia_color(food.group_code, food.subgroup_code)
        else:
            if indice is None:
                indice = await _indice_catalogo(session)
            familia = heredar_familia(food.name, indice)
        out[food.id] = (nombre_corto(food, unicos.get(food.id, [])), familia)
    return out
