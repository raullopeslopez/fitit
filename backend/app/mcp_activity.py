"""Herramientas MCP de actividad: `log_activity` y `correct_activity` (#429).

Lo de dominio está en `activity_log.py`; aquí se pone delante lo del chat: la
idempotencia por `request_id` (la misma de `mcp_food._once`, sobre
`mcp_operations`) y la traducción de lo que no se apunta a `McpRefused`.

`correct_activity` es una herramienta **aparte** y no una operación de
`log_activity`: reescribe o retira lo apuntado, así que va marcada destructiva y
un cliente puede pedir confirmación sólo para ella (docs/actividad.md §5).
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from .activity import ACTIVITY_CONTRACT, ActivityBlockIn, ActivitySessionIn
from .activity_log import (
    ActivityRefused,
    SessionOut,
    correct_session,
    log_session,
    retire_session,
)
from .mcp_food import McpOperation, McpRefused, _once

CHANNEL = "chat"


class LogSessionIn(ActivitySessionIn):
    """Una sesión para `log_activity`: el contrato, más cómo resolver un día que
    ya tiene entrenos."""

    workout_id: int | None = Field(
        default=None,
        description="Only when Fitit said the day already has a workout and the user "
        "says it is the same session: its blocks join that workout.",
    )
    confirm_new_session: bool = Field(
        default=False,
        description="Only when Fitit said the day already has a workout and the user "
        "says this is another session.",
    )


class LogActivityResult(BaseModel):
    contract: str = ACTIVITY_CONTRACT
    sessions: list[SessionOut]


class CorrectActivityResult(BaseModel):
    contract: str = ACTIVITY_CONTRACT
    session: SessionOut


async def log(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    request_id: str,
    sessions: list[LogSessionIn],
    *,
    today: date,
) -> LogActivityResult:
    payload = {"sessions": [s.model_dump(mode="json") for s in sessions]}

    async def work(operation: McpOperation) -> LogActivityResult:
        out = []
        for new in sessions:
            out.append(
                await log_session(
                    session,
                    user_id,
                    new,
                    today=today,
                    channel=CHANNEL,
                    source=CHANNEL,
                    workout_id=new.workout_id,
                    confirm_new_session=new.confirm_new_session,
                    mcp_operation_id=operation.id,
                )
            )
        return LogActivityResult(sessions=out)

    return await _guarded(session, user_id, client_id, "log_activity", request_id, payload, work, LogActivityResult)


async def correct(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    request_id: str,
    workout_id: int,
    blocks: list[ActivityBlockIn] | None,
    retire: bool,
) -> CorrectActivityResult:
    if retire == (blocks is not None):
        raise McpRefused("give either the new blocks or retire: true, not both and not neither")
    payload = {
        "workout_id": workout_id,
        "retire": retire,
        "blocks": None if blocks is None else [b.model_dump(mode="json") for b in blocks],
    }

    async def work(operation: McpOperation) -> CorrectActivityResult:
        if retire:
            out = await retire_session(
                session, user_id, workout_id, channel=CHANNEL, mcp_operation_id=operation.id
            )
        else:
            out = await correct_session(
                session, user_id, workout_id, blocks, channel=CHANNEL, mcp_operation_id=operation.id
            )
        return CorrectActivityResult(session=out)

    return await _guarded(
        session, user_id, client_id, "correct_activity", request_id, payload, work, CorrectActivityResult
    )


async def _guarded(session, user_id, client_id, tool, request_id, payload, work, result_type):
    """`_once`, con lo que no se apunta devuelto al chat y nada escrito."""
    try:
        return await _once(session, user_id, client_id, tool, request_id, payload, work, result_type)
    except ActivityRefused as refused:
        await session.rollback()
        raise McpRefused(str(refused)) from refused
    except McpRefused:
        await session.rollback()
        raise
