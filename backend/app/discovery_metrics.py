"""Lo que cuesta en el servidor una llamada al motor de descubrimiento (#426).

Una línea de log por llamada, desde cualquiera de sus puertas (`discover_foods`
en el chat, `POST /foods/discover`, `/batch` y `/alternatives` en la app):

    discovery surface=mcp questions=1 mode=hibrido from=default pool=12 window=12
    passed=12 returned=6 no_amount=0 external=enough_internal reasons=- sql=9
    bytes=3512 ms=14.2

(en una sola línea). Por pregunta, separados por comas si la llamada trae
varias: el modo y de dónde salió (`request`, `notes`, `default`), los candidatos
que el motor ordenó (`pool`, como mucho `SCAN`), los que miró para la cantidad
(`window`), los que pasaron los filtros en SQL (`passed`), los devueltos, cuántos
de ellos sin cantidad práctica, la decisión de salir fuera y los códigos de
`reasons` unidos con `+`. `-` es «no aplica en esta puerta». Por llamada: las
sentencias que llegaron a la base (`sql`), los bytes del JSON de la respuesta y
los milisegundos del motor, sin la autenticación ni la serialización.

**Sólo recuentos y códigos.** Nada de usuario, nombres de alimento ni texto que el
usuario escribió (`like`, `brand`, `exclude`): un test lee la línea con una
expresión cerrada (`tests/step_defs/test_food_discovery_metrics.py`).

Lo que no está aquí porque el servidor no lo ve: los tokens y el coste del
cliente (Claude, ChatGPT) y sus búsquedas fuera (docs/benchmark-descubrimiento.md).
Las llamadas del backend a la web o a un modelo tampoco: son cero por
construcción, y un escenario lo fija en todos los modos.
"""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from pydantic import BaseModel
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

# Bajo «app»: el único árbol que llega a Render (main._configure_logging).
log = logging.getLogger(__name__)

_FIELDS = (
    "mode",
    "mode_from",
    "pool",
    "window",
    "passed",
    "returned",
    "no_amount",
    "external",
    "reasons",
)
_KEYS = {"mode_from": "from"}


@dataclass
class Question:
    mode: str
    pool: int
    passed: int
    returned: int
    reasons: list[str]
    mode_from: str | None = None
    window: int | None = None
    no_amount: int | None = None
    external: str | None = None


@dataclass
class Probe:
    surface: str
    questions: list[Question] = field(default_factory=list)
    sql: int = 0
    bytes: int = 0
    ms: float | None = None
    _start: float = field(default_factory=time.perf_counter)

    def answer(self, out: BaseModel) -> BaseModel:
        """Para el reloj y pesa la respuesta: se llama con lo que se devuelve."""
        self.stop()
        self.bytes = len(out.model_dump_json().encode())
        return out

    def stop(self) -> None:
        if self.ms is None:
            self.ms = (time.perf_counter() - self._start) * 1000

    def line(self) -> str:
        def value(q: Question, name: str) -> str:
            v = getattr(q, name)
            if name == "reasons":
                return "+".join(v) or "-"
            return "-" if v is None else str(v)

        per_question = " ".join(
            f"{_KEYS.get(n, n)}={','.join(value(q, n) for q in self.questions) or '-'}"
            for n in _FIELDS
        )
        return (
            f"discovery surface={self.surface} questions={len(self.questions)} {per_question}"
            f" sql={self.sql} bytes={self.bytes} ms={self.ms:.1f}"
        )


_probe: ContextVar[Probe | None] = ContextVar("discovery_probe", default=None)


def note(**fields) -> None:
    """Lo apunta el motor por cada pregunta; fuera de `measure`, no hace nada."""
    probe = _probe.get()
    if probe is not None:
        probe.questions.append(Question(**fields))


@asynccontextmanager
async def measure(session: AsyncSession, surface: str) -> AsyncIterator[Probe]:
    """Mide lo que pasa dentro y deja la línea al salir, si no hubo error.

    Las sentencias se cuentan en la conexión de esta sesión, no en el engine:
    otra petición a la vez no se suma."""
    conn = (await session.connection()).sync_connection
    probe = Probe(surface)

    def count(*_args) -> None:
        probe.sql += 1

    event.listen(conn, "before_cursor_execute", count)
    token = _probe.set(probe)
    try:
        yield probe
    finally:
        _probe.reset(token)
        event.remove(conn, "before_cursor_execute", count)
    probe.stop()
    log.info(probe.line())
