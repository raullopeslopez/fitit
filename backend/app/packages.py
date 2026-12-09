"""Formatos comerciales: «medio bote», «una lata», «un yogur del pack» (#413).

Un **formato** es cómo se vende un producto (`food_packages`): su contenido neto
en masa o en volumen, el peso escurrido si lo dice la etiqueta, cuántas unidades
trae, de dónde salió el dato (el vocabulario de `foods.source_kind`: `off`,
`label`, `brand`, `supermarket`) y si lo confirmaste. Es del **alimento**, no
tuyo: tus medidas de casa siguen en `portions` (`app/my_measures.py`).

Este módulo es la única regla para pasar una fracción de envase a gramos, la
use el chat al anunciar (`preview_food`) o al apuntar (`log_food`): el mismo
cálculo para los dos, así que lo anunciado es lo apuntado. No escribe nada ni
toca nutrientes: los gramos que salen de aquí se pesan en `nutrition.py`.

Las reglas (docs/formatos-comerciales.md):

- **Nunca se mezcla neto y escurrido.** Las cifras por 100 g de un alimento son
  de una cosa (`foods.package_basis`): del contenido tal cual (`net`) o del
  producto escurrido (`drained`). Medio bote usa el peso que corresponde a esa
  base. Si la etiqueta da escurrido y nadie dijo la base, no se elige: pendiente.
- **Un volumen no se pasa a gramos.** Haría falta una densidad que nadie dio.
- **Formatos que pesan distinto, o ninguno, son una pregunta**, no una
  suposición: la línea vuelve pendiente con los formatos para elegir.
- **Cierto sólo si alguien lo respalda**: un formato con fuente o confirmado da
  una cantidad cierta; sin ninguna de las dos, «no se sabe» (`None`), nunca
  «cierta» (docs/cantidades.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .naming import fold_exercise_name
from .quantity import PACKAGE, Quantity

# --- A qué se refieren las cifras por 100 g (`foods.package_basis`) -----------------
NET = "net"
DRAINED = "drained"
BASES = frozenset({NET, DRAINED})

# --- Masa o volumen del contenido neto (`food_packages.net_unit`) -------------------
MASS = "g"
VOLUME = "ml"

# --- De dónde salió el formato: el vocabulario de `foods.source_kind` ---------------
SOURCES = frozenset({"off", "label", "brand", "supermarket"})

# --- Por qué una línea queda pendiente ------------------------------------------------
NO_FORMAT = "no_format"  # el alimento no tiene ningún formato conocido
UNKNOWN_FORMAT = "unknown_format"  # el formato pedido no es de este alimento
FORMATS_DIFFER = "formats_differ"  # varios formatos que pesan distinto
UNKNOWN_BASIS = "unknown_basis"  # hay escurrido y nadie dijo a qué van las cifras
NO_DRAINED = "no_drained_weight"  # cifras por escurrido, sin peso escurrido
VOLUME_ONLY = "volume"  # el envase se mide en ml
UNKNOWN_NET = "unknown_net"  # no se sabe el contenido neto (o si es masa)
UNITS_DIFFER = "units_differ"  # varios packs con unidades de distinto peso

# Las palabras con que se nombra un envase. Plegadas, en singular y plural.
_WORDS = (
    "envase",
    "bote",
    "lata",
    "paquete",
    "tarro",
    "frasco",
    "brik",
    "brick",
    "botella",
    "botellin",
    "tarrina",
    "bolsa",
    "caja",
    "pack",
    "sobre",
    "bandeja",
    "terrina",
)
PACKAGE_WORDS = frozenset({w for word in _WORDS for w in (word, word + "s", word + "es")})


def is_package_word(label: str) -> bool:
    """`label` nombra un envase («medio bote», «una lata»), no una medida de casa."""
    return fold_exercise_name(label) in PACKAGE_WORDS


@dataclass(frozen=True)
class Format:
    """Un formato tal como lo leen las reglas. `id` es `None` para el envase de
    antes de #413 (`foods.package_grams` sin filas de formato)."""

    id: int | None
    label: str | None
    net_quantity: float | None
    net_unit: str | None
    drained_grams: float | None
    units: int | None
    source: str | None
    confirmed: bool | None
    unit_grams: float | None = None
    reference: str | None = None

    @property
    def estimated(self) -> bool | None:
        """`False` si alguien lo respalda (fuente o confirmación); si no, no se sabe."""
        if self.confirmed or self.source is not None:
            return False
        return None


@dataclass(frozen=True)
class Option:
    """Un formato entre los que elegir, con lo que pesaría un envase entero según
    la base del alimento (`None` y `reason` si no se puede decir)."""

    format: Format
    grams_per_package: float | None
    reason: str | None

    @property
    def id(self) -> int | None:
        return self.format.id


@dataclass(frozen=True)
class Resolved:
    """La fracción ya en gramos, y de qué formato salió."""

    grams: float
    format: Format
    count: float | None  # cuántos envases (0,5 = medio); por unidades sin recuento, no se sabe
    grams_per_package: float | None
    basis: str  # 'net' | 'drained': qué peso se usó
    quantity: Quantity
    by_units: bool = False
    # Por unidades: lo que pesa una, y si la declaró la etiqueta (#417) o es el
    # medio del envase entre sus unidades.
    unit_grams: float | None = None
    unit_grams_declared: bool | None = None


@dataclass(frozen=True)
class Pending:
    """No hay un peso que se pueda dar sin suponer: `reason` y los formatos."""

    reason: str
    options: list[Option] = field(default_factory=list)


def formats_of(food: Any) -> list[Format]:
    """Los formatos de un alimento: sus filas de `food_packages` por orden de alta,
    o, si no tiene, el envase de antes de #413 (`package_grams`).

    Ese envase de antes es masa si el alimento es tuyo (el alta sólo acepta
    gramos); en el catálogo, el import cuenta un ml como un g, así que su unidad
    no se sabe. En los dos, nadie dijo de dónde salió."""
    rows = sorted(food.packages or [], key=lambda p: (p.id is None, p.id or 0))
    if rows:
        return [
            Format(
                id=p.id,
                label=p.label,
                net_quantity=p.net_quantity,
                net_unit=p.net_unit,
                drained_grams=p.drained_grams,
                units=p.units,
                source=p.source,
                confirmed=p.confirmed,
                unit_grams=p.unit_grams,
                reference=p.reference,
            )
            for p in rows
        ]
    if food.package_grams is None:
        return []
    return [
        Format(
            id=None,
            label=None,
            net_quantity=food.package_grams,
            net_unit=MASS if food.user_id is not None else None,
            drained_grams=None,
            units=None,
            source=None,
            confirmed=None,
        )
    ]


def package_weight(fmt: Format, basis: str | None) -> tuple[float | None, str | None, str | None]:
    """Lo que pesa un envase entero para una base de nutrientes: `(gramos, base
    usada, None)` o `(None, None, motivo)`. Aquí vive «nunca mezclar»."""
    if basis == DRAINED:
        if fmt.drained_grams is None:
            return None, None, NO_DRAINED
        return fmt.drained_grams, DRAINED, None
    if basis is None and fmt.drained_grams is not None:
        # Dos pesos y ninguna base: cualquiera de los dos puede ser el bueno.
        return None, None, UNKNOWN_BASIS
    if fmt.net_quantity is None or fmt.net_unit is None:
        return None, None, UNKNOWN_NET
    if fmt.net_unit == VOLUME:
        return None, None, VOLUME_ONLY
    return fmt.net_quantity, NET, None


def _option(fmt: Format, basis: str | None) -> Option:
    grams, _, reason = package_weight(fmt, basis)
    return Option(format=fmt, grams_per_package=grams, reason=reason)


def resolve(food: Any, count: float, package_id: int | None = None) -> Resolved | Pending:
    """`count` envases de `food` («medio» es 0,5) en gramos, o por qué no."""
    formats = formats_of(food)
    basis = food.package_basis
    options = [_option(f, basis) for f in formats]
    if not formats:
        return Pending(NO_FORMAT)
    if package_id is not None:
        chosen = [o for o in options if o.id == package_id]
        if not chosen:
            return Pending(UNKNOWN_FORMAT, options)
        option = chosen[0]
    elif len(options) > 1:
        weights = {o.grams_per_package for o in options}
        if None in weights or len(weights) > 1:
            return Pending(FORMATS_DIFFER, options)
        option = options[0]
    else:
        option = options[0]
    grams, used, reason = package_weight(option.format, basis)
    if reason is not None:
        return Pending(reason, [option])
    return Resolved(
        grams=round(grams * count, 2),
        format=option.format,
        count=count,
        grams_per_package=grams,
        basis=used,
        quantity=Quantity(PACKAGE, option.format.estimated),
    )


def declared_unit_applies(fmt: Format, basis: str | None) -> bool:
    """El peso declarado de una unidad es del producto tal cual se vende: vale si
    las cifras van por neto, o si nadie lo dijo y no hay escurrido con que dudar."""
    return fmt.unit_grams is not None and (
        basis == NET or (basis is None and fmt.drained_grams is None)
    )


def _unit_weight(fmt: Format, basis: str | None):
    """`(gramos de una unidad, declarado, base, gramos del envase, motivo)`."""
    grams, used, reason = package_weight(fmt, basis)
    if declared_unit_applies(fmt, basis):
        return fmt.unit_grams, True, NET, grams, None
    if reason is not None:
        return None, None, None, None, reason
    return grams / fmt.units, False, used, grams, None


def by_units(food: Any, pieces: float) -> Resolved | Pending | None:
    """`pieces` unidades de un pack («un yogur» de un pack de 4), o `None` si
    ningún formato dice cuántas trae ni cuánto pesa una. Una unidad pesa lo que
    declara la etiqueta (`unit_grams`, #417) o, si no lo declara, el envase entre
    sus unidades, con el mismo peso que usaría «un envase»."""
    basis = food.package_basis
    with_units = [f for f in formats_of(food) if f.units or f.unit_grams]
    if not with_units:
        return None
    each = []
    for fmt in with_units:
        unit, declared, used, package, reason = _unit_weight(fmt, basis)
        if reason is not None:
            return Pending(reason, [_option(f, basis) for f in with_units])
        each.append((fmt, unit, declared, used, package))
    if len({round(unit, 2) for _, unit, _, _, _ in each}) > 1:
        return Pending(UNITS_DIFFER, [_option(f, basis) for f in with_units])
    fmt, unit, declared, used, package = each[0]
    return Resolved(
        grams=round(unit * pieces, 2),
        format=fmt,
        count=round(pieces / fmt.units, 4) if fmt.units else None,
        grams_per_package=package,
        basis=used,
        quantity=Quantity(PACKAGE, fmt.estimated),
        by_units=True,
        unit_grams=round(unit, 2),
        unit_grams_declared=declared,
    )
