"""¿Ese día de comida está cerrado para hacer balance? Tres preguntas, no una (#448).

Hasta aquí todo se resumía en «≥ 3 comidas» (`targets.dia_completo`). Son tres
cosas distintas (`docs/energia-v2.md` §3) y aquí se contestan por separado:

- **Integridad nutricional:** ¿todas las entradas tienen kcal? Una sin medir es
  desconocida, no cero («NULL no es 0»).
- **Exhaustividad:** ¿lo apuntado es todo lo que comiste? Declarada (el plan con
  todas sus comidas dichas) o inferida (sin plan, ≥ `COMIDAS_MINIMAS` comidas).
- **Cierre temporal:** ¿ha terminado el día alimentario (corte de las 04:00)?

Política B, aprobada el 2026-12-10 (§7, decisión 2): la misma puerta que usa el
gasto medido (`routers/targets._dias_medibles`), para que el balance y el gasto
medido digan lo mismo del mismo día:

1. Una semana que contestaste «No» en la revisión no es exhaustiva nunca.
2. Plan con todo dicho (planificadas > 0, dichas == planificadas, ningún «no sé»)
   → exhaustivo, `"declared"`, tenga las comidas que tenga.
3. Si no, ≥ `COMIDAS_MINIMAS` comidas apuntadas → exhaustivo,
   `"inferred_from_meals"`. Vale también para un plan **a medio decir** (alguna
   comida sin decir, ningún «no sé»): igual que `_dias_medibles`, el plan es una
   puerta más y nunca quita días que las tres comidas ya daban.
4. **Un «no sé» del plan es un hueco declarado**, y ninguna cantidad de comidas lo
   tapa: no exhaustivo (§3, fixture `cuatro_con_hueco`). `_dias_medibles` hace
   lo mismo desde el 2026-12-10 (#447).

Además, un día sin ninguna entrada no cierra: como en `_dias_medibles`, no hay
suma que cerrar.

Es **puro**: recibe lo ya leído de la base y no importa nada de `routers/`.
Leerlo es trabajo de quien lo llama (#449).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.targets import COMIDAS_MINIMAS

Completeness = Literal["declared", "inferred_from_meals", "unknown"]


@dataclass(frozen=True)
class IntakeCompleteness:
    """Las tres respuestas por separado, y lo que sale de juntarlas.

    `reasons` explica por qué `closed_for_balance` es falso (vacío si es cierto),
    en un orden estable: `day_open`, `intake_has_unknown_kcal`, `no_entries`,
    `week_answered_no`, `plan_meal_unknown`, `too_few_meals`.
    """

    integrity: bool
    exhaustive: bool
    finished: bool
    completeness: Completeness
    closed_for_balance: bool
    reasons: tuple[str, ...]


def intake_completeness(
    *,
    meals_logged: int,
    plan_meals: int,
    plan_said: int,
    plan_unknown: int,
    week_answered_no: bool,
    unknown_kcal: int,
    day_finished: bool,
    has_entries: bool | None = None,
) -> IntakeCompleteness:
    """Un día alimentario, ya leído.

    - `meals_logged`: comidas distintas (`meal_slot`) con alguna entrada.
    - `plan_meals`, `plan_said`, `plan_unknown`: comidas del plan ese día, de
      cuántas has dicho algo y de cuántas dijiste «no sé» (`_plan_dicho`).
    - `week_answered_no`: el día cae en una semana contestada «No».
    - `unknown_kcal`: entradas con kcal desconocidas (`unknown.kcal`).
    - `day_finished`: el día alimentario ya terminó.
    - `has_entries`: si el día tiene alguna entrada. Una entrada sin comida
      (`meal_slot` nulo) es una entrada aunque no sume a `meals_logged`; sin
      decirlo, se deduce de `meals_logged`.
    """
    _check(meals_logged, plan_meals, plan_said, plan_unknown, unknown_kcal)
    if has_entries is None:
        has_entries = meals_logged > 0

    integrity = unknown_kcal == 0
    completeness = _completeness(
        meals_logged=meals_logged,
        plan_meals=plan_meals,
        plan_said=plan_said,
        plan_unknown=plan_unknown,
        week_answered_no=week_answered_no,
    )
    exhaustive = completeness != "unknown"
    reasons = _reasons(
        day_finished=day_finished,
        integrity=integrity,
        has_entries=has_entries,
        week_answered_no=week_answered_no,
        plan_unknown=plan_unknown,
        exhaustive=exhaustive,
    )

    return IntakeCompleteness(
        integrity=integrity,
        exhaustive=exhaustive,
        finished=day_finished,
        completeness=completeness,
        closed_for_balance=not reasons,
        reasons=reasons,
    )


def _check(meals_logged: int, plan_meals: int, plan_said: int, plan_unknown: int, unknown_kcal: int) -> None:
    if min(meals_logged, plan_meals, plan_said, plan_unknown, unknown_kcal) < 0:
        raise ValueError("los recuentos no pueden ser negativos")
    if plan_said > plan_meals:
        raise ValueError("no puede haber más comidas dichas que planificadas")
    if plan_unknown > plan_said:
        raise ValueError("un «no sé» es una comida dicha: no puede haber más que dichas")


def _completeness(
    *, meals_logged: int, plan_meals: int, plan_said: int, plan_unknown: int, week_answered_no: bool
) -> Completeness:
    """Política B: semana «No» o un «no sé» → desconocida; plan todo dicho →
    declarada; si no, ≥ `COMIDAS_MINIMAS` comidas → inferida."""
    if week_answered_no or plan_unknown > 0:
        return "unknown"
    if plan_meals > 0 and plan_said == plan_meals:
        return "declared"
    if meals_logged >= COMIDAS_MINIMAS:
        return "inferred_from_meals"
    return "unknown"


def _reasons(
    *,
    day_finished: bool,
    integrity: bool,
    has_entries: bool,
    week_answered_no: bool,
    plan_unknown: int,
    exhaustive: bool,
) -> tuple[str, ...]:
    """Por qué no cierra, en el orden estable de `IntakeCompleteness.reasons`."""
    reasons: list[str] = []
    if not day_finished:
        reasons.append("day_open")
    if not integrity:
        reasons.append("intake_has_unknown_kcal")
    if not has_entries:
        reasons.append("no_entries")
    if week_answered_no:
        reasons.append("week_answered_no")
    elif plan_unknown > 0:
        reasons.append("plan_meal_unknown")
    elif not exhaustive and has_entries:
        reasons.append("too_few_meals")
    return tuple(reasons)
