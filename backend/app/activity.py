"""Actividad resumida: lo que se hizo, contado como se cuenta (#428).

«Ayer hice 15 minutos de pierna, 15 andando y 15 corriendo» no trae series,
repeticiones ni cargas, y no hay que inventarlas para guardarlo. Una sesión así
es un `Workout` como cualquier otro (mismo `Day`, mismo historial), con
**bloques** (`ActivityBlock`) en vez de —o además de— series. Diseño y
razones: `docs/actividad.md`.

Este módulo es el contrato: qué se puede decir de un bloque, en qué unidades, y
qué se rechaza. Reglas que no se negocian:

- **Desconocido no es cero.** Velocidad, distancia, inclinación, intensidad y
  si el móvil contó esos pasos son `None` cuando nadie lo dijo.
- **Un rango es un rango.** «5–5,5 km/h» se guarda como `(5, 5.5)`; un valor
  solo es un rango de uno. La duración también: «unos 20–30 min» es
  `(20, 30)` y por fuerza estimada.
- **Nada de kcal.** El gasto lo calcula Fitit (#431) con método versionado; el
  contrato no tiene dónde poner una cifra de energía que traiga un modelo.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# Sube cuando cambie el significado de un campo, no cuando se añada uno opcional.
ACTIVITY_CONTRACT = "activity/1"

# La actividad va por día civil de Madrid (el mismo reloj que `DIARY_TIMEZONE`
# del servidor MCP), **sin** el corte de las 04:00 del diario de comida: igual
# que pasos y peso. Un paseo de la 01:00 es de ese día.
ACTIVITY_TIMEZONE = ZoneInfo("Europe/Madrid")

BlockKind = Literal["strength", "walk", "run", "cardio"]
Intensity = Literal["low", "moderate", "high"]

# Con lo que se mueve (velocidad o distancia): todo menos la fuerza.
MOVING_KINDS = frozenset({"walk", "run", "cardio"})

# Topes de cordura, no de fisiología: frenan un error de unidades (segundos por
# minutos, m/s por km/h), no a un ultramaratoniano.
MAX_BLOCK_MINUTES = 12 * 60
MAX_SPEED_KMH = 40.0
MAX_DISTANCE_KM = 300.0
MAX_INCLINE_PCT = 30.0

# Cuánto puede tener de antigüedad una pesada para servir de peso a una fecha.
# Más atrás y el número ya no es el tuyo de ese día: mejor desconocido.
WEIGHT_MAX_AGE = timedelta(days=30)


def _range(value, *, positive: bool) -> tuple[float, float] | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        low = high = float(value)
    else:
        items = list(value)
        if len(items) != 2:
            raise ValueError("un rango son dos números: [mínimo, máximo]")
        low, high = float(items[0]), float(items[1])
    if positive and low <= 0:
        raise ValueError("tiene que ser mayor que 0")
    if high < low:
        raise ValueError("el máximo no puede ser menor que el mínimo")
    return low, high


class ActivityBlockIn(BaseModel):
    """Un tramo de la sesión: qué, cuánto tiempo y, si se sabe, cómo."""

    model_config = ConfigDict(extra="forbid")

    kind: BlockKind = Field(
        description="strength (any resistance work), walk, run, or cardio (bike, "
        "elliptical, rowing, anything else that is not walking or running)"
    )
    # Lo que dijo el usuario, para reconocerlo después («cinta», «pierna»).
    label: str | None = Field(
        default=None, max_length=80, description="What the user called it: «pierna», «cinta»."
    )
    # Minutos: un número o [mín, máx]. Obligatorio — sin duración no hay bloque
    # que contar; si no se sabe, se estima con rango y `duration_exact=False`.
    minutes: int | tuple[int, int] = Field(
        description="Minutes, as said: a number, or [min, max] for «20-30 min»."
    )
    duration_exact: bool | None = Field(
        default=None,
        description="false when the user said «about» or you estimated it. "
        "A range is never exact. Omit: a single number is exact.",
    )
    speed_kmh: float | tuple[float, float] | None = Field(
        default=None,
        description="km/h: a number, or [min, max] for «5-5,5» or «alternating 6,5-8,5». "
        "Only for walk, run and cardio. Omit if not said.",
    )
    distance_km: float | None = Field(
        default=None, gt=0, le=MAX_DISTANCE_KM, description="Only if said. Omit otherwise."
    )
    incline_pct: float | None = Field(
        default=None, ge=0, le=MAX_INCLINE_PCT, description="Treadmill incline %, only if said."
    )
    intensity: Intensity | None = Field(default=None, description="Only if said or obvious.")
    # Si el móvil llevaba la cuenta de esos pasos (cinta con el móvil en el
    # bolsillo: sí). Decide si el bloque se suma o ya está en los pasos (#431).
    in_step_count: bool | None = Field(
        default=None,
        description="Whether the phone was on them counting steps (true on a treadmill "
        "with the phone in the pocket). Omit if unknown.",
    )
    note: str | None = Field(default=None, max_length=200)

    @field_validator("minutes", mode="before")
    @classmethod
    def _minutes(cls, value):
        rango = _range(value, positive=True)
        if rango is None:
            raise ValueError("hace falta la duración")
        low, high = rango
        if low != int(low) or high != int(high):
            raise ValueError("minutos enteros")
        if high > MAX_BLOCK_MINUTES:
            raise ValueError(f"un bloque no pasa de {MAX_BLOCK_MINUTES} minutos")
        return int(low), int(high)

    @field_validator("speed_kmh", mode="before")
    @classmethod
    def _speed(cls, value):
        rango = _range(value, positive=True)
        if rango is not None and rango[1] > MAX_SPEED_KMH:
            raise ValueError(f"velocidad en km/h, hasta {MAX_SPEED_KMH:g}")
        return rango

    @model_validator(mode="after")
    def _coherent(self):
        is_range = self.minutes[0] != self.minutes[1]
        if self.duration_exact is None:
            self.duration_exact = not is_range
        elif self.duration_exact and is_range:
            raise ValueError("una duración en rango no puede ser exacta")
        if self.kind not in MOVING_KINDS and (
            self.speed_kmh is not None or self.distance_km is not None
        ):
            raise ValueError("la fuerza no tiene velocidad ni distancia")
        return self


class ActivitySessionIn(BaseModel):
    """Una sesión: su día civil y sus bloques, en el orden en que se hicieron."""

    model_config = ConfigDict(extra="forbid")

    day: date = Field(description="The civil day it was done (YYYY-MM-DD), Madrid time.")
    name: str | None = Field(
        default=None, max_length=80, description="Omit: Fitit names it from its blocks."
    )
    blocks: list[ActivityBlockIn] = Field(
        min_length=1, max_length=20, description="In the order they were done."
    )

    def total_minutes(self) -> tuple[int, int]:
        return (
            sum(b.minutes[0] for b in self.blocks),
            sum(b.minutes[1] for b in self.blocks),
        )


def activity_date(moment: datetime) -> date:
    """El día civil de Madrid de un instante. Sin corte de las 04:00."""
    return moment.astimezone(ACTIVITY_TIMEZONE).date()


def weight_on(weighings: Iterable[tuple[date, float]], day: date) -> tuple[float, date] | None:
    """El peso que vale para `day`: la última pesada de ese día o anterior.

    Nunca una posterior —sería usar el futuro para explicar el pasado— y nunca
    una de hace más de `WEIGHT_MAX_AGE`. Devuelve también la fecha de la
    pesada, para que el cálculo diga de cuándo es el peso que usó.
    """
    best: tuple[date, float] | None = None
    for measured_on, kg in weighings:
        if measured_on > day or day - measured_on > WEIGHT_MAX_AGE:
            continue
        if best is None or measured_on > best[0]:
            best = (measured_on, kg)
    return None if best is None else (best[1], best[0])
