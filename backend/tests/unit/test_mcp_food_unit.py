"""Lo que `mcp_food` decide sin pasar por un chat: qué línea es válida y qué
pasa con dos llamadas iguales a la vez."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import mcp_food
from app.mcp_food import ItemIn, LogResult, log_items
from app.models import Base, Food, LogEntry, McpFeedback, McpOperation, User


@pytest.mark.parametrize(
    "item",
    [
        {"name": "leche", "food_id": 1, "grams": 100},
        {"grams": 100},
        {"name": "leche", "grams": 100, "pieces": 1},
        {"name": "leche", "grams": 0},
    ],
    ids=["name-and-id", "neither", "grams-and-pieces", "zero-grams"],
)
def test_an_item_names_one_food_and_at_most_one_amount(item):
    with pytest.raises(ValidationError):
        ItemIn(**item)


@pytest.fixture()
async def session():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        s.add_all([User(id=1, username="me"), User(id=2, username="other")])
        s.add(Food(id=7, user_id=2, name="Leche", name_folded="leche", kcal_100g=49))
        await s.commit()
        yield s
    await engine.dispose()


async def test_a_food_id_that_is_not_yours_comes_back_missing(session):
    result = await log_items(
        session, 1, "claude", "r-1", [ItemIn(food_id=7, grams=100)], None, datetime.now(UTC)
    )

    assert result.logged == []
    assert [(u.text, u.status) for u in result.unresolved] == [("7", "missing")]


async def test_two_calls_with_one_request_id_at_once_write_once(session, monkeypatch):
    # La otra llamada ya guardó su respuesta, pero esta no la vio al empezar:
    # su commit choca con la clave única y devuelve lo de la primera.
    first = LogResult(logged=[], unresolved=[])
    item = ItemIn(name="leche", grams=100)
    session.add(
        McpOperation(
            user_id=1,
            client_id="claude",
            tool="log_food",
            request_id="r-1",
            request_hash=mcp_food._request_hash({"items": [item.model_dump()], "meal_slot": None}),
            result_json=first.model_dump_json(),
        )
    )
    await session.commit()
    real_replay = mcp_food._replay
    calls = []

    async def late_replay(*args):
        calls.append(args)
        return None if len(calls) == 1 else await real_replay(*args)

    monkeypatch.setattr(mcp_food, "_replay", late_replay)

    result = await log_items(session, 1, "claude", "r-1", [item], None, datetime.now(UTC))

    assert result == first
    assert await session.scalar(select(func.count()).select_from(LogEntry)) == 0
    assert await session.scalar(select(func.count()).select_from(McpOperation)) == 1


async def test_two_notes_of_one_incident_at_once_count_as_one(session, monkeypatch):
    # La otra llamada abrió el incidente justo después de que esta mirara: el
    # insert choca con el índice único y la ocurrencia se suma a la suya.
    first = await mcp_food.record_feedback(
        session, 1, "claude", kind="gap", tool="log_food", intent="log half an avocado"
    )
    await session.commit()
    real_bump = mcp_food._bump
    calls = []

    async def late_bump(*args):
        calls.append(args)
        return None if len(calls) == 1 else await real_bump(*args)

    monkeypatch.setattr(mcp_food, "_bump", late_bump)

    again = await mcp_food.record_feedback(
        session, 1, "chatgpt", kind="gap", tool="log_food", intent="Log half an avocado"
    )
    await session.commit()

    assert again.id == first.id
    assert again.occurrences == 2
    assert await session.scalar(select(func.count()).select_from(McpFeedback)) == 1


async def test_a_closed_incident_does_not_block_a_new_one(session):
    first = await mcp_food.record_feedback(
        session, 1, "claude", kind="gap", tool="log_food", intent="log half an avocado"
    )
    first.status = "done"
    await session.commit()

    again = await mcp_food.record_feedback(
        session, 1, "claude", kind="gap", tool="log_food", intent="log half an avocado"
    )
    await session.commit()

    assert again.id != first.id
    assert again.occurrences == 1
