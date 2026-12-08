"""De dónde sale una cantidad, y si es una estimación (#411, docs/cantidades.md).

La incertidumbre de la **cantidad** no es la de los **nutrientes**: «≈300 g de
lentejas» es una cantidad que nadie midió de un alimento cuyas cifras sí se
conocen; un alimento sin kcal es lo contrario. Nada de aquí toca los nutrientes
(siguen `NULL` cuando nadie los midió) ni hace aritmética nutricional: eso vive
en `nutrition.py`.

Tres estados, nunca dos: `True` es una estimación, `False` una cantidad cierta
(pesada o dicha, o una equivalencia confirmada) y `None` es que **no se sabe**
(filas de antes de #411, raciones sin origen). Lo desconocido no se convierte en
certeza: ni al migrar ni al reutilizarlo.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import LogEntry, Portion

# --- `log_entries.quantity_source` -------------------------------------------------
# La cantidad la pesaste o la dijiste tú (gramos dichos, o tecleados en la app).
DECLARED = "declared"
# La estimó un modelo o el chat sin que nadie la dijera.
ESTIMATED = "estimated"
# Salió de una equivalencia: una ración («plato», «unidad»), tuya o del
# alimento. Si es cierta o no lo dice la ración (`portion_estimated`).
PORTION = "portion"
# Una medida de cocina de tamaño estándar (cucharada, vaso: `nutrition.MEDIDAS`).
STANDARD = "standard"
# Tu cantidad de siempre (la moda de lo que apuntas): hereda si era estimación.
USUAL = "usual"
# Un formato comercial («medio bote», «una lata»): `app/packages.py` (#413).
PACKAGE = "package"

ENTRY_SOURCES = frozenset({DECLARED, ESTIMATED, PORTION, STANDARD, USUAL, PACKAGE})

# --- `portions.provenance` ---------------------------------------------------------
# Quién puso el peso de una ración: tú (`declared`), el chat (`estimated`) o el
# envase (`package`, #413). `NULL`: nadie lo apuntó (las de antes de #411 y las
# del alimento). `portions.confirmed` dice si la confirmaste o recalibraste.
PORTION_PROVENANCES = frozenset({DECLARED, ESTIMATED, PACKAGE})


@dataclass(frozen=True)
class Quantity:
    """De dónde sale la cantidad de una línea y si es una estimación."""

    source: str | None
    estimated: bool | None

    def said_estimated(self, estimated: bool) -> Quantity:
        """El chat dice que la cifra (gramos, piezas o cuántas medidas) la estimó él.
        Unos gramos estimados ya no son dichos; una ración contada a ojo sigue
        saliendo de la ración, pero es estimación."""
        if not estimated:
            return self
        return Quantity(ESTIMATED if self.source in (DECLARED, None) else self.source, True)


def portion_estimated(portion: Portion) -> bool | None:
    """Si el peso de esta ración es una estimación: sí hasta que la confirmas."""
    if portion.confirmed:
        return False
    if portion.provenance == ESTIMATED:
        return True
    if portion.provenance in (DECLARED, PACKAGE):
        return False
    return None


def from_portion(portion: Portion) -> Quantity:
    return Quantity(PORTION, portion_estimated(portion))


def mark_portion_estimated(portion: Portion) -> None:
    """Una medida que estimó el chat (`measure_grams`): estimación hasta que la confirmes."""
    portion.provenance = ESTIMATED
    portion.confirmed = False


def mark_portion_declared(portion: Portion) -> None:
    """Un peso que dijiste o pesaste tú: cierto desde ya."""
    portion.provenance = DECLARED
    portion.confirmed = True


def mark_portion_confirmed(portion: Portion) -> None:
    """Confirmación o recalibración explícita de una medida tuya (contrato con #410).

    Conserva de dónde salió (`provenance`: el chat la estimó) y la da por buena:
    lo que se apunte con ella desde aquí deja de ser estimación. Lo ya apuntado
    no cambia (`log_entries` congela). Sólo se llama ante un acto explícito del
    usuario; reutilizarla no es confirmarla."""
    portion.confirmed = True


def stamp(entry: LogEntry, quantity: Quantity) -> None:
    """Escribe en la entrada de dónde salió su cantidad. Una estimación va además
    como `entry_source = 'estimated'`, la marca que la app y el MCP ya leen
    («~300 g · estimado», `estimated: true`)."""
    entry.quantity_source = quantity.source
    entry.quantity_estimated = quantity.estimated
    if quantity.estimated:
        entry.entry_source = ESTIMATED


def is_estimated(entry: LogEntry) -> bool:
    """El `estimated` de siempre de las respuestas (REST y MCP), sin cambiar su sentido."""
    return entry.entry_source == ESTIMATED
