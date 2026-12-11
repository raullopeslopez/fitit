"""Actividad civil ya conciliada por energy/2 para projection/1."""
from .energy_projection_contract import NetActivity
from .energy_read import DayEnergy


def net_activity(day: DayEnergy) -> NetActivity:
    # energy/2 deja (0, 0) como suelo incluso cuando no pudo valorar ningún dato.
    has_estimated_activity = day.steps_kcal is not None or any(
        session.kcal is not None for session in day.sessions
    )
    return NetActivity(
        steps=day.steps,
        steps_kcal=day.steps_kcal,
        sessions=len(day.sessions),
        net_kcal=day.active_kcal if has_estimated_activity else None,
        coverage=day.coverage,
        gaps=day.gaps,
        assumptions=day.assumptions,
    )
