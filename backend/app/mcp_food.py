"""La comida desde un chat (MCP), fase 1 de `docs/mcp-diseno.md`.

Ninguna regla vive aquí. Leer un día es `get_food_day`, buscar es `search_foods`,
casar un nombre con tus alimentos y decidir cuánto es lo mismo que hace la voz
(`voice.voice_lines`), apuntar es `new_entry` + `add_entries` del diario, y
deshacer es `remove_entry`, que también devuelve el plan a como estaba. Lo único
propio del MCP es quién puede escribir, que una llamada repetida no escriba dos
veces y el registro de mejoras.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .dish_draft import candidate_foods
from .models import Food, LogEntry, McpFeedback, McpOperation, User, visible_foods
from .naming import fold_exercise_name
from .food_day import read_food_day
from .nutrition import restante
from .routers.food_log import (
    add_entries,
    habits_for,
    lock_plan_meals,
    new_entry,
    remove_entry,
)
from .routers.targets import read_target
from .serialization import to_entry_out
from .routers.foods import search_foods
from .schemas import MealSlot
from .voice import Heard, line_amount, voice_lines

ToolName = Literal["get_day", "search_foods", "log_food", "undo_entries", "report_feedback"]
SEARCH_RESULTS = 10
# Lo evaluado (rechazado, duplicado, hecho) se borra a los 90 días de cerrarse.
# Lo que nadie ha mirado todavía se queda: no se pierde una queja sin leer.
FEEDBACK_RETENTION = timedelta(days=90)
CLOSED = ("rejected", "duplicate", "done")
OPEN = ("new", "accepted")
# Lo que un chat ya apuntó, en sus manos: se acota para que un fallo de bucle
# no apunte una semana de comidas en una llamada.
MAX_ITEMS = 20


class McpRefused(ValueError):
    """Lo que el chat pidió y Fitit no hace. El mensaje es para el modelo."""


# --- Lo que se devuelve ----------------------------------------------------------


class EntryOut(BaseModel):
    id: int
    food: str
    grams: float
    meal: str | None
    kcal: float | None
    protein: float | None
    fat: float | None
    carbs: float | None
    from_chat: bool


class DayOut(BaseModel):
    """Un día alimentario (corta a las 04:00). Un total `null` es desconocido,
    nunca cero: `unknown` dice cuántas entradas no tienen ese nutriente."""

    date: date
    status: Literal["complete", "empty", "incomplete"]
    entries: list[EntryOut]
    totals: dict[str, float | None]
    unknown: dict[str, int]
    target_kcal: float | None
    remaining_kcal: float | None


class Portion(BaseModel):
    label: str
    grams: float


class FoundFood(BaseModel):
    id: int
    name: str
    brand: str | None
    mine: bool
    kcal_100g: float | None
    protein_100g: float | None
    fat_100g: float | None
    carbs_100g: float | None
    portions: list[Portion]


class FoodsFound(BaseModel):
    foods: list[FoundFood]


class Candidate(BaseModel):
    id: int
    name: str


class Unresolved(BaseModel):
    """Una línea que no se apuntó. `ambiguous`: elige uno de `candidates` y vuelve
    a llamar con su `food_id`. `missing`: no está entre tus alimentos ni en el
    catálogo (darlo de alta es cosa de la app). `needs_amount`: di los gramos o
    las piezas (piezas sólo si el alimento tiene peso por pieza). `text` es lo que
    se pidió, o el nombre del alimento si se pidió por `food_id`."""

    text: str
    status: Literal["ambiguous", "missing", "needs_amount"]
    candidates: list[Candidate] = []


class LogResult(BaseModel):
    logged: list[EntryOut]
    unresolved: list[Unresolved]


class UndoResult(BaseModel):
    undone: list[int]


class FeedbackOut(BaseModel):
    id: int
    status: str
    occurrences: int


# --- Lo que entra ---------------------------------------------------------------


class ItemIn(BaseModel):
    """Una cosa comida: por nombre (`name`) o por id (`food_id`), con `grams` o
    `pieces` (unidades: «2 huevos»). Sin cantidad, Fitit usa la tuya de siempre
    si la hay."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    food_id: int | None = None
    grams: float | None = Field(default=None, gt=0, le=5000)
    pieces: float | None = Field(default=None, gt=0, le=50)

    @model_validator(mode="after")
    def _one_food_one_amount(self) -> ItemIn:
        if (self.name is None) == (self.food_id is None):
            raise ValueError("give either name or food_id")
        if self.grams is not None and self.pieces is not None:
            raise ValueError("give grams or pieces, not both")
        return self


# --- Leer -----------------------------------------------------------------------


def _entry_out(entry) -> EntryOut:
    return EntryOut(
        id=entry.id,
        food=entry.food_name,
        grams=entry.grams,
        meal=entry.meal_slot,
        kcal=entry.kcal,
        protein=entry.protein,
        fat=entry.fat,
        carbs=entry.carbs,
        from_chat=entry.entry_source == "mcp",
    )


def _entry_from_row(entry: LogEntry) -> EntryOut:
    return EntryOut(
        id=entry.id,
        food=entry.food_name_snapshot,
        grams=entry.grams,
        meal=entry.meal_slot,
        kcal=entry.kcal,
        protein=entry.protein,
        fat=entry.fat,
        carbs=entry.carbs,
        from_chat=True,
    )


MAIN_NUTRIENTS = ("kcal", "protein", "fat", "carbs", "fiber")


async def read_day(session: AsyncSession, user_id: int, day: date) -> DayOut:
    """Lo mismo que lee la app (`read_food_day`, los totales de `sumar_nutrientes`),
    pero sin `get_food_day`: esa congela el objetivo de hoy al leerlo, y un chat
    que sólo lee no escribe en la base. El objetivo sale de `read_target`."""
    entries, totals, unknown = await read_food_day(session, user_id, day)
    user = await session.get(User, user_id)
    target = await read_target(session, user_id, day, user.objetivo_kcal)
    status = "empty" if not entries else "incomplete" if unknown.get("kcal") else "complete"
    return DayOut(
        date=day,
        status=status,
        entries=[_entry_out(to_entry_out(e)) for e in entries],
        totals={n: totals.get(n) for n in MAIN_NUTRIENTS},
        unknown={n: unknown.get(n, 0) for n in MAIN_NUTRIENTS},
        target_kcal=target,
        remaining_kcal=restante(target, totals.get("kcal")),
    )


async def find_foods(session: AsyncSession, user_id: int, text: str) -> FoodsFound:
    found = await search_foods(q=text, user_id=user_id, session=session)
    return FoodsFound(
        foods=[
            FoundFood(
                id=f.id,
                name=f.name,
                brand=f.brand,
                mine=f.is_mine,
                kcal_100g=f.kcal_100g,
                protein_100g=f.protein_100g,
                fat_100g=f.fat_100g,
                carbs_100g=f.carbs_100g,
                portions=[Portion(label=p.label, grams=p.grams) for p in f.portions],
            )
            for f in found[:SEARCH_RESULTS]
        ]
    )


# --- Escribir una vez -----------------------------------------------------------


def _request_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


async def _replay(session, user_id, client_id, tool, request_id, request_hash) -> str | None:
    """Lo que ya se contestó a esta misma petición, o `None` si es nueva."""
    done = await session.scalar(
        select(McpOperation).where(
            McpOperation.user_id == user_id,
            McpOperation.client_id == client_id,
            McpOperation.tool == tool,
            McpOperation.request_id == request_id,
        )
    )
    if done is None:
        return None
    if done.request_hash != request_hash:
        raise McpRefused(
            f"request id {request_id!r} was already used for another request; "
            "use a new request id for a new request"
        )
    return done.result_json


async def _once(session, user_id, client_id, tool, request_id, payload, work, result_type):
    """Hace `work` una sola vez por `request_id`: repetirla devuelve lo mismo."""
    request_hash = _request_hash(payload)
    stored = await _replay(session, user_id, client_id, tool, request_id, request_hash)
    if stored is not None:
        return result_type.model_validate_json(stored)
    operation = McpOperation(
        user_id=user_id,
        client_id=client_id,
        tool=tool,
        request_id=request_id,
        request_hash=request_hash,
        result_json="{}",
    )
    try:
        # La operación va primero: con dos llamadas iguales a la vez, la segunda
        # choca aquí con la clave única (Postgres la hace esperar a que la
        # primera confirme) antes de escribir nada.
        session.add(operation)
        await session.flush()
        result = await work(operation)
        operation.result_json = result.model_dump_json()
        await session.commit()
    except IntegrityError:
        # Gana la primera, y esta contesta lo mismo que ella.
        await session.rollback()
        stored = await _replay(session, user_id, client_id, tool, request_id, request_hash)
        if stored is None:  # pragma: no cover - otro choque, no el de la clave: que suba
            raise
        return result_type.model_validate_json(stored)
    return result


# --- Apuntar --------------------------------------------------------------------


async def log_items(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    request_id: str,
    items: list[ItemIn],
    meal_slot: MealSlot | None,
    moment: datetime,
) -> LogResult:
    payload = {"items": [i.model_dump() for i in items], "meal_slot": meal_slot}

    async def work(operation: McpOperation) -> LogResult:
        resolved, unresolved, no_portion = await _resolve(session, user_id, items)
        entries = [
            new_entry(
                food,
                grams,
                user_id=user_id,
                moment=moment,
                meal_slot=meal_slot,
                entry_source="mcp",
                measure=measure,
                measure_count=count,
            )
            for food, grams, measure, count in resolved
        ]
        for entry in entries:
            entry.mcp_operation_id = operation.id
        await add_entries(session, user_id, entries)
        # Sólo el nombre: ni la cantidad ni el resto de la comida. En orden de
        # huella y sin repetir, para que dos llamadas que tocan los mismos
        # incidentes los bloqueen en el mismo orden y no se interbloqueen.
        # Sin cantidad no es un hueco de Fitit (el chat tiene que preguntarla);
        # piezas de un alimento sin peso por pieza, sí.
        details = {f'{u.status}: "{u.text}"' for u in unresolved if u.status != "needs_amount"}
        details |= {f'no weight per piece: "{name}"' for name in no_portion}
        if details:
            await purge_feedback(session, user_id)
        for detail in sorted(details, key=lambda d: _fingerprint("signal", "log_food", d)):
            await record_feedback(
                session,
                user_id,
                client_id,
                kind="signal",
                tool="log_food",
                intent="log a food by name",
                detail=detail,
            )
        return LogResult(logged=[_entry_from_row(e) for e in entries], unresolved=unresolved)

    return await _once(
        session, user_id, client_id, "log_food", request_id, payload, work, LogResult
    )


async def _resolve(session: AsyncSession, user_id: int, items: list[ItemIn]):
    names = [i.name for i in items if i.name]
    by_name = await candidate_foods(session, user_id, names) if names else []
    ids = [i.food_id for i in items if i.food_id is not None]
    by_id = (
        {
            f.id: f
            for f in (
                await session.execute(
                    select(Food)
                    .options(selectinload(Food.aliases), selectinload(Food.portions))
                    .where(Food.id.in_(ids), visible_foods(user_id))
                )
            ).scalars()
        }
        if ids
        else {}
    )
    habits = await habits_for(session, user_id, [f.id for f in by_name] + list(by_id))

    resolved, unresolved, no_portion = [], [], set()
    for item in items:
        text = item.name or str(item.food_id)
        heard = Heard(
            text=text,
            name=item.name or "",
            quantity=item.grams if item.grams is not None else item.pieces,
            unit="g" if item.grams is not None else None,
        )
        if item.food_id is not None:
            food = by_id.get(item.food_id)
            if food is None:
                unresolved.append(Unresolved(text=text, status="missing"))
                continue
            # Por id, el chat lo reconoce por su nombre, no por el número.
            text = food.name
            heard = Heard(text=text, name=food.name, quantity=heard.quantity, unit=heard.unit)
            amount = line_amount(heard, food, user_id, habits.get(food.id))
        else:
            line = voice_lines([heard], by_name, user_id, habits)[0]
            if line.status != "chosen":
                unresolved.append(
                    Unresolved(
                        text=text,
                        status=line.status,
                        candidates=[Candidate(id=f.id, name=f.name) for f in line.candidates],
                    )
                )
                continue
            food = line.food
            amount = {
                "grams": line.grams,
                "measure": line.measure,
                "measure_count": line.measure_count,
            }
        if amount.get("grams") is None:
            unresolved.append(Unresolved(text=text, status="needs_amount"))
            if item.pieces is not None:
                no_portion.add(food.name)
            continue
        resolved.append((food, amount["grams"], amount.get("measure"), amount.get("measure_count")))
    return resolved, unresolved, no_portion


# --- Deshacer -------------------------------------------------------------------


async def undo(
    session: AsyncSession, user_id: int, client_id: str, request_id: str, entry_ids: list[int]
) -> UndoResult:
    payload = {"entry_ids": sorted(set(entry_ids))}

    async def work(_operation: McpOperation) -> UndoResult:
        rows = (
            (
                await session.execute(
                    select(LogEntry)
                    .join(McpOperation, McpOperation.id == LogEntry.mcp_operation_id)
                    .where(
                        LogEntry.id.in_(payload["entry_ids"]),
                        LogEntry.user_id == user_id,
                        McpOperation.user_id == user_id,
                        McpOperation.client_id == client_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        foreign = sorted(set(payload["entry_ids"]) - {r.id for r in rows})
        if foreign:
            raise McpRefused(
                f"can only undo what this chat logged; entries {foreign} were not logged by it "
                "(or are already undone)"
            )
        # Todas las comidas del lote, de una vez y en orden, antes de borrar
        # ninguna: bloquearlas según se recorren dejaba a dos lotes esperándose.
        await lock_plan_meals(session, user_id, list(rows))
        for entry in rows:
            await remove_entry(session, entry, user_id)
        return UndoResult(undone=payload["entry_ids"])

    try:
        return await _once(
            session, user_id, client_id, "undo_entries", request_id, payload, work, UndoResult
        )
    except McpRefused:
        await session.rollback()
        raise


# --- Mejoras --------------------------------------------------------------------


def _fingerprint(kind: str, tool: str, text: str) -> str:
    folded = re.sub(r"\s+", " ", fold_exercise_name(text)).strip()
    return hashlib.sha256(f"{kind}|{tool}|{folded}".encode()).hexdigest()


async def purge_feedback(session: AsyncSession, user_id: int) -> None:
    """Borra lo evaluado hace más de 90 días. Una vez por llamada, y saltando lo
    que otra llamada tenga bloqueado (`SKIP LOCKED`): purgar no espera a nadie
    ni se cruza con otra purga; lo que quede se borra la próxima vez."""
    expired = (
        select(McpFeedback.id)
        .where(
            McpFeedback.user_id == user_id,
            McpFeedback.status.in_(CLOSED),
            McpFeedback.resolved_at < datetime.now(UTC) - FEEDBACK_RETENTION,
        )
        .order_by(McpFeedback.id)
        .with_for_update(skip_locked=True)
    )
    ids = list(await session.scalars(expired))
    if ids:
        await session.execute(delete(McpFeedback).where(McpFeedback.id.in_(ids)))


async def record_feedback(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    *,
    kind: str,
    tool: str,
    intent: str,
    detail: str | None = None,
    example: str | None = None,
) -> McpFeedback:
    """Guarda un tropiezo o una idea. Si ya hay uno abierto igual, lo cuenta otra vez.

    Igual es la misma clase, la misma herramienta y el mismo texto clave (lo
    que se quería, o el detalle de una señal), sin mayúsculas ni espacios de
    más. Quien la llame varias veces en una transacción lo hace en orden de
    huella. Sin commit; la purga va aparte (`purge_feedback`).
    """
    now = datetime.now(UTC)
    fingerprint = _fingerprint(kind, tool, detail if kind == "signal" else intent)
    bumped = await _bump(session, user_id, fingerprint, now)
    if bumped is not None:
        return bumped
    note = McpFeedback(
        user_id=user_id,
        client_id=client_id,
        kind=kind,
        tool=tool,
        intent=intent,
        detail=detail,
        example=example,
        fingerprint=fingerprint,
        occurrences=1,
        created_at=now,
        last_seen_at=now,
        status="new",
    )
    try:
        async with session.begin_nested():
            session.add(note)
    except IntegrityError:
        # Otra llamada abrió el mismo incidente entre el `_bump` y este insert:
        # el índice único (`uq_mcp_feedback_open_incident`) lo ha parado, y
        # esta ocurrencia se suma a la suya.
        bumped = await _bump(session, user_id, fingerprint, now)
        if bumped is None:  # pragma: no cover - otro choque, no el del incidente: que suba
            raise
        return bumped
    return note


async def _bump(session: AsyncSession, user_id: int, fingerprint: str, now: datetime):
    """Suma una ocurrencia al incidente abierto, en una sola sentencia (dos a la
    vez no se pisan el recuento). Devuelve la fila, o `None` si no hay abierto."""
    note_id = await session.scalar(
        update(McpFeedback)
        .where(
            McpFeedback.user_id == user_id,
            McpFeedback.fingerprint == fingerprint,
            McpFeedback.status.in_(OPEN),
        )
        .values(occurrences=McpFeedback.occurrences + 1, last_seen_at=now)
        .returning(McpFeedback.id)
    )
    if note_id is None:
        return None
    return await session.get(McpFeedback, note_id, populate_existing=True)
