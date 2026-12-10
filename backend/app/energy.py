"""Gasto activo: cuánto cuesta lo que se hizo, por encima del reposo (#431).

Aritmética pura, sin base de datos. Todo sale **en rango** (`Estimate.low`,
`.high`) y **neto sobre reposo**: el reposo ya está en el basal, y sumarlo otra
vez es la forma más común de inflar el gasto. Nunca se usan kcal que traiga un
modelo: aquí entran tipo, duración, velocidad, inclinación, intensidad y peso.

Fuentes (docs/actividad.md §7):

- **Andar y correr: ecuaciones metabólicas del ACSM.** VO2 neto (ml/kg/min) =
  0,1·v + 1,8·v·pendiente andando y 0,2·v + 0,9·v·pendiente corriendo, con v en
  m/min. 1 L de O2 ≈ 5 kcal. Andar está validada a 50–100 m/min (3–6 km/h) y
  correr por encima de 134 m/min (8 km/h); fuera de eso se extrapola.
- **Fuerza y cardio genérico: Compendium of Physical Activities 2024**, en
  rangos de MET por intensidad, (MET − 1) × kg × horas. Fuerza: 3,0 (con el
  propio peso) a 6,0 (vigorosa). Cardio: 3,5 (bici muy suave) a 9,0 (elíptica
  vigorosa).
- **Pasos: la constante de `targets.KCAL_PASO_KG`** (0,0005 kcal por paso y kg).

Lo que se supone se dice en `assumptions`; nada se calla.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from .targets import KCAL_PASO_KG, SEDENTARIO

# Sube cuando cambie una constante o una ecuación: una cifra de energía que no
# dice con qué método salió no se puede comparar con la de otro día.
ENERGY_METHOD = "energy/1"

KCAL_PER_LITRE_O2 = 5.0

# Velocidad supuesta cuando nadie la dijo (km/h): andar normal y trotar a correr.
ASSUMED_SPEED_KMH = {"walk": (4.0, 6.0), "run": (7.0, 11.0)}

# MET brutos del Compendium 2024 por intensidad; None = no se dijo.
STRENGTH_MET = {
    "low": (3.0, 3.5),
    "moderate": (3.5, 5.0),
    "high": (5.0, 6.0),
    None: (3.0, 6.0),
}
CARDIO_MET = {
    "low": (3.5, 5.0),
    "moderate": (5.0, 6.8),
    "high": (6.8, 9.0),
    None: (3.5, 9.0),
}

# Pasos por minuto al andar y al correr: lo que el móvil habrá contado ya de un
# bloque que lleva encima.
CADENCE = {"walk": (100.0, 130.0), "run": (150.0, 180.0)}

# Días con la actividad completa que hacen falta en la ventana para comparar un
# día con lo habitual. Los mismos que pide el gasto medido.
MIN_BASELINE_DAYS = 14


@dataclass(frozen=True)
class Estimate:
    low: float
    high: float
    method: str
    assumptions: tuple[str, ...] = ()

    def __add__(self, other: Estimate) -> Estimate:
        return Estimate(
            self.low + other.low,
            self.high + other.high,
            "sum",
            tuple(dict.fromkeys(self.assumptions + other.assumptions)),
        )


def _acsm_net_vo2(kind: str, kmh: float, grade: float) -> float:
    v = kmh * 1000 / 60
    if kind == "walk":
        return 0.1 * v + 1.8 * v * grade
    return 0.2 * v + 0.9 * v * grade


def _met_net(mets: tuple[float, float], kg: float, minutes: tuple[int, int]) -> tuple[float, float]:
    return (
        (mets[0] - 1) * kg * minutes[0] / 60,
        (mets[1] - 1) * kg * minutes[1] / 60,
    )


def _moving(block: Mapping, kg: float) -> Estimate:
    kind = block["kind"]
    lo_min, hi_min = block["minutes"]
    assumptions: list[str] = []
    speed = block.get("speed_kmh")
    if speed is None and block.get("distance_km"):
        d = block["distance_km"]
        speed = (d / (hi_min / 60), d / (lo_min / 60))
        assumptions.append("speed_from_distance")
    if speed is None:
        speed = ASSUMED_SPEED_KMH[kind]
        assumptions.append("speed_assumed")
    incline = block.get("incline_pct")
    grade = (incline or 0.0) / 100
    if incline is None:
        assumptions.append("flat_assumed")
    per_min = [
        _acsm_net_vo2(kind, s, grade) * kg * KCAL_PER_LITRE_O2 / 1000 for s in speed
    ]
    low, high = per_min[0] * lo_min, per_min[1] * hi_min
    method = "acsm_walk" if kind == "walk" else "acsm_run"

    # Lo que los pasos del día ya cuentan de este bloque.
    steps = (CADENCE[kind][0] * lo_min, CADENCE[kind][1] * hi_min)
    counted = (steps[0] * KCAL_PASO_KG * kg, steps[1] * KCAL_PASO_KG * kg)
    extra = (max(0.0, low - counted[1]), max(0.0, high - counted[0]))
    in_steps = block.get("in_step_count")
    if in_steps is True:
        low, high = extra
        assumptions.append("already_in_steps")
    elif in_steps is None:
        low = extra[0]
        assumptions.append("step_overlap_unknown")
    return Estimate(low, high, method, tuple(assumptions))


def block_energy(block: Mapping, kg: float | None) -> Estimate | None:
    """El gasto neto de un bloque (`minutes`, `speed_kmh`… como `BlockOut`)."""
    if kg is None:
        return None
    if block["kind"] in ("walk", "run"):
        return _moving(block, kg)
    table, method = (
        (STRENGTH_MET, "compendium_strength")
        if block["kind"] == "strength"
        else (CARDIO_MET, "compendium_cardio")
    )
    intensity = block.get("intensity")
    low, high = _met_net(table[intensity], kg, tuple(block["minutes"]))
    assumptions = () if intensity else ("intensity_unknown",)
    if block["kind"] == "cardio" and block.get("in_step_count") is True:
        # Una elíptica con el móvil encima ya suma pasos, en cuántos no se sabe:
        # el suelo baja a 0 en vez de contarlo dos veces.
        assumptions += ("already_in_steps",)
        low = 0.0
    return Estimate(low, high, method, assumptions)


def sets_session_energy(minutes: int | None, kg: float | None) -> Estimate | None:
    """Una sesión sin bloques, con el tiempo que infieren sus series: fuerza de
    intensidad desconocida. Sin tiempo, desconocida — **no** los 45 minutos que
    supone `targets` para su media (docs/actividad.md §7)."""
    if minutes is None or kg is None:
        return None
    low, high = _met_net(STRENGTH_MET[None], kg, (minutes, minutes))
    return Estimate(low, high, "compendium_strength", ("intensity_unknown", "timed_by_sets"))


def steps_energy(steps: int | None, kg: float | None) -> Estimate | None:
    if steps is None or kg is None:
        return None
    kcal = steps * KCAL_PASO_KG * kg
    return Estimate(kcal, kcal, "steps")


@dataclass(frozen=True)
class DayActive:
    """El gasto activo de un día, y cuánto de él se conoce."""

    estimate: Estimate | None
    # complete · partial (falta algo: es un suelo) · none (sin peso no hay cifra).
    coverage: str
    gaps: list[str] = field(default_factory=list)


def day_active(
    *,
    steps: int | None,
    sessions: list[Estimate],
    sessions_without_duration: int,
    kg: float | None,
    finished: bool,
) -> DayActive:
    gaps = []
    if kg is None:
        return DayActive(None, "none", ["weight_missing"])
    if steps is None:
        gaps.append("steps_missing")
    if sessions_without_duration:
        gaps.append("session_without_duration")
    if not finished:
        gaps.append("day_not_finished")
    total = Estimate(0.0, 0.0, "sum")
    for part in [steps_energy(steps, kg), *sessions]:
        if part is not None:
            total = total + part
    total = Estimate(total.low, total.high, ENERGY_METHOD, total.assumptions)
    return DayActive(total, "partial" if gaps else "complete", gaps)


@dataclass(frozen=True)
class DailyExpenditure:
    """El gasto de un día concreto. No es el gasto medio ni lo sustituye."""

    estimate: Estimate | None
    # mean_adjusted · basal_plus_active · None
    method: str | None
    reasons: list[str] = field(default_factory=list)


def daily_expenditure(
    *,
    mean_kcal: float | None,
    mean_source: str | None,
    basal: float | None,
    active_day: Estimate | None,
    active_mean: Estimate | None,
    day_complete: bool,
    baseline_days: int,
) -> DailyExpenditure:
    """Lo que se gastó un día: el gasto medio movido por lo que ese día se hizo
    **por encima o por debajo de lo habitual**, nunca el medio más todo lo del día.

    1. Con gasto medio (medido o fórmula) y una media de actividad comparable
       (`baseline_days` completos): medio + (día − media), en rango.
    2. Si no, con basal: basal × 1,2 (sedentario) + actividad del día — es el
       camino de `gasto_por_formula` con pasos, aplicado a un día.
    3. Si no, desconocido. Y siempre desconocido con el día incompleto: un suelo
       de actividad no da un gasto.
    """
    if not day_complete or active_day is None:
        return DailyExpenditure(None, None, ["day_incomplete"])
    reasons = []
    if mean_kcal is not None and active_mean is not None and baseline_days >= MIN_BASELINE_DAYS:
        low = mean_kcal + active_day.low - active_mean.high
        high = mean_kcal + active_day.high - active_mean.low
        return DailyExpenditure(
            Estimate(low, high, ENERGY_METHOD, (f"mean_{mean_source}",)), "mean_adjusted"
        )
    if mean_kcal is not None:
        reasons.append("no_comparable_baseline")
    if basal is not None:
        base = basal * SEDENTARIO
        return DailyExpenditure(
            Estimate(base + active_day.low, base + active_day.high, ENERGY_METHOD, ("basal_sedentary",)),
            "basal_plus_active",
            reasons,
        )
    return DailyExpenditure(None, None, reasons + ["no_mean_or_basal"])
