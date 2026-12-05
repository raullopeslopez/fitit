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
            request_hash=mcp_food._request_hash(
                {"items": [item.model_dump()], "meal_slot": None, "day": None}
            ),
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


# --- Bloqueos en orden fijo (los interbloqueos sólo se ven en Postgres) -----------


async def _log(session, slot, request_id):
    result = await log_items(
        session, 1, "claude", request_id, [ItemIn(food_id=8, grams=100)], slot, datetime.now(UTC)
    )
    return result.logged[0].id


async def test_undo_locks_every_meal_of_the_batch_before_removing_any(session, monkeypatch):
    session.add(Food(id=8, user_id=1, name="Pan", name_folded="pan", kcal_100g=250))
    await session.commit()
    ids = [await _log(session, "comida", "r-1"), await _log(session, "desayuno", "r-2")]
    events = []
    real_lock, real_remove = mcp_food.lock_plan_meals, mcp_food.remove_entry

    async def lock(session_, user_id, entries):
        events.append(("lock", sorted(e.meal_slot for e in entries)))
        await real_lock(session_, user_id, entries)

    async def remove(session_, entry, user_id):
        events.append(("remove", entry.meal_slot))
        await real_remove(session_, entry, user_id)

    monkeypatch.setattr(mcp_food, "lock_plan_meals", lock)
    monkeypatch.setattr(mcp_food, "remove_entry", remove)

    await mcp_food.undo(session, 1, "claude", "u-1", ids)

    assert events[0] == ("lock", ["comida", "desayuno"])
    assert [kind for kind, _ in events[1:]] == ["remove", "remove"]


async def test_the_plan_lock_takes_rows_in_id_order(session, monkeypatch):
    from sqlalchemy.dialects import postgresql

    from app.routers.food_log import lock_plan_meals

    statements = []
    real_execute = session.execute

    async def spy(statement, *args, **kwargs):
        statements.append(str(statement.compile(dialect=postgresql.dialect())))
        return await real_execute(statement, *args, **kwargs)

    monkeypatch.setattr(session, "execute", spy)
    entries = [
        LogEntry(log_date=datetime(2026, 12, 4).date(), meal_slot=slot)
        for slot in ("cena", "comida")
    ]

    await lock_plan_meals(session, 1, entries)

    (sql,) = statements
    assert sql.rstrip().endswith("ORDER BY plan_entries.id FOR UPDATE OF plan_entries")


@pytest.mark.parametrize("names", [["zanahoria", "aguacate"], ["aguacate", "zanahoria"]])
async def test_signals_are_recorded_in_the_same_order_whatever_the_order_of_the_food(
    session, monkeypatch, names
):
    recorded = []

    async def record(session_, user_id, client_id, **note):
        recorded.append(note["detail"])

    monkeypatch.setattr(mcp_food, "record_feedback", record)
    items = [ItemIn(name=n, grams=100) for n in names + names[:1]]

    await log_items(session, 1, "claude", "r-" + names[0], items, None, datetime.now(UTC))

    by_fingerprint = sorted(
        {'missing: "aguacate"', 'missing: "zanahoria"'},
        key=lambda d: mcp_food._fingerprint("signal", "log_food", d),
    )
    assert recorded == by_fingerprint
