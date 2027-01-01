"""Tus favoritos (#561): qué alimentos y qué platos marcaste.

La marca es una fila tuya y no una columna de `foods` o `dishes`: el catálogo
compartido no es de nadie, y marcar algo de él no puede escribir en él. Aquí
están las dos cosas que se hacen con ella, leer las tuyas y ponerla o quitarla;
qué alimento o plato puedes marcar lo decide el router, que es quien lo carga.
"""

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .models import FavoriteDish, FavoriteFood


async def favorite_food_ids(session: AsyncSession, user_id: int) -> set[int]:
    """Todos de una vez: son pocos, y así cada respuesta los lee con una consulta."""
    return set(
        await session.scalars(select(FavoriteFood.food_id).where(FavoriteFood.user_id == user_id))
    )


async def favorite_dish_ids(session: AsyncSession, user_id: int) -> set[int]:
    return set(
        await session.scalars(select(FavoriteDish.dish_id).where(FavoriteDish.user_id == user_id))
    )


async def mark_food(session: AsyncSession, user_id: int, food_id: int) -> None:
    await _mark(session, FavoriteFood(user_id=user_id, food_id=food_id), (user_id, food_id))


async def mark_dish(session: AsyncSession, user_id: int, dish_id: int) -> None:
    await _mark(session, FavoriteDish(user_id=user_id, dish_id=dish_id), (user_id, dish_id))


async def unmark_food(session: AsyncSession, user_id: int, food_id: int) -> None:
    await session.execute(
        delete(FavoriteFood).where(FavoriteFood.user_id == user_id, FavoriteFood.food_id == food_id)
    )
    await session.commit()


async def unmark_dish(session: AsyncSession, user_id: int, dish_id: int) -> None:
    await session.execute(
        delete(FavoriteDish).where(FavoriteDish.user_id == user_id, FavoriteDish.dish_id == dish_id)
    )
    await session.commit()


async def _mark(session: AsyncSession, row: FavoriteFood | FavoriteDish, key: tuple[int, int]) -> None:
    if await session.get(type(row), key) is not None:
        return
    session.add(row)
    try:
        await session.commit()
    except IntegrityError:
        # Dos toques seguidos miran antes de que ninguno escriba. El otro ya la
        # puso, que es lo que se pedía; cualquier otro choque sube.
        await session.rollback()
        if await session.get(type(row), key) is None:
            raise
