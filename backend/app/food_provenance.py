"""De dónde salen las cifras de un alimento, y el historial de sus cambios (#412).

El contrato está en `docs/trazabilidad-catalogo.md`. Aquí viven las dos mitades
que comparten la app y el chat, para que REST y MCP contesten lo mismo:

- `provenance_of(food)`: lo que se sabe de las cifras —de qué fuente, con qué
  referencia, por 100 g o por 100 ml, si alguien las revisó y cuándo, y si son
  oficiales—, leído de las columnas que ya había (`source`, `source_ref`,
  `source_kind`, `source_note`, `needs_review`) y de las de #412
  (`nutrient_basis`, `verified_at`, `verified_by`). Pura: no toca la base.
- `record_change(...)`: la línea del historial (`food_changes`) que deja cada
  alta, corrección o confirmación. La llaman sólo `add_food`, `fix_food` y
  «Confirmar»: las mismas puertas de siempre.

**Oficial** es sólo una tabla de composición publicada por un organismo, con
su código: CIQUAL (ANSES). Open Food Facts lo rellena cualquiera; la etiqueta,
la web de la marca o del súper, lo que tecleas y lo que trae un chat son
fuentes, no referencias oficiales, y nunca se dicen como tales.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from .models import Food, FoodChange

# Qué clase de fuente es `source_kind`, dicho como origen.
_ORIGIN_OF_KIND = {
    "off": "open_food_facts",
    "label": "label",
    "brand": "brand",
    "supermarket": "supermarket",
}

# Las tablas de composición publicadas por un organismo: lo único oficial.
OFFICIAL_SOURCES = frozenset({"ciqual"})


@dataclass(frozen=True)
class Provenance:
    """Lo que se sabe de las cifras por 100 de un alimento. `None`: no se sabe.

    - `origin`: 'ciqual' | 'open_food_facts' | 'label' | 'brand' |
      'supermarket' | 'user' (las tecleaste tú) | `None` (nadie lo dijo).
    - `reference`: lo que alguien puede ir a comprobar: «CIQUAL 20503», «Open
      Food Facts, EAN …», la URL o «etiqueta del envase».
    - `basis`: '100g' | '100ml'.
    - `review`: 'catalogue' (catálogo compartido: se lee, nadie aquí lo revisa),
      'provisional' (lo trajo un chat y nadie lo ha mirado), 'verified'
      (alguien lo dio por bueno, `verified_on`) o 'unverified' (no consta: las
      filas de antes de #412).
    - `verified_by`: 'user' (una persona) | 'barcode' (identificado por su
      código y leído de Open Food Facts sin que nadie lo mirara).
    - `official`: sólo CIQUAL.
    """

    origin: str | None
    reference: str | None
    basis: str | None
    review: str | None
    verified_on: date | None
    verified_by: str | None
    official: bool


def provenance_of(food: Food) -> Provenance:
    if food.user_id is None:
        return _catalogue(food)
    origin = _ORIGIN_OF_KIND.get(food.source_kind or "")
    if origin is None and food.source == "manual":
        # Tecleado en la app, sin escáner ni etiqueta: la fuente eres tú.
        origin = "user"
    # Un chat lo dio de alta y alguien tecleó encima las cifras: quedan tuyas.
    # El chat siempre dice la clase de su fuente, así que un alimento de chat
    # sin ella es que se olvidó al teclear encima (`fix_food`), o uno de antes
    # de `source_kind`. Si una persona lo verificó, las cifras son su palabra:
    # la nota se conserva (decidido el 2026-12-08) pero no las firma.
    typed_over = (
        origin is None
        and food.source == "chat"
        and (not food.source_note or food.verified_by == "user")
    )
    if typed_over:
        origin = "user"
    reference = None if typed_over else food.source_note
    if reference is None and food.source_kind == "off" and food.barcode:
        # Escaneado en la app: el formulario venía de OFF por ese código.
        reference = f"Open Food Facts, EAN {food.barcode}"
    if food.needs_review:
        review = "provisional"
    elif food.verified_at is not None:
        review = "verified"
    else:
        review = "unverified"
    verified = review == "verified"
    return Provenance(
        origin=origin,
        reference=reference,
        basis=food.nutrient_basis,
        review=review,
        verified_on=_day(food.verified_at) if verified else None,
        verified_by=food.verified_by if verified else None,
        official=False,
    )


def _catalogue(food: Food) -> Provenance:
    """Una fila del catálogo compartido: su referencia es su clave de import."""
    if food.source == "ciqual":
        origin, reference = "ciqual", _ref("CIQUAL", food.source_ref)
        # La tabla CIQUAL es siempre por 100 g de parte comestible.
        basis = food.nutrient_basis or "100g"
    elif food.source == "off":
        origin, reference = "open_food_facts", _ref("Open Food Facts, EAN", food.source_ref)
        basis = food.nutrient_basis
    else:
        origin, reference, basis = food.source or None, food.source_ref, food.nutrient_basis
    return Provenance(
        origin=origin,
        reference=reference,
        basis=basis,
        review="catalogue",
        verified_on=None,
        verified_by=None,
        official=food.source in OFFICIAL_SOURCES,
    )


def proposal(code: str, per: str | None) -> Provenance:
    """La de una ficha de Open Food Facts que todavía no es un alimento."""
    return Provenance(
        origin="open_food_facts",
        reference=f"Open Food Facts, EAN {code}",
        basis=per,
        review=None,
        verified_on=None,
        verified_by=None,
        official=False,
    )


def _ref(prefix: str, ref: str | None) -> str | None:
    return f"{prefix} {ref}" if ref else None


def _day(moment: datetime | None) -> date | None:
    if moment is None:
        return None
    # SQLite devuelve los momentos sin zona; todos los de aquí son UTC.
    return (moment if moment.tzinfo else moment.replace(tzinfo=UTC)).astimezone(UTC).date()


def verify(food: Food, by: str) -> None:
    """Dar las cifras por buenas ahora: tú ('user') o su código ('barcode')."""
    food.verified_at = datetime.now(UTC)
    food.verified_by = by


# --- El historial ------------------------------------------------------------------

# Lo que se apunta de un alimento al cambiarlo: su identidad, sus cifras y de
# dónde salen. Las raciones no: tienen su propia puerta (`app/my_measures.py`).
TRACKED = (
    "name",
    "brand",
    "barcode",
    "manufacturer",
    "retailer",
    "variant",
    "state",
    "kcal_100g",
    "protein_100g",
    "fat_100g",
    "carbs_100g",
    "fiber_100g",
    "nutrient_basis",
    "refuse_pct",
    "kcal_basis",
    "package_grams",
    "package_basis",
    "packages",
    "source_note",
    "source_kind",
    "needs_review",
)


# Lo que se apunta de cada formato (#417): todo menos su `id`, que una corrección
# desde la app renumera sin cambiar nada.
PACKAGE_FIELDS = (
    "label",
    "net_quantity",
    "net_unit",
    "drained_grams",
    "units",
    "unit_grams",
    "source",
    "confirmed",
    "reference",
)


def _value(food: Food, key: str):
    if key == "packages":
        return [{f: getattr(p, f) for f in PACKAGE_FIELDS} for p in food.packages]
    return getattr(food, key)


def snapshot(food: Food | None) -> dict:
    """Los campos de `TRACKED` como están ahora (todos `None` si aún no existe)."""
    return {k: (_value(food, k) if food is not None else None) for k in TRACKED}


def diff(before: dict, after: dict) -> dict:
    return {k: [before[k], after[k]] for k in TRACKED if before[k] != after[k]}


def record_change(
    session: AsyncSession,
    food: Food,
    user_id: int,
    action: str,
    before: dict,
    *,
    mcp_operation_id: int | None = None,
    redone_entries: int | None = None,
) -> FoodChange | None:
    """Deja en `food_changes` lo que cambió. Sin commit: lo hace quien llama.

    Una corrección que no cambia nada no deja línea: guardar la hoja sin tocarla
    no es un cambio. Dar de alta y confirmar siempre la dejan.
    """
    changes = diff(before, snapshot(food))
    if not changes and action == "correct":
        return None
    change = FoodChange(
        food_id=food.id,
        user_id=user_id,
        action=action,
        channel="chat" if mcp_operation_id is not None else "app",
        mcp_operation_id=mcp_operation_id,
        changes=json.dumps(changes, ensure_ascii=False),
        source_note=food.source_note,
        source_kind=food.source_kind,
        redone_entries=redone_entries,
        created_at=datetime.now(UTC),
    )
    session.add(change)
    return change
