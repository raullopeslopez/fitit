"""Fixtures sintéticos de energía (`docs/energia-v2.md` §6).

Datos **inventados** de punta a punta: usuario de prueba de 80 kg, días, comidas,
objetivos y gastos que no salen de nadie. Sirven para la suite; **nunca** para
producción ni para sembrar datos reales.

Son datos planos, sin base de datos: cada fixture del escenario trae los argumentos
de `app.energy_scenario.scenario` (`kwargs`) y lo que el contrato dice que debe dar
(`espera`). `None` es «desconocido», nunca cero (regla `NULL` no es `0`).

Este archivo nace con #445 (escenario). Los demás tracks de la épica #443 añaden
aquí sus fixtures por PR, sin reescribir lo ajeno.
"""

from __future__ import annotations

PESO_KG = 80

# --- #445: escenario condicional ------------------------------------------------

# Día abierto, 1823 kcal en 2 comidas, objetivo 2569, gasto medio medido 2910 y
# actividad parcial 190–450 (que el escenario no toca).
ANTES_DE_CENAR = {
    "kwargs": {
        "intake_kcal": 1823.0,
        "unknown_kcal": 0,
        "has_entries": True,
        "target_kcal": 2569.0,
        "reference_kcal": 2910.0,
        "reference_source": "measured",
        "reference_limitations": [],
        "day_open": True,
    },
    "comidas": 2,
    "active_kcal": (190, 450),
    "espera": {"kcal": -1090, "target_remaining_kcal": 746, "unknown_reasons": []},
}

# Día abierto sin ninguna entrada: no es «0 comido».
SIN_ENTRADAS = {
    "kwargs": {**ANTES_DE_CENAR["kwargs"], "intake_kcal": None, "has_entries": False},
    "comidas": 0,
    "espera": {"kcal": None, "unknown_reasons": ["no_entries"]},
}

# Las 1823 kcal de antes de cenar más una entrada sin kcal.
KCAL_DESCONOCIDA = {
    "kwargs": {**ANTES_DE_CENAR["kwargs"], "unknown_kcal": 1},
    "comidas": 2,
    "espera": {"kcal": None, "unknown_reasons": ["intake_has_unknown_kcal"]},
}

# Como antes de cenar, sin objetivo: el escenario sigue saliendo.
SIN_OBJETIVO = {
    "kwargs": {**ANTES_DE_CENAR["kwargs"], "target_kcal": None},
    "comidas": 2,
    "espera": {"kcal": -1090, "target_remaining_kcal": None, "unknown_reasons": []},
}

# Sin pesadas ni perfil: no hay gasto medio, ni medido ni de fórmula.
SIN_REFERENCIA = {
    "kwargs": {**ANTES_DE_CENAR["kwargs"], "reference_kcal": None, "reference_source": None},
    "comidas": 2,
    "espera": {"kcal": None, "unknown_reasons": ["reference_unknown"]},
}

ESCENARIO = {
    "antes_de_cenar": ANTES_DE_CENAR,
    "sin_entradas": SIN_ENTRADAS,
    "kcal_desconocida": KCAL_DESCONOCIDA,
    "sin_objetivo": SIN_OBJETIVO,
    "sin_referencia": SIN_REFERENCIA,
}
