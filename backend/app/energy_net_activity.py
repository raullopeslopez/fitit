"""Interfaz de #462 publicada por E3.0."""
from .energy_projection_contract import NetActivity
from .energy_read import DayEnergy


def net_activity(day: DayEnergy) -> NetActivity:
    raise NotImplementedError("#462")
