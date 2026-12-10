"""Escenario condicional: lo comido hasta ahora menos el gasto **habitual** (#445).

Contesta «si el día acabara ahora y gastaras lo de costumbre, ¿dónde estarías?».
No es un pronóstico del gasto de hoy, ni el balance real, ni suma la actividad de
hoy: sumarla al habitual contaría dos veces lo que el habitual ya contiene
(`docs/actividad.md` §3.4). Contrato en `docs/energia-v2.md` §2.

Función pura: no lee la base ni sabe de FastAPI. Sólo lee lo que le pasan y no
toca objetivo, `balance_kcal` ni `expenditure_kcal`.

- Signo igual que `balance_kcal`: positivo = por encima del gasto habitual.
- Desconocido, con causa, nunca cero: si falta algo, `kcal` es `None` y
  `unknown_reasons` dice por qué (las causas se juntan).

No importa `energy_balance` a propósito: es `energy_balance` quien importará este
módulo, y el redondeo vive aquí duplicado (`round10`) para no hacer un ciclo.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

SCENARIO_KIND = "intake_minus_habitual"
ASSUMPTIONS = ("intake_as_recorded", "habitual_expenditure", "activity_not_added")


def round10(value: float) -> int:
    """A 10 kcal, mitades a par: lo mismo que `energy_balance._round10`."""
    return int(round(value / 10.0)) * 10


class Scenario(BaseModel):
    kind: str = SCENARIO_KIND
    # Ingesta − referencia, a 10 kcal. None si falta algo (ver unknown_reasons).
    kcal: int | None
    # Lo registrado hasta ahora (= energy.intake_kcal). None sin entradas.
    intake_kcal: int | None
    # Gasto habitual, a 10 kcal (= mean_expenditure_kcal).
    reference_kcal: int | None
    reference_source: str | None
    reference_limitations: list[str]
    # Objetivo − ingesta, exacto. «Te quedan 746». None sin objetivo o sin ingesta fiable.
    target_remaining_kcal: int | None
    day_status: Literal["open", "closed"]
    assumptions: list[str]
    unknown_reasons: list[str]


def scenario(
    *,
    intake_kcal: float | None,
    unknown_kcal: int,
    has_entries: bool,
    target_kcal: float | None,
    reference_kcal: float | None,
    reference_source: str | None,
    reference_limitations: list[str],
    day_open: bool,
) -> Scenario:
    # Sin entradas no hay «0 comido»: la ingesta es desconocida aunque llegue un 0.
    intake = intake_kcal if has_entries else None

    reasons: list[str] = []
    if not has_entries:
        reasons.append("no_entries")
    elif intake is None or unknown_kcal:
        # Con entradas y sin suma: todas sin kcal.
        # No es un suelo usable: «al menos −1090» se lee como −1090.
        reasons.append("intake_has_unknown_kcal")
    if reference_kcal is None:
        reasons.append("reference_unknown")

    # Una sola vez, con las cifras sin redondear.
    kcal = None if reasons else round10(intake - reference_kcal)

    # La misma ingesta que no sirve para el escenario tampoco sirve para «te quedan»:
    # igual que target_difference_kcal en energy_balance.
    remaining = (
        None
        if intake is None or unknown_kcal or target_kcal is None
        else int(round(target_kcal - intake))
    )

    return Scenario(
        kcal=kcal,
        intake_kcal=None if intake is None else round(intake),
        reference_kcal=None if reference_kcal is None else round10(reference_kcal),
        reference_source=reference_source,
        reference_limitations=list(reference_limitations),
        target_remaining_kcal=remaining,
        day_status="open" if day_open else "closed",
        assumptions=list(ASSUMPTIONS),
        unknown_reasons=reasons,
    )
