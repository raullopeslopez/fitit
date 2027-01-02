"""Row → response shapes for the food endpoints.

Its own module so `foods.py` and `food_log.py` can both use it without one
importing the other (the diary needs to describe a food; the catalogue never
needs to know about the diary).
"""

from collections.abc import Collection
from dataclasses import asdict
from datetime import UTC

from .models import Food, LogEntry, visible_portions
from .food_groups import familia
from .food_provenance import Provenance, provenance_of
from .nutrition import kcal_disagreement
from .packages import formats_of
from .product_identity import identity_of
from .refuse import hueso_de
from .schemas import (
    FoodOut,
    KcalMismatch,
    LogEntryOut,
    NutrientProvenance,
    PackageOut,
    PortionOut,
    ProductIdentity,
)


def to_food_out(food: Food, user_id: int, favorites: Collection[int] = ()) -> FoodOut:
    """`favorites`: tus alimentos favoritos (`app/favorites.py`). El chat no los
    enseña y no los pasa."""
    hueso = hueso_de(food)
    return FoodOut(
        id=food.id,
        name=food.name,
        brand=food.brand,
        source=food.source,
        carb_convention=food.carb_convention,
        kcal_100g=food.kcal_100g,
        kcal_estimated=food.kcal_estimated,
        protein_100g=food.protein_100g,
        fat_100g=food.fat_100g,
        carbs_100g=food.carbs_100g,
        fiber_100g=food.fiber_100g,
        familia=familia(food.subgroup_code),
        barcode=food.barcode,
        portions=[PortionOut.model_validate(p) for p in visible_portions(food, user_id)],
        package_grams=food.package_grams,
        packages=packages_out(food),
        package_basis=food.package_basis,
        is_mine=food.user_id == user_id,
        favorite=food.id in favorites,
        refuse_pct=hueso.refuse_pct if hueso else None,
        refuse_source=hueso.origen if hueso else None,
        kcal_basis=hueso.basis if hueso else None,
        needs_review=food.needs_review,
        source_note=food.source_note,
        source_kind=food.source_kind,
        identity=identity_out(food),
        provenance=provenance_out(food),
        mismatch=mismatch_of(food),
    )


def provenance_out(food_or_provenance: Food | Provenance) -> NutrientProvenance:
    """De dónde salen las cifras (`food_provenance.provenance_of`), como la ven
    la app y el chat: la misma para los dos."""
    prov = (
        food_or_provenance
        if isinstance(food_or_provenance, Provenance)
        else provenance_of(food_or_provenance)
    )
    return NutrientProvenance(**asdict(prov))


def mismatch_of(food: Food) -> KcalMismatch | None:
    off_by = kcal_disagreement(
        food.kcal_100g, food.protein_100g, food.fat_100g, food.carbs_100g, food.fiber_100g
    )
    return KcalMismatch(declared=off_by[0], computed=off_by[1]) if off_by else None
def packages_out(food: Food) -> list[PackageOut]:
    """Los formatos (`packages.formats_of`), como los ven la app y el chat."""
    return [PackageOut(**asdict(f)) for f in formats_of(food)]


def identity_out(food: Food) -> ProductIdentity:
    """La ficha de identidad (`product_identity.identity_of`) como la ven la app
    y el chat: la misma para los dos."""
    return ProductIdentity(**asdict(identity_of(food)))


def to_entry_out(entry: LogEntry) -> LogEntryOut:
    return LogEntryOut(
        id=entry.id,
        # SQLite hands moments back naive; every one stored here is UTC. Without
        # the stamp the browser reads it as local time and a supper drifts by
        # the offset (same convention as app/session_length.py).
        logged_at=entry.logged_at
        if entry.logged_at.tzinfo
        else entry.logged_at.replace(tzinfo=UTC),
        log_date=entry.log_date,
        meal_slot=entry.meal_slot,
        food_id=entry.food_id,
        food_name=entry.food_name_snapshot,
        grams=entry.grams,
        kcal=entry.kcal,
        protein=entry.protein,
        fat=entry.fat,
        carbs=entry.carbs,
        fiber=entry.fiber,
        edible_grams=entry.edible_grams,
        entry_source=entry.entry_source,
        measure=entry.measure,
        measure_count=entry.measure_count,
        measure_size=entry.measure_size,
        quantity_source=entry.quantity_source,
        quantity_estimated=entry.quantity_estimated,
        weight_basis=entry.weight_basis,
        volume_ml=entry.volume_ml,
        dish_id=entry.dish_id,
        group_id=entry.group_id,
        group_name=entry.group_name,
        group_servings=entry.group_servings,
    )
