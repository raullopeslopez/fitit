# Aliased so a model field named `date` doesn't shadow the `date` type.
from datetime import date as Date
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, computed_field, Field, field_validator, model_validator

from .activity_log import BlockOut
from .auth import BCRYPT_MAX_BYTES
from .shops import MAX_NAME, MAX_SHOPS
from .shops import clean as clean_shops

# Weights are kilos and distances kilometres, everywhere, with no alternative to
# name — so there are no unit types here any more. See DESIGN.md (2026-07-25).
# How an exercise is measured: strength (weight × reps) or cardio (duration + distance).
Kind = Literal["strength", "cardio"]


class ExerciseIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    muscle_group: str | None = Field(default=None, max_length=60)
    kind: Kind = "strength"


class ExerciseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    muscle_group: str | None = None
    kind: str = "strength"
    # A standing note about the lift itself, shown on the card every session.
    note: str | None = None
    # How many sets are already logged against this exercise. The muscle group
    # lives here, not on the set, so re-tagging re-buckets all of them at once —
    # the client needs the number to say so before it happens, and the card you
    # re-tag from doesn't hold the log to count it itself.
    set_count: int = 0


class ExercisePatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    # muscle_group None clears the override, reverting to the auto-classifier.
    muscle_group: str | None = Field(default=None, max_length=60)
    # A new display name. Renaming is in place, so past sets follow (they
    # reference the exercise by id). Omitted leaves the name untouched.
    name: str | None = Field(default=None, min_length=1, max_length=120)
    # The standing note. Omitted leaves it untouched; null (or an empty string,
    # which is what clearing the input actually sends) erases it.
    note: str | None = Field(default=None, max_length=200)


class ExerciseMerge(BaseModel):
    """Fold this exercise into another one: its sets move, then it is deleted.

    The way out of a name typed wrong mid-session ("Fondo" beside "Fondos"),
    which renaming can't fix — the target name is already taken, which is the
    whole point.
    """

    into_id: int


class NameClash(BaseModel):
    """The exercise already holding the name a rename asked for.

    Everything the client needs to name the collision and price the way out of
    it, without going back to the server or rescanning a list that may not even
    contain the row. `set_count` counts the same thing `ExerciseOut.set_count`
    counts, so "moverías 137 series" is a number the user has already seen.
    `kind` is here because merging across kinds is itself refused — a client
    that knows both kinds up front can offer renaming instead of a merge the
    server is certain to reject.
    """

    id: int
    name: str  # as stored, not as typed
    kind: str
    set_count: int


class NameTaken(BaseModel):
    """The body of the 409 a rename gets when the name is already yours.

    `detail` used to be a bare string here. It is an object now, and `message`
    is that string: a client with no branch for this case can still show
    something, and one that has a branch reads `exercise` and offers the merge.
    """

    code: Literal["name_taken"] = "name_taken"
    message: str
    exercise: NameClash


class NameTakenError(BaseModel):
    """The envelope FastAPI wraps a raised detail in — declared so the 409 shows
    up in the schema as the shape it actually is."""

    detail: NameTaken


class SetIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    exercise_name: str = Field(min_length=1, max_length=120)
    # `kind` only matters when logging to a brand-new exercise; the router
    # resolves the effective kind and validates the metrics below against it.
    kind: Kind | None = None
    # Strength metrics (required for strength, absent for cardio).
    reps: int | None = Field(default=None, ge=1, le=1000)
    # Kilos, and optional even for strength: null is a set carrying no weight
    # (dominadas, fondos), which is not the same as a 0 someone typed.
    weight: float | None = Field(default=None, ge=0, le=1000)
    rpe: float | None = Field(default=None, ge=1, le=10)  # perceived exertion
    note: str | None = Field(default=None, max_length=280)
    # Cardio metrics (duration required for cardio, distance optional).
    duration_seconds: int | None = Field(default=None, ge=1, le=86400)
    distance: float | None = Field(default=None, ge=0, le=100000)  # kilometres
    # When the set was actually done, sent by the client. A set logged in a
    # basement sits in the outbox until the phone finds a network, so arrival
    # time answers a different question — and it is the one a session's length
    # gets measured from. Optional: an older client still logs sets, they just
    # stamp on arrival. Only honoured on create; correcting a set's reps has no
    # business moving it in time.
    # Spec: tests/features/set_moment.feature
    performed_at: datetime | None = None
    # False for a set written or dictated after the fact: `performed_at` is then
    # when it was told, not when it was done, and it does not time the session.
    # Only honoured on create. Spec: tests/features/log_afterwards.feature
    timed: bool = True
    # Stamped by the client when the set is logged, and resent unchanged on every
    # retry: a second arrival with the same id in the same workout is the same
    # set. Optional, like `performed_at`. Only honoured on create.
    # Spec: tests/features/log_set.feature
    client_id: str | None = Field(default=None, min_length=1, max_length=64)


class SetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    exercise_id: int
    exercise_name: str
    kind: str = "strength"
    # The exercise's group, carried on the set so the per-muscle views can read
    # everything they need from /days. Null when the name isn't recognizable.
    muscle_group: str | None = None
    # What the lift trains on the way past — a bench press's triceps and front
    # delt. Half a set each downstream; the primary above is never in here.
    # Spec: tests/features/secondary_muscles.feature
    secondary_groups: list[str] = []
    set_index: int
    reps: int | None = None
    weight: float | None = None  # kilos
    rpe: float | None = None
    note: str | None = None
    duration_seconds: int | None = None
    distance: float | None = None  # kilometres
    created_at: datetime | None = None
    # The id the phone stamped on the set when it queued it, handed back so the
    # phone can tell which of its queued sets this one is.
    # Spec: tests/features/log_set.feature
    client_id: str | None = None
    # Whether `created_at` is when it was done. False for one told afterwards.
    timed: bool = True


class WorkoutIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, max_length=80)
    date: Date | None = None  # the training day; defaults to today when omitted


class WorkoutPatch(BaseModel):
    """Only the fields sent are touched: moving the day leaves the name alone.

    Spec: tests/features/log_afterwards.feature
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, max_length=80)
    # Null puts it back to what its sets measure.
    duration_seconds: int | None = Field(default=None, ge=60, le=86400)
    # Null is ignored: a workout always belongs to a day.
    date: Date | None = None


class HeardOut(BaseModel):
    """A dictated session, as text. 'unreadable' | 'quota' | 'busy' when it couldn't."""

    transcript: str = ""
    refusal: str | None = None
    quota_scope: str | None = None


class WorkoutOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date: Date  # the day this workout belongs to
    name: str | None = None
    sets: list[SetOut] = []
    # How long the session took: what I said, or else derived from the sets' own
    # moments — the derived one is never stored, so correcting or deleting a set can't leave a stale total behind.
    # None when there is nothing honest to say: a single set has no span, and a
    # session typed in days later times the typing.
    # Spec: tests/features/session_length.feature
    duration_seconds: int | None = None
    # Whether that length is the one I said, and not the one measured.
    duration_stated: bool = False
    # Lo que el chat apuntó en resumen: sus tramos, tal cual los dijo (#526).
    blocks: list[BlockOut] = []


class DayOut(BaseModel):
    id: int
    date: Date
    workouts: list[WorkoutOut] = []


class HistoryPoint(BaseModel):
    date: Date
    one_rm: float


class BestMark(BaseModel):
    """The single best set for one exercise, and how far it moved the record.

    `delta_one_rm` is the gap to the previous best, so a mark set today reads
    differently from one that has stood for months. None means nothing to
    compare against: a first-ever mark, or a record nothing has since beaten.

    `weight` is kilos, like every weight in the app.
    Spec: tests/features/best_marks.feature
    """

    exercise_id: int
    exercise_name: str
    muscle_group: str | None = None
    reps: int
    weight: float
    one_rm: float
    delta_one_rm: float | None = None


class RepMark(BaseModel):
    """The most weight ever moved at one rep count. Kilos, like every weight here."""

    reps: int
    weight: float


class PreviousMarks(BaseModel):
    exercise_name: str
    found: bool = False
    sets: list[SetOut] = []
    best_one_rm: float | None = None  # best estimated 1RM (Epley) across all sets
    # The bar a set has to clear to be a record, one entry per rep count ever
    # done. Deliberately not a single number: a record is "more than I ever did
    # at these reps or more", and collapsing the history into one estimated 1RM
    # lets a heavy double stand in front of every rep record you might set.
    # Empty when the lift has no history — then the first set is a baseline,
    # not an achievement.
    best_by_reps: list[RepMark] = []
    # The day those sets were trained. Not derivable from `sets[*].created_at`:
    # that is when the row was written, and a session logged on another date
    # ("Otra fecha", or a set added the next morning) makes the two disagree.
    # The card prints "Última vez · hace 3 días" off this, so it has to be the
    # day I trained. None when the lift has no history.
    last_date: Date | None = None
    kind: str | None = None  # the exercise's kind, or None if it doesn't exist yet


class UsualSet(BaseModel):
    reps: int | None = None
    weight: float | None = None
    duration_seconds: int | None = None
    distance: float | None = None


class UsualExercise(BaseModel):
    """One of my exercises with what its line on the training screen needs.

    Spec: tests/features/usual_exercises.feature
    """

    id: int
    name: str
    muscle_group: str | None
    kind: str
    note: str | None
    last_date: Date | None
    last_sets: list[UsualSet]
    best_by_reps: list[RepMark]


class NextExercise(BaseModel):
    """An exercise I usually do after another one, and how often I did.

    Spec: tests/features/next_exercise.feature
    """

    name: str
    muscle_group: str | None
    kind: str
    times: int


class RecentMuscle(BaseModel):
    """A muscle group trained inside the recovery window, and the day it was."""

    group: str
    last_date: Date


class LoginIn(BaseModel):
    username: str
    password: str


class RegisterIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=8)

    @field_validator("password")
    @classmethod
    def _fits_bcrypt(cls, value: str) -> str:
        """bcrypt's ceiling is 72 bytes, not 72 characters — and in Spanish
        every accent costs two. Say so at sign-up rather than quietly hashing
        a prefix, which would let a different password open the account."""
        if len(value.encode()) > BCRYPT_MAX_BYTES:
            raise ValueError(
                f"la contraseña no puede superar {BCRYPT_MAX_BYTES} bytes "
                "(las tildes y la ñ cuentan doble)"
            )
        return value


class GoogleCredentialIn(BaseModel):
    """The ID token Google Identity Services hands the page, verbatim.

    Named `credential` because that is what Google calls it in the callback,
    and a field renamed in transit is a field somebody mismatches later.
    """

    credential: str = Field(min_length=1)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    # `None` es «todavía no lo has fijado», no cero: la misma distinción que
    # `foods.kcal_100g`, aplicada a un objetivo en vez de a una medida.
    objetivo_kcal: float | None = None
    objetivo_proteina: float | None = None
    objetivo_grasa: float | None = None
    objetivo_hidratos: float | None = None


class UserTargetsIn(BaseModel):
    """El objetivo diario, fijo por usuario. Manda los tres campos siempre —
    nunca un PATCH parcial — porque `None` aquí es una instrucción («bórralo»),
    no «no lo toques», y esas dos cosas no se pueden distinguir con un campo
    opcional que se omite.

    **Las kcal no están aquí a propósito**: son consecuencia del reparto, no una
    entrada. Fijarlas aparte dejaba guardar un total que sus propios macros no
    daban —2.600 con 160/300/80, que son 2.560— y dos cifras contradictorias en
    pantalla sin nada que dijera cuál manda. El servidor las deriva con
    `atwater_kcal`, los mismos factores con los que comprueba una etiqueta."""

    objetivo_proteina: float | None = Field(default=None, gt=0, le=1000)
    objetivo_grasa: float | None = Field(default=None, gt=0, le=1000)
    objetivo_hidratos: float | None = Field(default=None, gt=0, le=2000)


# ---------------------------------------------------------------------------
# Comida
#
# Every nutrient field below is `float | None` and none of them defaults to 0.
# Null means "nobody measured this", and the difference survives all the way to
# the screen: the day card prints a dash where a total is unknown, never a zero.
# ---------------------------------------------------------------------------

# When you ate it. Free-form would make "¿qué desayuno suelo hacer?" unanswerable.
MealSlot = Literal["desayuno", "comida", "cena", "snack"]
# How the entry got into the diary. 'manual' is all phase 1 writes; the rest are
# reserved for the barcode scanner, templates and the voice parser, and exist
# from the start so their adoption is measurable rather than remembered.
EntrySource = Literal["manual", "barcode", "template", "repeat", "voice"]
# Las medidas caseras, con sus gramos en `nutrition.MEDIDAS`. Una que no esté
# aquí («diente») es un 422, no una medida de peso inventado.
Measure = Literal["cdta", "cda", "taza", "vaso"]
# La talla de una toma contada en su medida (#475, `nutrition.TALLAS`).
MeasureSize = Literal["small", "normal", "large"]
# A qué se refieren las kcal de un alimento con hueso (ver `app/nutrition.py`).
KcalBasis = Literal["as_sold", "edible", "unknown"]
# El estado del producto (docs/identidad-producto.md): crudo, cocinado o fiambre.
FoodState = Literal["raw", "cooked", "cold_cut"]


class IdentityIn(BaseModel):
    """Lo que alguien dice de **qué** producto es, además del nombre y la marca.

    Todo opcional, y `null` es «nadie lo ha dicho»: no saber quién lo fabrica no
    es lo mismo que no tener fabricante. Compartido por el alta y la corrección,
    de la app y de un chat (docs/identidad-producto.md).
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    # Quien lo fabrica, cuando no es la marca: un Hacendado lo fabrica otro.
    manufacturer: str | None = Field(default=None, max_length=120)
    # El súper que lo vende. El de una marca blanca no hace falta: se deduce.
    retailer: str | None = Field(default=None, max_length=60)
    # Lo que separa dos productos con el mismo nombre y marca: «natural»,
    # «con fresa», «finas lonchas». Dos variantes son dos productos.
    variant: str | None = Field(default=None, max_length=120)
    state: FoodState | None = None

    @field_validator("manufacturer", "retailer", "variant")
    @classmethod
    def _blank_is_none(cls, value: str | None) -> str | None:
        return value or None


class ProductIdentity(BaseModel):
    """Qué producto es un alimento, como lo leen la app y el chat.

    `kind`: 'generic' (sin marca ni código: CIQUAL, lo casero) o 'product'.
    `retailer_source`: 'declared' (escrito en el alimento) o 'brand' (deducido
    de su marca blanca). `state_source`: 'declared' o 'inferred' (de su grupo de
    CIQUAL o de su nombre). `gtin`: el código en forma canónica de 13 cifras.
    Lo deducido se dice deducido: una pista no es una verificación.
    """

    kind: Literal["generic", "product"] = "generic"
    brand: str | None = None
    manufacturer: str | None = None
    retailer: str | None = None
    retailer_source: Literal["declared", "brand"] | None = None
    variant: str | None = None
    state: FoodState | None = None
    state_source: Literal["declared", "inferred"] | None = None
    barcode: str | None = None
    gtin: str | None = None


NutrientBasis = Literal["100g", "100ml"]


class NutrientProvenance(BaseModel):
    """De dónde salen las cifras por 100 de un alimento (#412,
    docs/trazabilidad-catalogo.md), igual para la app y el chat. `null` es «no
    se sabe», nunca «no tiene».

    `origin`: 'ciqual', 'open_food_facts', 'label', 'brand', 'supermarket',
    'user' (tecleado por ti) o `null` (nadie lo dijo). `reference`: lo que se
    puede ir a comprobar (código CIQUAL, EAN, URL, «etiqueta»). `basis`: '100g'
    o '100ml'. `review`: 'catalogue' (catálogo compartido), 'provisional' (de un
    chat, sin revisar), 'verified' (alguien lo dio por bueno el `verified_on`) o
    'unverified' (no consta: un alimento de antes). `verified_by`: 'user' o
    'barcode' (leído de Open Food Facts por su código). `official`: sólo una
    tabla de composición publicada (CIQUAL); nada más se presenta como oficial.
    """

    origin: str | None = None
    reference: str | None = None
    basis: NutrientBasis | None = None
    review: Literal["catalogue", "provisional", "verified", "unverified"] | None = None
    verified_on: Date | None = None
    verified_by: Literal["user", "barcode"] | None = None
    official: bool = False


class FoodChangeOut(BaseModel):
    """Una línea del historial de un alimento tuyo (`GET /foods/{id}/changes`).

    `action`: 'create' | 'correct' | 'confirm'. `channel`: 'app' | 'chat'.
    `changes`: `{campo: [antes, después]}`, sólo lo que cambió.
    `source_note`/`source_kind`: la fuente de las cifras tal como quedó.
    `redone_entries`: entradas rehechas (sólo al corregir un provisional).
    """

    at: datetime
    action: str
    channel: str
    changes: dict[str, list]
    source_note: str | None = None
    source_kind: str | None = None
    redone_entries: int | None = None
# Formatos comerciales (#413, docs/formatos-comerciales.md). La fuente usa el
# vocabulario de `foods.source_kind`; la base dice a qué peso van las cifras.
PackageSource = Literal["off", "label", "brand", "supermarket"]
PackageBasis = Literal["net", "drained"]
PACKAGE_MAX = 25_000  # el tope de `openfoodfacts.PACKAGE_MAX_GRAMS`
UNITS_SLACK = 1.05  # lo que la suma de unidades declaradas puede pasar del neto


class PackageIn(BaseModel):
    """Un formato con que se vende un alimento: «bote de 400 g, 240 g escurridos»,
    «pack de 4», «lata de 330 ml». Todo opcional, pero dice algo: un formato sin
    contenido, escurrido ni unidades no es un formato."""

    model_config = ConfigDict(str_strip_whitespace=True)

    label: str | None = Field(default=None, max_length=40)
    net_quantity: float | None = Field(default=None, gt=0, le=PACKAGE_MAX)
    # 'g' (masa) o 'ml' (volumen). Obligatoria con `net_quantity`.
    net_unit: Literal["g", "ml"] | None = None
    drained_grams: float | None = Field(default=None, gt=0, le=PACKAGE_MAX)
    units: int | None = Field(default=None, ge=1, le=100)
    source: PackageSource | None = None
    confirmed: bool | None = None
    # El peso de una unidad **declarado** (#417): «12 bolitas de 28 g». No el
    # medio que sale de dividir el envase, que se calcula (`avg_unit_grams`).
    unit_grams: float | None = Field(default=None, gt=0, le=5000)
    # Dónde se leyó: la URL de la ficha, «etiqueta de la bolsa».
    reference: str | None = Field(default=None, min_length=1, max_length=300)

    @model_validator(mode="after")
    def _says_something(self) -> "PackageIn":
        if self.net_quantity is None and self.drained_grams is None and self.units is None:
            raise ValueError("a package needs its net quantity, its drained weight or its units")
        if (self.net_quantity is None) != (self.net_unit is None):
            raise ValueError("net_quantity and net_unit go together")
        if (
            self.drained_grams is not None
            and self.net_unit == "g"
            and self.drained_grams > self.net_quantity
        ):
            raise ValueError("the drained weight cannot be above the net weight")
        if self.unit_grams is not None and self.net_unit == "g":
            # Unidades que no caben en el envase: un 5 % de holgura para el
            # redondeo de la etiqueta («12 × 31 g» en una bolsa de 360 g).
            if self.unit_grams * (self.units or 1) > self.net_quantity * UNITS_SLACK:
                raise ValueError(
                    "the units do not fit in the package: unit_grams × units is above "
                    "the net weight"
                )
        return self


class PackageChange(BaseModel):
    """Un formato que se añade (sin `id`) o se actualiza (con el `id` que dio
    `search_foods`) desde el chat (#417). Sólo cambia lo que se dice: lo que se
    omite conserva lo que tenía; `null` explícito lo borra. Como queda se valida
    con las reglas de `PackageIn`."""

    model_config = ConfigDict(str_strip_whitespace=True)

    id: int | None = None
    label: str | None = Field(default=None, max_length=40)
    net_quantity: float | None = Field(default=None, gt=0, le=PACKAGE_MAX)
    net_unit: Literal["g", "ml"] | None = None
    drained_grams: float | None = Field(default=None, gt=0, le=PACKAGE_MAX)
    units: int | None = Field(default=None, ge=1, le=100)
    unit_grams: float | None = Field(default=None, gt=0, le=5000)
    source: PackageSource | None = None
    confirmed: bool | None = None
    reference: str | None = Field(default=None, min_length=1, max_length=300)


class PackageEdit(BaseModel):
    """Cómo cambian los formatos de un alimento sin rehacerlos todos (#417).

    `changes` añade o actualiza (por `id`, o el que ya tiene ese mismo neto);
    `remove` quita por `id`, y sólo así se quita uno; `replace` dice
    explícitamente que `changes` es la lista entera. Nada de esto toca los
    nutrientes ni lo apuntado: el diario guarda gramos, no formatos."""

    changes: list[PackageChange] = Field(default_factory=list, max_length=8)
    remove: list[int] = Field(default_factory=list, max_length=8)
    replace: bool = False


class PackageOut(BaseModel):
    """Un formato como lo leen la app y el chat. `id` es `null` en el envase de
    antes de #413 (sólo `package_grams`): un formato neto en gramos (`null` si es
    del catálogo, que no dice si son g o ml) del que nadie dijo la fuente."""

    id: int | None = None
    label: str | None = None
    net_quantity: float | None = None
    net_unit: Literal["g", "ml"] | None = None
    drained_grams: float | None = None
    units: int | None = None
    source: str | None = None
    confirmed: bool | None = None
    # Declarado por la etiqueta o la ficha (#417); `null`: nadie lo declaró.
    unit_grams: float | None = None
    reference: str | None = None

    @computed_field
    @property
    def avg_unit_grams(self) -> float | None:
        """El peso **medio** de una unidad: el neto en gramos entre las unidades.
        Calculado, no declarado: `unit_grams` es el que dice la etiqueta."""
        if self.units and self.net_unit == "g" and self.net_quantity:
            return round(self.net_quantity / self.units, 2)
        return None


class PortionIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    label: str = Field(min_length=1, max_length=60)
    grams: float = Field(gt=0, le=5000)
    is_default: bool = False


class PortionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    grams: float
    is_default: bool = False
    # Tuya (`portions.user_id` = tú): la única que se puede olvidar con
    # `DELETE /foods/{id}/portions/{portion_id}`. Las del alimento, no.
    mine: bool = False
    # Si su peso es una estimación (#411): true hasta que la confirmas, `null`
    # si nadie apuntó de dónde salió.
    estimated: bool | None = None

    @model_validator(mode="before")
    @classmethod
    def _mine_from_row(cls, data):
        # Desde una fila de `portions`: es tuya si lleva dueño, porque
        # `visible_portions` sólo deja pasar las del alimento y las tuyas.
        if hasattr(data, "user_id"):
            return {
                "id": data.id,
                "label": data.label,
                "grams": data.grams,
                "is_default": bool(data.is_default),
                "mine": data.user_id is not None,
                "estimated": data.estimated,
            }
        return data


class MyPortionIn(BaseModel):
    """Una ración tuya sobre un alimento: «unidad, 60 g» en el huevo de CIQUAL."""

    model_config = ConfigDict(str_strip_whitespace=True)

    label: str = Field(min_length=1, max_length=60)
    grams: float = Field(gt=0, le=5000)


class FoodIn(IdentityIn):
    """Creating a food by hand — the bakery's bread, your mother's piquillos.

    Nothing here is required beyond the name. A food you only know the calories
    of is still worth having; forcing a number for every macro would mean typing
    zeros that read as measurements.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=160)
    brand: str | None = Field(default=None, max_length=120)
    kcal_100g: float | None = Field(default=None, ge=0, le=1000)
    protein_100g: float | None = Field(default=None, ge=0, le=100)
    fat_100g: float | None = Field(default=None, ge=0, le=100)
    carbs_100g: float | None = Field(default=None, ge=0, le=100)
    fiber_100g: float | None = Field(default=None, ge=0, le=100)
    portions: list[PortionIn] = Field(default_factory=list, max_length=8)
    # El código que traía el escaneo, para que la segunda vez no haya que
    # preguntarle a nadie. Sólo llega desde un formulario que alguien confirmó:
    # escanear no da de alta nada por su cuenta.
    barcode: str | None = Field(default=None, max_length=14)
    # A qué familia pertenece: verdura, legumbre, tubérculo… Se pide aquí
    # porque un alimento que das de alta no trae la clasificación de CIQUAL, y
    # sin ella una regla de «verdura en la comida» no puede contarlo. Opcional:
    # no saberlo es **sin clasificar**, que la regla dirá aparte, y es mejor que
    # obligar a elegir una familia al azar con tal de rellenar el hueco.
    familia: str | None = Field(default=None, max_length=16)
    # El hueso, dicho al dar de alta. `null` deja la tabla de referencia; 0 es
    # «no lleva», aunque el nombre lo sugiera. Mismo trato que en `FoodPatch`.
    refuse_pct: float | None = Field(default=None, ge=0, lt=100)
    # A qué se refieren las kcal de la etiqueta. `null` es que nadie lo ha
    # dicho, y registrarlo con hueso esperará a que alguien lo diga.
    kcal_basis: KcalBasis | None = None
    # Cuántos gramos trae el envase con el que se vende, para que la lista de
    # la compra hable en envases. `null` es «no se sabe»: se compra al peso.
    # El tope es el de `openfoodfacts.PACKAGE_MAX_GRAMS`.
    package_grams: float | None = Field(default=None, gt=0, le=25_000)
    # Los formatos con que se vende (#413). Sin ellos, `package_grams` cuenta
    # como un formato neto en gramos. Con ellos y sin `package_grams`, la compra
    # toma el primero que esté en gramos.
    packages: list[PackageIn] = Field(default_factory=list, max_length=8)
    # A qué peso se refieren las cifras por 100 g: 'net' o 'drained'. `null` es
    # que nadie lo ha dicho.
    package_basis: PackageBasis | None = None
    # De dónde salen las cifras (2026-12-06). Desde la app sólo caben dos:
    # `off`, la ficha de Open Food Facts que trajo el escáner, y `label`, lo que
    # se revisó en «Revisa la lectura». `brand` y `supermarket` las trae un chat
    # y no un formulario, así que aquí son un 422. Tecleado a mano: `null`.
    source_kind: Literal["off", "label"] | None = None
    # Si las cifras son por 100 g o por 100 ml (#412). `null`: nadie lo dijo.
    nutrient_basis: NutrientBasis | None = None

    @field_validator("brand")
    @classmethod
    def _blank_brand_is_none(cls, value: str | None) -> str | None:
        # An untouched input sends "", which is not a brand.
        return value or None


class FoodPatch(IdentityIn):
    """Correcting a food you created. Never touches anything already logged."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=160)
    brand: str | None = Field(default=None, max_length=120)
    kcal_100g: float | None = Field(default=None, ge=0, le=1000)
    protein_100g: float | None = Field(default=None, ge=0, le=100)
    fat_100g: float | None = Field(default=None, ge=0, le=100)
    carbs_100g: float | None = Field(default=None, ge=0, le=100)
    fiber_100g: float | None = Field(default=None, ge=0, le=100)
    # Un EAN mal tecleado no tenía arreglo: se escribía al dar de alta y ya no
    # se tocaba. `null` lo borra, que es lo que quieres cuando el que pusiste
    # era de otro producto.
    barcode: str | None = Field(default=None, max_length=14)
    # La lista entera sustituye a la que hubiera. Reemplazar y no parchear
    # porque una ración no tiene identidad que preservar —el diario guarda los
    # gramos ya resueltos, nunca un puntero a la ración— así que rehacerlas no
    # puede desfechar nada. Omitido las deja como estén; `[]` las quita todas.
    portions: list[PortionIn] | None = Field(default=None, max_length=8)
    # Cuánto es hueso, en % del peso tal cual se compra. `null` vuelve a la
    # tabla de referencia; 0 dice que no lleva. Menos de 100: un alimento que
    # fuera todo hueso no se come.
    refuse_pct: float | None = Field(default=None, ge=0, lt=100)
    # A qué se refieren las kcal. `null` es que nadie lo ha dicho.
    kcal_basis: KcalBasis | None = None
    # Si las cifras son por 100 g o por 100 ml (#412). `null`: nadie lo dijo.
    nutrient_basis: NutrientBasis | None = None
    # Los formatos (#413): la lista entera sustituye a la que hubiera, como las
    # raciones; omitida los deja, `[]` los quita (y con ellos `package_grams`).
    packages: list[PackageIn] | None = Field(default=None, max_length=8)
    package_basis: PackageBasis | None = None


class BarcodeClash(BaseModel):
    """El alimento tuyo que ya lleva el código que un alta acaba de traer."""

    id: int
    name: str
    brand: str | None = None


class BarcodeTaken(BaseModel):
    """El cuerpo del 409 cuando das de alta un código que ya tienes.

    Mismo trato que el 409 del renombrado de ejercicios: un objeto y no una
    cadena, porque el número por sí solo no deja hacer nada. Con el código ya
    puesto, lo que hace falta saber es **cuál** es el alimento que lo lleva —
    casi siempre uno que creaste sin enterarte, de un doble toque en Guardar—,
    y eso el cliente no puede averiguarlo: la búsqueda va por nombre, no por
    código, y el alimento que choca puede no estar en ninguna lista cargada.
    """

    message: str
    food: BarcodeClash


class BarcodeTakenError(BaseModel):
    """El sobre en que FastAPI envuelve el detalle, para que el 409 aparezca en
    el esquema con su forma (mismo motivo que `NameTakenError`)."""

    detail: BarcodeTaken


class FoodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    brand: str | None = None
    source: str = "manual"
    carb_convention: str = "available"
    kcal_100g: float | None = None
    # `kcal_100g` sale de Atwater sobre los macros, no de una medida.
    kcal_estimated: bool = False
    protein_100g: float | None = None
    fat_100g: float | None = None
    carbs_100g: float | None = None
    fiber_100g: float | None = None
    # La familia, derivada del código de grupo. `None` es sin clasificar.
    familia: str | None = None
    # El código del envase, cuando lo tiene. Sin él la pantalla no puede
    # enseñarlo, ni dejar corregirlo, ni distinguir un alimento escaneado de
    # uno tecleado a mano.
    barcode: str | None = None
    portions: list[PortionOut] = Field(default_factory=list)
    # El envase en gramos que usa la lista de la compra (`null`: al peso), los
    # formatos con que se vende y a qué peso van las cifras (#413).
    package_grams: float | None = None
    packages: list[PackageOut] = Field(default_factory=list)
    package_basis: PackageBasis | None = None
    # True when this row is yours to correct. The shared CIQUAL catalogue is
    # reference data: the screen offers "Corregir" only where it would work.
    is_mine: bool = False
    # El hueso que **vale** para este alimento (`refuse.hueso_de`), no la
    # columna tal cual: lo tuyo si lo dijiste, la tabla si no. `null` es que no
    # lleva hueso, y entonces los otros tres tampoco dicen nada.
    refuse_pct: float | None = None
    # 'tuyo' | 'referencia'
    refuse_source: str | None = None
    kcal_basis: KcalBasis | None = None
    # Lo dio de alta un chat con cifras que buscó él, y nadie lo ha revisado
    # todavía. `source_note` dice de dónde salen.
    needs_review: bool = False
    source_note: str | None = None
    # 'off' | 'label' | 'brand' | 'supermarket', o nulo si nadie lo dijo.
    source_kind: str | None = None
    # Qué producto es (docs/identidad-producto.md).
    identity: ProductIdentity = Field(default_factory=ProductIdentity)
    # De dónde salen sus cifras y si alguien las revisó (#412).
    provenance: NutrientProvenance = Field(default_factory=NutrientProvenance)
    # Las kcal no cuadran con los macros (`kcal_disagreement`). La app las
    # guarda si tú las escribiste —eres quien mira la etiqueta— y lo dice aquí;
    # un chat no puede guardarlas así.
    mismatch: "KcalMismatch | None" = None
    # Lo marcaste como favorito (#561). Es tuyo: también en el catálogo de todos.
    favorite: bool = False
    # Sólo al buscar: cómo casó con lo escrito. 'barcode' (el código: identifica),
    # 'name' (el nombre entero, plegado) o 'partial' (parte del nombre, la marca,
    # el súper o un alias). Sólo 'barcode' dice que es **ese** producto.
    match: Literal["barcode", "name", "partial"] | None = None
    # Sólo en la respuesta de `PATCH /foods/{id}` de un provisional: cuántas
    # entradas se rehicieron con las cifras corregidas. `None` es que no se
    # tocó el diario (lo normal: corregir no reescribe lo registrado).
    recomputed: int | None = None


class BoneReferenceOut(BaseModel):
    """El hueso típico de un nombre, antes de que el alimento exista.

    Es lo que deja al alta proponer «Lleva hueso» marcado y con su % ya puesto.
    `null` es que la tabla no conoce ese nombre, no que no lleve hueso.
    """

    refuse_pct: float | None = None


class FrequentFoodOut(BaseModel):
    """Un alimento del repertorio: lo que sueles comer, con la cantidad y la
    comida a la que suele ir.

    `kcal` es una **previsión** de la entrada que se escribiría al tocarlo, no
    una cifra congelada: se calcula desde el alimento de hoy, igual que la
    calculará `POST /food-log`. Nada de esto toca `log_entries`.
    """

    food_id: int
    name: str
    brand: str | None = None
    grams: float
    kcal: float | None = None
    meal_slot: str | None = None
    times: int
    # Si la última vez se pesó con hueso. Volver a registrarlo de un toque
    # tiene que pesarlo igual, o la misma bandeja contaría el hueso como carne.
    with_bone: bool = False
    # Si lo que más repites es una medida casera, vuelve con ella: «2 cdas», y
    # `grams` lo que pesan.
    measure: str | None = None
    measure_count: float | None = None
    # Diseño nuevo (#474, `app/toma.py`): cómo lo nombra la fila y el color de
    # su icono. `familia` nula es gris, no «no es de ninguna».
    short_name: str | None = None
    familia: str | None = None
    # Lo marcaste como favorito (#561).
    favorite: bool = False


class UsualAmountOut(BaseModel):
    """Una cantidad que repites para un alimento, y cuántas veces la usaste.

    En gramos, porque es lo único que guarda el diario: «dos rebanadas» llega a
    `log_entries` ya convertido. Si una cantidad es un número exacto de
    raciones, la pantalla lo dice así; eso es cosa de quien pinta.
    """

    grams: float
    times: int
    # «2 cdas» es otra cantidad que «30 g» aunque pesen lo mismo: lo que
    # repites es la cuchara, no la báscula.
    measure: str | None = None
    measure_count: float | None = None
    # La de tu última entrada de este alimento: con su unidad se abre la hoja.
    # Siempre hay una, y siempre está en la lista, si hay alguna cantidad.
    latest: bool = False


class LogEntryIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    food_id: int
    # Either weigh it or name a portion of it. Exactly one — a request carrying
    # both is two different amounts, and guessing which one was meant is how a
    # diary gets quietly wrong.
    grams: float | None = Field(default=None, gt=0, le=5000)
    portion_id: int | None = None
    # La tercera forma: una medida casera («2 cdas»), con `quantity` de cuántas.
    measure: Measure | None = None
    quantity: float = Field(default=1, gt=0, le=100)  # "dos rebanadas"
    meal_slot: MealSlot | None = None
    # The instant, with the offset the phone is on. Absent means now.
    logged_at: datetime | None = None
    entry_source: EntrySource = "manual"
    # Los gramos son de la pieza con su hueso, tal cual la pesaste. Por
    # defecto no: lo de siempre es que pesas lo que te comes.
    with_bone: bool = False
    # La cuarta forma (#414, docs/cocina.md): mililitros, que pasan a gramos
    # sólo con una densidad documentada (aceites). Sin ella, 422: no se toma
    # como agua.
    ml: float | None = Field(default=None, gt=0, le=2000)
    # Cómo se pesó: 'raw' | 'cooked'. Si las cifras del alimento son lo otro,
    # 422: no se convierte con factores de cocción. Queda en la entrada.
    weight_basis: Literal["raw", "cooked"] | None = None
    # La cantidad era para `split_servings` raciones y comiste `eaten_servings`
    # (1 si no se dice): se apunta tu parte, a partes iguales.
    split_servings: float | None = Field(default=None, gt=0, le=50)
    eaten_servings: float | None = Field(default=None, gt=0, le=50)

    @field_validator("portion_id")
    @classmethod
    def _one_amount_only(cls, value: int | None, info) -> int | None:
        if value is not None and info.data.get("grams") is not None:
            raise ValueError("send grams or portion_id, not both")
        return value

    @model_validator(mode="after")
    def _measure_alone(self) -> "LogEntryIn":
        if self.measure is not None and (self.grams is not None or self.portion_id is not None):
            raise ValueError("send grams, portion_id or measure — only one")
        if self.ml is not None and (
            self.grams is not None or self.portion_id is not None or self.measure is not None
        ):
            raise ValueError("send grams, portion_id, measure or ml — only one")
        if self.eaten_servings is not None and self.split_servings is None:
            raise ValueError("eaten_servings goes with split_servings")
        if self.split_servings is not None and (self.eaten_servings or 1) > self.split_servings:
            raise ValueError("eaten_servings cannot be more than split_servings")
        return self


class LogEntryPatch(BaseModel):
    """Re-weigh, re-slot or re-date an entry. The nutrients ride along, rescaled
    from what was frozen — never re-read from the food, which may have been
    corrected since."""

    grams: float | None = Field(default=None, gt=0, le=5000)
    meal_slot: MealSlot | None = None
    # El instante, con el offset del móvil, igual que al crearla: es lo que
    # decide el día alimentario, y sin esto una entrada fechada en el día que
    # no era sólo se arreglaba borrándola y volviéndola a escribir.
    logged_at: datetime | None = None
    # Contarla de nuevo en su propia medida (#475): «1 cda → 2 cdas» sigue
    # siendo cucharadas. Con la talla, sólo para esta toma. No con `grams`:
    # pesar es otra cosa, y deja la medida.
    measure_count: float | None = Field(default=None, gt=0, le=50)
    measure_size: MeasureSize | None = None

    @model_validator(mode="after")
    def _one_amount(self) -> "LogEntryPatch":
        if self.grams is not None and (
            self.measure_count is not None or self.measure_size is not None
        ):
            raise ValueError("send grams or measure_count/measure_size — only one")
        return self


class RecomputeIn(BaseModel):
    """Volver a aplicar un alimento corregido a lo registrado de un solo día."""

    food_id: int
    date: Date


class RecomputeOut(BaseModel):
    """Cuántas entradas se rehicieron. La pantalla lo dice antes de hacerlo y lo
    confirma después: un acto que reescribe el diario no puede terminar en
    silencio."""

    updated: int


class LogEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    logged_at: datetime
    log_date: Date
    meal_slot: str | None = None
    food_id: int | None = None
    food_name: str
    grams: float
    kcal: float | None = None
    protein: float | None = None
    fat: float | None = None
    carbs: float | None = None
    fiber: float | None = None
    # Los gramos que se comen, cuando `grams` se pesó con hueso y los
    # nutrientes salen de ahí. `null` es que `grams` ya es lo que se come.
    edible_grams: float | None = None
    entry_source: str = "manual"
    # «2 cdas»: la medida casera con la que se apuntó. `null` si se pesó.
    measure: str | None = None
    measure_count: float | None = None
    # Su talla, 'small' | 'large'; `null` es la normal (#475).
    measure_size: str | None = None
    # De dónde salió la cantidad y si es estimación (#411, `app/quantity.py`).
    # `null` es que no se sabe. `entry_source == 'estimated'` sigue diciendo
    # lo mismo que `quantity_estimated is True`.
    quantity_source: str | None = None
    quantity_estimated: bool | None = None
    # Cómo se pesó ('raw' | 'cooked') y los ml dichos, si fue un volumen (#414).
    # `null`: nadie lo dijo / no fue un volumen.
    weight_basis: str | None = None
    volume_ml: float | None = None
    # De qué plato salió, cuando salió de uno. La fila se lee igual sin él; esto
    # es lo que deja a la pantalla agrupar.
    dish_id: int | None = None
    # El plato al que pertenece en el diario (#503): mismo `group_id` en todas
    # sus tomas, con el nombre y las raciones congelados al apuntarlo. Lo de Tus
    # platos apuntado antes no tiene grupo: la lectura del día le pone en
    # `group_name` el nombre **de hoy** del plato, y raciones nulas («—»).
    group_id: str | None = None
    group_name: str | None = None
    group_servings: float | None = None
    # Diseño nuevo (#474, `app/toma.py`): el nombre corto del alimento **de
    # ahora** y la familia de su icono. No son cifras de la entrada —`food_name`
    # sigue siendo el congelado—, son cómo se lee. Sólo los rellena la lectura
    # del día; donde no, nulos, y la fila usa `food_name`.
    short_name: str | None = None
    familia: str | None = None


class BoneIn(BaseModel):
    """El hueso que sobró en el plato, pesado."""

    bone_grams: float = Field(gt=0, le=5000)


class BoneOut(BaseModel):
    """La entrada corregida y el hueso que resulta.

    `food_updated` es False cuando el alimento es del catálogo compartido: la
    entrada se corrige igual, pero la tabla es de todos y no se toca.
    """

    entry: LogEntryOut
    refuse_pct: float
    food_updated: bool


class SlotTotalsOut(BaseModel):
    """Lo que suma una comida por su cuenta.

    Mismas reglas que el día entero, aplicadas a un trozo: un nutriente que a
    alguna entrada le falta sale `null`, y una comida en la que no hay nada
    suma `null` y no 0 — no has comido cero calorías en el almuerzo, es que
    todavía no has almorzado.
    """

    slot: MealSlot | None = None
    totals: dict[str, float | None]
    unknown: dict[str, int]


class FoodDayOut(BaseModel):
    """One food day: what was eaten, what it adds up to, and what it can't.

    `totals[n]` is null whenever any entry is missing that nutrient, and
    `unknown[n]` says how many were — so the screen can print "1.840 kcal" and
    "— · 3 sin fibra" instead of a total that quietly counts unknowns as zero.

    `by_slot` trae las cinco comidas **siempre**, tengan algo o no, y en el
    orden en que se comen. Que salgan todas es lo que deja a la pantalla
    dibujar un raíl vacío sin inventarse un total: la aritmética nutricional
    vive entera en `app/nutrition.py`, y sumar por comida en el cliente sería
    una segunda implementación de la regla de los nulos.
    """

    date: Date
    entries: list[LogEntryOut]
    # Los alimentos de este día que dio de alta un chat y siguen sin revisar:
    # la fila lo dice y su hoja ofrece confirmarlo o corregirlo.
    provisional_food_ids: list[int] = Field(default_factory=list)
    totals: dict[str, float | None]
    unknown: dict[str, int]
    by_slot: list[SlotTotalsOut] = Field(default_factory=list)
    # El objetivo del perfil, tal cual — `None` si el usuario no lo ha fijado
    # todavía — y lo que queda de él, ya restado en el servidor por la misma
    # razón que los subtotales: para que la pantalla no reimplemente la regla
    # de los nulos (`restante`, en `nutrition.py`).
    target_kcal: float | None = None
    target_protein: float | None = None
    target_fat: float | None = None
    target_carbs: float | None = None
    remaining_kcal: float | None = None
    # Lo que falta de cada macro, restado aquí y no en la pantalla. La resta
    # tiene una regla de nulos (`restante`), la regla vive en `nutrition.py`, y
    # la cabecera de Comida imprime tres de estos números — el héroe de la
    # pantalla es lo que falta de proteína. Una segunda implementación de la
    # regla estaría, precisamente, en la cifra más grande que se lee.
    remaining_protein: float | None = None
    remaining_fat: float | None = None
    remaining_carbs: float | None = None
    # Si este servidor sabe leer una etiqueta, dicho **antes** de disparar.
    #
    # Vive en el día porque es donde la pantalla ya mira, y la cámara que este
    # booleano apaga vive dentro de esa misma pantalla. Sin él sólo se sabe
    # disparando —un 503 después de la foto—, que es enterarse de que el botón
    # no podía funcionar justo cuando ya has apuntado al envase.
    label_reading: bool = False
    # Lo mismo para «Ideas con …»: si no se puede buscar, la línea no se enseña.
    dish_ideas: bool = False
    # La fase, para la cabecera del diseño nuevo («Bajar»): la meta del perfil
    # tal cual ('cut' | 'maintain' | 'gain'), `None` si no hay.
    goal: str | None = None


class FoodWeekDayOut(BaseModel):
    """Un día de la tira de la semana: lo comido contra el objetivo de ese día.

    `kcal` nula es desconocida —no hay nada apuntado, o a algo le faltan las
    kcal—, nunca cero.
    """

    date: Date
    kcal: float | None = None
    target_kcal: float | None = None


# Las kilocalorías declaradas y las que salen de los macros, cuando no
# coinciden. Es la única defensa contra un dígito mal leído: la fila existe, el
# número es plausible y la columna es la correcta, así que ningún otro filtro lo
# ve — pero las cifras de una etiqueta no son independientes, y romper esa
# igualdad delata la que se leyó mal.
class KcalMismatch(BaseModel):
    declared: float
    computed: float


# La etiqueta leída de una foto: una **propuesta** para el formulario de alta,
# nunca un alimento. Todo es opcional porque la mitad de las veces la foto sólo
# contesta a la mitad de las preguntas, y media respuesta sigue ahorrando
# trabajo.
class LabelReadOut(BaseModel):
    name: str | None = None
    brand: str | None = None
    # La cabecera de la que salieron los números, literal. Va a la pantalla: una
    # cifra que no dice de dónde viene no se puede confirmar, sólo aceptar.
    column_header: str | None = None
    # '100g' o '100ml'. La pantalla lo dice en tinta cuando es lo segundo: los
    # números se guardan tal cual, sin convertir, y quien confirma tiene que
    # saber de qué unidad salen antes de pulsar guardar.
    per: Literal["100g", "100ml"] | None = None
    # La tabla tal y como el modelo dice haberla transcrito, línea a línea. Es
    # lo único que contesta a «¿qué ha leído?» sin tener que creerse el
    # veredicto: con las filas delante se ve de un vistazo si leyó bien y el
    # backend descartó, o si leyó mal desde el principio.
    rows: list[str] = Field(default_factory=list)
    # Cuando las kcal y los macros no dan lo mismo. No se rechaza la lectura por
    # esto —el producto puede llevar polioles, o la etiqueta redondear raro—,
    # pero sí se dice: es lo que convierte confirmar en comprobar.
    mismatch: KcalMismatch | None = None
    # Las cinco claves siempre, con `None` donde no se sabe. Un nutriente que
    # falte del diccionario y uno que valga `None` significan lo mismo, y tener
    # una sola forma de decirlo evita que la pantalla los trate distinto.
    nutrients: dict[str, float | None] = Field(default_factory=dict)
    # Cifras que el modelo mandó y el backend tiró por no venir respaldadas por
    # ninguna fila transcrita. La pantalla las nombra: el hueco no puede
    # confundirse con "la etiqueta no lo declara".
    dropped: list[str] = Field(default_factory=list)
    # Por qué no hay lectura utilizable, cuando no la hay.
    #   'column'     — se leyó, pero de una columna que no es por 100 g
    #   'unreadable' — no hubo respuesta del modelo, o no se entendió
    #   'quota'      — no quedan peticiones; ver `quota_scope`
    refusal: Literal["column", "unreadable", "quota"] | None = None
    # 'minute' se pasa esperando; 'day' no se pasa hasta mañana. Separadas
    # porque mandar a esperar un minuto a quien tiene que volver mañana es un
    # minuto mirando el móvil para nada.
    quota_scope: Literal["minute", "day"] | None = None
    # La cabecera rechazada, para poder decir en pantalla cuál era.
    refused_column: str | None = None


# Un código de barras resuelto. Tres finales, y la pantalla los distingue por
# los campos que vienen:
#   `food`      — ya lo tenías. No se ha preguntado a nadie, y se registra ya.
#   propuesta   — OFF lo conoce: nombre, marca y macros para el formulario.
#   `refusal`   — no hay nada utilizable, y por qué.
BarcodeResolution = Literal[
    "mine", "catalogue", "open_food_facts", "unknown", "unusable", "offline"
]


class BarcodeLookupOut(BaseModel):
    barcode: str
    # El alimento tuyo que ya llevaba ese código. Cuando viene, la consulta no
    # ha salido de la base de datos: ni red, ni OFF, ni espera.
    food: FoodOut | None = None
    name: str | None = None
    brand: str | None = None
    per: Literal["100g", "100ml"] | None = None
    nutrients: dict[str, float | None] = Field(default_factory=dict)
    # Open Food Facts la rellena cualquiera, así que sus fichas también traen
    # cifras que no cuadran entre sí. Mismo aviso, misma razón.
    mismatch: KcalMismatch | None = None
    # 'unknown'  — OFF no lo conoce; das de alta a mano con el código puesto
    # 'unusable' — lo conoce, pero su ficha no sirve (ver `refused_reason`)
    # 'offline'  — no se pudo preguntar
    refusal: Literal["unknown", "unusable", "offline"] | None = None
    # Por qué no servía: 'por ración', 'por 100 ml', 'sin kcal'. A la pantalla,
    # porque «no me vale» sin motivo se lee como un fallo de la app.
    refused_reason: str | None = None
    # De dónde salió la respuesta: 'mine' (un alimento tuyo), 'catalogue' (el
    # catálogo compartido), 'open_food_facts' (una propuesta, sin escribir nada),
    # o por qué no hay ninguna: 'unknown', 'unusable', 'offline'.
    resolution: BarcodeResolution | None = None
    # De dónde salen las cifras de la propuesta de Open Food Facts (#412): nunca
    # oficiales. Con `food`, la suya va dentro del alimento.
    provenance: NutrientProvenance | None = None


# --- Peso corporal -----------------------------------------------------------
# Una pesada creíble. El suelo y el techo no son paranoia: son la misma postura
# que `_sane()` en `label.py` — una cifra imposible es un error de tecleo, y
# guardarla la convierte en un dato que después hay que desmentir.
MIN_KG = 20.0
MAX_KG = 400.0


class BodyWeightIn(BaseModel):
    measured_on: Date
    kg: float = Field(gt=MIN_KG - 1e-9, le=MAX_KG)

    @field_validator("kg")
    @classmethod
    def creible(cls, value: float) -> float:
        if not MIN_KG <= value <= MAX_KG:
            raise ValueError(f"un peso corporal está entre {MIN_KG:g} y {MAX_KG:g} kg")
        return value


class BodyWeightOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    measured_on: Date
    kg: float


class WeightTrendOut(BaseModel):
    """La media reciente. `kg` es `None` cuando todavía no hay tendencia, y eso
    es una respuesta: `kg` nunca se rellena con la última pesada."""

    kg: float | None = None
    # Cuántas pesadas la sostienen. Una tendencia sobre dos y una sobre veinte
    # no valen lo mismo, y quien la pinta tiene derecho a saberlo.
    weigh_ins: int = 0
    # Hasta cuándo está medida. Si es de hace un mes, que lo diga la pantalla.
    up_to: Date | None = None
    # Lo que marcó la báscula el día `up_to`. Va **al lado** de la tendencia, no
    # en su lugar: la tarjeta de Perfil lo enseña para que pesarte se vea, y
    # nada se deriva de él.
    last_kg: float | None = None


# --- Pasos -------------------------------------------------------------------
# Lo que sube la app de Android desde Health Connect. Hasta 62 días por subida:
# dos meses cubren cualquier hueco razonable sin sincronizar, y el techo evita
# que un cliente roto mande años de una vez.
MAX_STEPS_DAYS_PER_UPLOAD = 62
# Cuánto se puede leer de una vez: un año largo, con margen.
MAX_STEPS_RANGE_DAYS = 400


class StepsDay(BaseModel):
    """Un día y sus pasos. Mismo objeto para subir y para leer."""

    date: Date
    steps: int = Field(ge=0)


class StepsUploadIn(BaseModel):
    days: list[StepsDay] = Field(min_length=1, max_length=MAX_STEPS_DAYS_PER_UPLOAD)

    @field_validator("days")
    @classmethod
    def coherente(cls, days: list[StepsDay]) -> list[StepsDay]:
        fechas = [d.date for d in days]
        if len(set(fechas)) != len(fechas):
            raise ValueError("cada día puede venir una sola vez por subida")
        # Hoy del servidor en UTC más un día: el móvil que ya está en mañana por
        # su huso no se rechaza; lo que vaya más allá no es una medida.
        limite = datetime.now(UTC).date() + timedelta(days=1)
        if any(f > limite for f in fechas):
            raise ValueError("no se pueden subir pasos de un día que aún no ha llegado")
        return days


class StepsSavedOut(BaseModel):
    saved: int


# --- Platos ------------------------------------------------------------------
# Cómo se pesa el plato. Sin conversión automática entre las dos: si un plato
# habla en cocinado, sus ingredientes tienen que ser filas medidas en cocinado
# —CIQUAL trae las dos—, porque convertir sin un factor de merma con fuente
# sería inventarse la cifra.
DishBasis = Literal["raw", "cooked"]
# Lo que se puede hacer con ello. La air fryer no está en CIQUAL (es una tabla
# francesa de alimentos), así que el modo es del plato y no del alimento.
DishMethod = Literal["air_fryer", "plancha", "horno", "sarten", "cocido", "crudo"]


class DishIngredientIn(BaseModel):
    food_id: int
    grams: float = Field(gt=0)
    # La banda que el generador puede mover. Las dos `None` significan que este
    # ingrediente **no se ajusta**: no es un número desconocido, es que nadie ha
    # dicho que se pueda tocar.
    min_grams: float | None = Field(default=None, ge=0)
    max_grams: float | None = Field(default=None, gt=0)


class DishIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    servings: float = Field(default=1, gt=0)
    basis: DishBasis = "raw"
    method: DishMethod | None = None
    # En qué huecos sirve. `None` es «no lo has dicho», y se lee como «vale para
    # cualquiera»: negárselo lo dejaría fuera del plan entero.
    slots: list[MealSlot] | None = None
    # Un guiso es lo que es y no aporta ajuste; el resto del día compensa.
    is_block: bool = False
    # Un plato sin ingredientes no es un plato: es un nombre.
    ingredients: list[DishIngredientIn] = Field(min_length=1)
    # La idea de la que sale, si sale de una. Así la idea dice «Guardado» sin
    # una segunda petición: guardar sigue siendo esta puerta y ninguna otra.
    idea_id: int | None = None


class DishPreviewIn(BaseModel):
    """Lo que costaría una ración, sin guardar nada: el borrador que se mira."""

    servings: float = Field(default=1, gt=0)
    ingredients: list[DishIngredientIn] = Field(min_length=1)


class DishPreviewOut(BaseModel):
    per_serving: dict[str, float | None] = Field(default_factory=dict)
    unknown: dict[str, int] = Field(default_factory=dict)


class DishPatch(BaseModel):
    """Corregir. Es la única forma de arreglar un plato: no se borran."""

    name: str | None = Field(default=None, min_length=1, max_length=160)
    servings: float | None = Field(default=None, gt=0)
    basis: DishBasis | None = None
    method: DishMethod | None = None
    slots: list[MealSlot] | None = None
    is_block: bool | None = None
    # Si vienen, sustituyen a los de antes enteros. Una lista de ingredientes a
    # medias no tiene forma de expresar «quita éste».
    ingredients: list[DishIngredientIn] | None = Field(default=None, min_length=1)


class DishIngredientOut(BaseModel):
    id: int
    food_id: int
    food_name: str
    grams: float
    min_grams: float | None = None
    max_grams: float | None = None
    # Los gramos los dedujo el chat: van con «≈».
    estimated: bool = False
    # Cómo se lee, como en el diario (`app/toma.py`).
    short_name: str | None = None
    # Lo mismo que en `PlanItemOut`: para cambiarlo antes de apuntarlo.
    kcal_100g: float | None = None
    piece: "PieceOut | None" = None


class DishPendingOut(BaseModel):
    """Un ingrediente que Fitit no reconoce: gramos del plato entero, sin cifras."""

    name: str
    grams: float
    estimated: bool = False


class BatchIn(BaseModel):
    """La olla pesada al cocinar. `date` es el día alimentario del móvil;
    ausente, el de ahora en el servidor."""

    cooked_grams: float = Field(gt=0, le=50_000)
    date: Date | None = None


class BatchOut(BaseModel):
    id: int
    cooked_grams: float
    cooked_on: Date


class DishCookingOut(BaseModel):
    """Con qué se cocina, a cuánto y cuánto rato, como lo dejó el chat."""

    how: str
    heat: str | None = None
    time: str | None = None


class DishOut(BaseModel):
    id: int
    name: str
    servings: float
    basis: DishBasis
    method: DishMethod | None = None
    slots: list[MealSlot] | None = None
    # Las comidas en las que dijiste «Aquí no».
    not_slots: list[MealSlot] = Field(default_factory=list)
    is_block: bool = False
    # 'fuera' es uno de tus sitios (registro sin huecos, fase 3); `estimated`,
    # que sus gramos son de un modelo y nadie los ha corregido.
    kind: str = "casa"
    estimated: bool = False
    # La olla vigente (fase 5): la última pesada de esta semana, o `None`.
    batch: BatchOut | None = None
    # Cuántos de sus ingredientes hay en casa (fase 6.2), según los tickets.
    at_home: int = 0
    ingredients: list[DishIngredientOut] = Field(default_factory=list)
    pending: list[DishPendingOut] = Field(default_factory=list)
    # Los pasos, uno por línea, y de dónde salió la receta (#530).
    notes: str | None = None
    source_url: str | None = None
    # Vacío: no se sabe (recetas de antes o dadas de alta en la app).
    cooking: list[DishCookingOut] = Field(default_factory=list)
    # La última vez que se guardó o se apuntó: lo último, arriba. Sólo en la lista.
    last_used_at: datetime | None = None
    # Lo marcaste como favorito (#561).
    favorite: bool = False
    # Cuántas veces lo has apuntado: comidas, no ingredientes.
    times: int = 0
    # Lo que se come de una vez, que es el número que acaba en el diario.
    # `None` en un nutriente significa que algún ingrediente no lo tenía medido.
    per_serving: dict[str, float | None] = Field(default_factory=dict)
    # Cuántos ingredientes no pudieron aportar a cada nutriente, para que la
    # pantalla diga *por qué* no hay número en vez de dejar un hueco.
    unknown: dict[str, int] = Field(default_factory=dict)


class DishLogIn(BaseModel):
    servings: float = Field(default=1, gt=0)
    meal_slot: str | None = None
    logged_at: datetime | None = None


class GroupServingsIn(BaseModel):
    """Corregir un plato del diario: el − / + de raciones (#503) o su nombre.
    Uno de los dos, o los dos."""

    model_config = ConfigDict(str_strip_whitespace=True)

    servings: float | None = Field(default=None, gt=0, le=50)
    name: str | None = Field(default=None, min_length=1, max_length=160)

    @model_validator(mode="after")
    def _something(self) -> "GroupServingsIn":
        if self.servings is None and self.name is None:
            raise ValueError("give servings, a name, or both")
        return self


class GroupEntryIn(BaseModel):
    """Una toma de un plato que vuelve al diario: los gramos que tenía y la
    medida con la que se contaba, para que se lea igual que antes de borrarla."""

    food_id: int
    grams: float = Field(gt=0, le=5000)
    measure: Measure | None = None
    measure_count: float | None = Field(default=None, gt=0, le=100)
    measure_size: Literal["small", "large"] | None = None
    estimated: bool = False


class GroupRestoreIn(BaseModel):
    """Deshacer el borrado de un plato del diario (#503): vuelve a escribir sus
    tomas como un grupo, con su nombre, sus raciones y su hora."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=160)
    servings: float | None = Field(default=None, gt=0, le=50)
    dish_id: int | None = None
    meal_slot: MealSlot | None = None
    logged_at: datetime | None = None
    entries: list[GroupEntryIn] = Field(min_length=1, max_length=40)


class EntryRestoreIn(BaseModel):
    """Una toma borrada, tal como la leyó la pantalla (`LogEntryOut`). Las del
    mismo `group_id` vuelven juntas, como un plato. Sin `food_id` es lo que una
    receta llevaba y Fitit no reconoce (#530): vuelve con su nombre y sin cifras."""

    food_id: int | None = None
    food_name: str | None = Field(default=None, min_length=1, max_length=160)
    grams: float = Field(gt=0)
    edible_grams: float | None = None
    logged_at: datetime
    meal_slot: MealSlot | None = None
    entry_source: str = Field(default="manual", max_length=16)
    measure: Measure | None = None
    measure_count: float | None = Field(default=None, gt=0)
    measure_size: Literal["small", "large"] | None = None
    quantity_source: str | None = Field(default=None, max_length=16)
    quantity_estimated: bool | None = None
    weight_basis: Literal["raw", "cooked"] | None = None
    volume_ml: float | None = Field(default=None, gt=0)
    dish_id: int | None = None
    group_id: str | None = None
    group_name: str | None = Field(default=None, max_length=160)
    group_servings: float | None = Field(default=None, gt=0)


class MoveIn(BaseModel):
    """Llevar tomas a otra comida (#562): un alimento, o la comida entera. Con
    `group_id`, de vuelta a su plato: es como se deshace sacar un ingrediente."""

    ids: list[int] = Field(min_length=1, max_length=200)
    meal_slot: MealSlot | None
    group_id: str | None = None


class RestoreIn(BaseModel):
    """Deshacer un borrado (#528): una toma, un plato o una comida entera."""

    entries: list[EntryRestoreIn] = Field(min_length=1, max_length=200)


class SwapIn(BaseModel):
    """Cambiar unas tomas por otras (#562): un alimento por otro, uno más, u otro
    plato entero. Lo que entra se dice como al deshacer un borrado, y así deshacer
    el cambio es el cambio al revés."""

    remove: list[int] = Field(default_factory=list, max_length=200)
    add: list[EntryRestoreIn] = Field(min_length=1, max_length=200)


class RepeatMealIn(BaseModel):
    """«Repetir hoy» (#524, #528): la comida entera de otro día, otra vez ahora."""

    from_date: Date
    meal_slot: MealSlot
    logged_at: datetime | None = None


class DishGenerateIn(BaseModel):
    """Qué pedirle al modelo. Todo opcional: sin nada, la despensa es lo que has
    registrado alguna vez y las condiciones las pone el prompt."""

    methods: list[DishMethod] = Field(default_factory=list)
    minutes: int | None = Field(default=None, gt=0, le=240)
    n: int = Field(default=6, ge=1, le=12)
    # Para qué comida son las ideas (épica de cuatro comidas, fase 5). Con ella,
    # la comida es un dato que se le da al modelo, no algo que adivine.
    slot: MealSlot | None = None


class DishNotHereIn(BaseModel):
    """«Aquí no» —o, con `here`, deshacerlo— para una comida."""

    slot: MealSlot
    here: bool = False


class DishSuggestionOut(BaseModel):
    """Una propuesta que **no** se ha guardado, y por qué.

    Vive aquí y no en `dishes` porque nombra un alimento que no tienes: darla
    de alta exigiría escribir su ficha, y escribirla desde lo que dijo un modelo
    sí sería dato interpretado. Esto es el cajón donde espera hasta que alguien
    mire.
    """

    name: str
    method: DishMethod | None = None
    basis: DishBasis = "raw"
    servings: float = 1
    ingredients: list[dict] = Field(default_factory=list)
    # Lo que te falta para poder guardarla, por su nombre.
    missing: list[str] = Field(default_factory=list)


class DishDiscardedOut(BaseModel):
    """Una propuesta que el modelo hizo y la aritmética tumbó: una comida o una
    cena que no llega a la proteína que pide tu objetivo. Se dice cuánto daba y
    cuánto hacía falta, para que el descarte se pueda entender y discutir."""

    name: str
    # `None`: algún ingrediente no tiene la proteína medida, y sin la cifra no
    # se puede prometer que llega.
    protein: float | None = None
    floor: float


class DishGenerateOut(BaseModel):
    """Lo que salió de pedir platos.

    Siempre 200: las cuatro formas de no haber podido —apagado, despensa vacía,
    sin cuota, respuesta ilegible— acaban en la misma pantalla y sólo cambia qué
    se le dice a quien está delante. Un 500 por una cuota agotada convertiría
    «vuelve mañana» en «algo se ha roto».
    """

    created: list[DishOut] = Field(default_factory=list)
    suggestions: list[DishSuggestionOut] = Field(default_factory=list)
    discarded: list[DishDiscardedOut] = Field(default_factory=list)
    # 'off' | 'empty_pantry' | 'quota' | 'unavailable' | 'unusable'
    refusal: str | None = None
    # 'minute' | 'day' cuando `refusal` es 'quota': esperar un minuto y esperar
    # a mañana no se le dicen igual a nadie.
    quota_scope: str | None = None


# --- Objetivo derivado --------------------------------------------------------
Goal = Literal["cut", "maintain", "gain"]
Sex = Literal["male", "female"]


class TargetProfileIn(BaseModel):
    """Qué quieres que pase, y lo mínimo sobre tu cuerpo para poder estimarlo.

    Todo opcional: se rellena a trozos. Lo que falte queda sin saber: no se
    estima a ciegas.
    """

    goal: Goal | None = None
    goal_rate: float | None = Field(default=None, ge=0, le=2)
    height_cm: float | None = Field(default=None, gt=80, le=260)
    birth_year: int | None = Field(default=None, ge=1900, le=2030)
    sex: Sex | None = None
    # La meta de pasos diaria del widget. `null` la borra; omitido la deja
    # como esté, igual que el resto de este perfil.
    steps_goal: int | None = Field(default=None, ge=1000, le=100000)
    # El peso al que quieres llegar.
    goal_weight_kg: float | None = Field(default=None, ge=30, le=300)
    # Dónde compras, la principal delante. La lista vacía es «en ninguna en
    # particular»; `null` lo olvida, y vuelve a decirlo tu diario.
    shops: list[Annotated[str, Field(max_length=MAX_NAME)]] | None = Field(default=None, max_length=MAX_SHOPS)
    # «Ahora no» a la pregunta del principio (#566). Sólo se dice que sí.
    shops_asked: Literal[True] = True

    @field_validator("shops")
    @classmethod
    def _shops_limpias(cls, shops: list[str] | None) -> list[str] | None:
        return None if shops is None else clean_shops(shops)


class TargetProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    goal: Goal | None = None
    goal_rate: float | None = None
    height_cm: float | None = None
    birth_year: int | None = None
    sex: Sex | None = None
    # Lo que hay fijado ahora mismo.
    objetivo_kcal: float | None = None
    steps_goal: int | None = None
    goal_weight_kg: float | None = None
    # Dónde compras, y si lo has dicho tú o lo dice tu diario (`app/shops.py`).
    shops: list[str] = []
    shops_from_diary: bool = False
    # Ni lo has dicho, ni lo dice tu diario, ni has contestado «Ahora no».
    ask_shops: bool = False


class TargetAcceptIn(BaseModel):
    kcal: float = Field(gt=0, le=10000)


# --- Reglas -------------------------------------------------------------------
RuleScope = Literal["day", "week", "slot"]
RuleCondition = Literal["training", "rest"]
RuleHardness = Literal["hard", "soft"]


class RuleIn(BaseModel):
    """Una regla. El tipo y sus parámetros los valida `app/rules.py`, que tiene
    el catálogo cerrado — aquí sólo se comprueba la forma."""

    type: str = Field(min_length=1, max_length=24)
    scope: RuleScope
    slot: MealSlot | None = None
    day_condition: RuleCondition | None = None
    hardness: RuleHardness = "soft"
    params: dict = Field(default_factory=dict)


class RulePatch(BaseModel):
    """Corregir o **retirar**. Retirar es ponerle `active_to`, no borrar la
    fila: cambiar de opinión en octubre no puede reescribir cómo se juzgó
    septiembre."""

    hardness: RuleHardness | None = None
    params: dict | None = None
    active_to: Date | None = None


class RuleOut(BaseModel):
    id: int
    type: str
    scope: RuleScope
    slot: MealSlot | None = None
    day_condition: RuleCondition | None = None
    hardness: RuleHardness
    params: dict = Field(default_factory=dict)
    active_from: Date
    active_to: Date | None = None


class VerdictOut(BaseModel):
    """Qué dice una regla de un día.

    `state` distingue cuatro cosas que no son la misma: `met`, `broken`,
    `unknown` —falta un dato, que **no es incumplir**— y `n_a`, que es «hoy no
    aplica».
    """

    rule_id: int | None = None
    type: str
    hardness: RuleHardness
    state: Literal["met", "broken", "unknown", "n_a"]
    # Por cuánto se incumple, en la unidad de la regla (gramos, puntos de
    # porcentaje, días). Negativo cuando lo que sobra es de más.
    short_by: float | None = None
    # Cuántos alimentos no se pudieron clasificar. Sin esto, un `unknown` no
    # sabría decir por qué.
    unclassified: int = 0
    detail: str = ""


class DayVerdictsOut(BaseModel):
    date: Date
    verdicts: list[VerdictOut] = Field(default_factory=list)
    # Si el día vale. Lo estropea una regla **dura** rota; una blanda lo
    # empeora, y un `unknown` no lo juzga.
    acceptable: bool = True


class PlanIn(BaseModel):
    """Qué semana generar.

    `seed` opcional: sin ella se usa una derivada de la semana, para que pedir
    el plan del lunes dos veces no dé dos semanas distintas. Mandarla es lo que
    permite «dame otra», y guardarla es lo que permite volver a esta.
    """

    week_start: Date
    seed: int | None = None


class PieceOut(BaseModel):
    """Lo que pesa una pieza del alimento y cómo se dice una y varias: lo que
    hace falta para cambiar la cantidad de media en media («1½ huevos»)."""

    grams: float
    one: str
    many: str


class PlanItemOut(BaseModel):
    # El alimento, para quien lo tenga que volver a nombrar (la vista previa de
    # la pauta del chat devuelve cada ingrediente con su id).
    food_id: int | None = None
    food_name: str
    grams: float
    # Lo mismo en piezas, si el alimento tiene una ración: «2½ rebanadas».
    # `None` es que no tiene, o que en piezas no ayuda (`medida_de_pieza`).
    measure: str | None = None
    # Para cambiarlo antes de apuntarlo (#559): cómo lo nombra la fila, sus kcal
    # por 100 g —`None`, sin medir, nunca 0— y su pieza, si tiene.
    short_name: str | None = None
    kcal_100g: float | None = None
    piece: PieceOut | None = None
    # Lo has cambiado tú en el plan (#563): otro alimento u otra cantidad.
    changed: bool = False
    # Los gramos son con hueso, como lo pesas tú; `kcal_100g` ya lo descuenta.
    with_bone: bool = False


class PlanEntryOut(BaseModel):
    id: int
    log_date: Date
    slot: MealSlot
    # `None` es un hueco de cocina sin rellenar (`cooking`).
    dish_id: int | None
    dish_name: str
    # Los gramos resueltos de lo ajustable, en el orden de los ingredientes del
    # plato. Vacío si el plato no tenía nada que mover.
    grams: list[float] = Field(default_factory=list)
    # Los mismos gramos con el nombre de su alimento al lado: lo que hay que
    # cocinar. Emparejarlos aquí evita que la pantalla tenga que alinear dos
    # listas por posición.
    items: list[PlanItemOut] = Field(default_factory=list)
    kcal: float | None = None
    # `None` es «no dicho», **nunca «saltado»**.
    status: str | None = None
    log_entry_id: int | None = None
    # Es uno de tus sitios, reservado en el plan (registro sin huecos, fase 4):
    # sus kcal están apartadas, y se confirma como comida fuera.
    place: bool = False
    # Un hueco de cocina: guarda su parte del día (`kcal` y los macros son esa
    # parte) y aún no tiene plato. Se rellena con «Otros platos»; hasta entonces
    # no hay nada que confirmar.
    cooking: bool = False
    # Gramos de hidrato ganados (+) o cedidos (−) por el entreno de ese día.
    # `None` es que no se movió: no hay nada que enseñar.
    carbs_shift: float | None = None
    # Lo que suma la comida en cada macro, con los gramos congelados. `None` es
    # «no se sabe» (algún ingrediente sin medir), no cero.
    protein: float | None = None
    carbs: float | None = None
    fat: float | None = None


class PlanDesvioOut(BaseModel):
    """Un día del plan que se sale de su objetivo en un nutriente.

    `diff` es lo planificado menos el objetivo, en gramos (o kcal): negativo
    es que falta, positivo que sobra. Se calcula al leer el plan, contra el
    objetivo de ese día, con los gramos que el plan congeló.
    """

    log_date: Date
    nutrient: Literal["kcal", "protein", "fat", "carbs"]
    diff: float


class ShoppingOut(BaseModel):
    sent_at: datetime
    ticket_at: datetime | None = None


class PlanOut(BaseModel):
    id: int
    week_start: Date
    seed: int
    entries: list[PlanEntryOut] = Field(default_factory=list)
    # Hay una pauta vigente para esta semana: los platos que fija no los eligió
    # el generador, y «generar otra» no tiene sentido sobre ellos.
    has_pauta: bool = False
    # Si este servidor sabe buscar ideas: «Cambiar este plato» las ofrece desde
    # el 17 oct, y un enlace que sólo lleva a «no disponible» no se dibuja.
    dish_ideas: bool = False
    # Los días que no llegan a su objetivo, o se pasan, más allá de la
    # tolerancia: lo que las cantidades no han podido arreglar.
    desvios: list["PlanDesvioOut"] = Field(default_factory=list)
    # El porqué: qué dicen tus reglas de esta semana. Se devuelven todas, no
    # sólo las rotas — enseñar sólo lo roto deja sin saber si lo demás se miró.
    verdicts: list[VerdictOut] = Field(default_factory=list)
    # Un coste: cuanto más bajo, mejor la semana. No es una nota para enseñar,
    # es con lo que el generador compara sus reinicios.
    score: float = 0.0
    # La compra de esta semana (plan v2): `None` si su lista nunca se mandó a
    # Taski. Con `ticket_at` vacío, la pantalla pregunta «¿Ya compraste?».
    shopping: ShoppingOut | None = None


class PlanEntryPatch(BaseModel):
    """Lo que dices de una fila del plan.

    `done` escribe el diario con los gramos que el plan congeló; `skipped` y
    `swapped` no escriben nada. **No hay forma de volver a «no dicho»**: lo que
    ya se registró se corrige en el diario, que es donde está.
    """

    # `out` y `unknown` (registro sin huecos, fase 2): comí fuera, con las líneas
    # que revisaste en `items`; y «no sé», que dice la comida sin dar dato.
    status: Literal["done", "skipped", "swapped", "out", "unknown"]
    # Lo que comiste, alimento y gramos por línea. Con `out`, obligatorio: lo de
    # fuera, ya revisado. Con `done` o `swapped` (#559), lo que cambiaste antes de
    # apuntar: se escribe esto y no los gramos del plan, y la receta no se toca.
    items: list["OutItemIn"] | None = Field(default=None, max_length=60)
    # Cómo se llama en el diario lo que cambiaste («Contramuslo, arroz y judía
    # verde») y cuántas raciones son. Sólo con `items`; sin nombre, el del plato.
    name: str | None = Field(default=None, min_length=1, max_length=160)
    servings: float = Field(default=1, gt=0, le=20)
    # Dónde, para la próxima (fase 3): con `out` e `items`, guarda las líneas
    # como uno de tus sitios. Para apuntar uno que ya tienes, su `dish_id`.
    place_name: str | None = Field(default=None, min_length=1, max_length=160)
    # Con `done` (fase 5): qué parte de la olla te comiste. Congela esa
    # fracción de la receta entera en vez de los gramos que el plan resolvió.
    fraction: float | None = Field(default=None, gt=0, le=1)
    # Con qué lo cambiaste, cuando `status` es `swapped`. Otro plato **tuyo**, y
    # no algo calculado desde el catálogo: «te propongo 210 g de tofu» suena
    # brillante y falla en la cocina, donde no hay tofu. Ausente es «lo cambié
    # por algo que no voy a decir», que también es una respuesta.
    dish_id: int | None = None
    # El instante con el offset del móvil, igual que al registrar a mano: es lo
    # que decide en qué día alimentario cae. Ausente significa ahora.
    logged_at: datetime | None = None


class OutItemIn(BaseModel):
    food_id: int
    grams: float = Field(gt=0)
    # Se pesó con hueso, como la última vez (`FrequentFoodOut.with_bone`). Sólo lo
    # mira lo que se apunta desde el plan.
    with_bone: bool = False


class OutEstimateIn(BaseModel):
    """Lo que comiste fuera, contado con tus palabras, y si llevaba aceite o
    salsa: es lo que una foto no ve y lo que más se equivoca al estimar."""

    description: str = Field(min_length=1, max_length=500)
    hidden_fat: bool


class VoiceLineOut(BaseModel):
    """Una línea dictada, con qué casa y cuánto. **No escribe nada**."""

    text: str
    status: Literal["chosen", "ambiguous", "missing"]
    food: "DraftFoodOut | None" = None
    candidates: list["DraftFoodOut"] = Field(default_factory=list)
    # `None`: no se sabe todavía (falta elegir, o falta el peso de una unidad).
    grams: float | None = None
    measure: str | None = None
    measure_count: float | None = None
    # Los gramos son una ración que propuso el modelo: se apuntan como estimado.
    estimated: bool = False
    # «¿Cuánto pesa un huevo?»: label, count y suggested_grams (del modelo).
    unit_question: dict | None = None


class VoiceOut(BaseModel):
    """Lo que oyó el modelo y las líneas casadas. 'unreadable' | 'quota' | 'busy'
    (el modelo saturado o caído: no es que no se te entienda)."""

    transcript: str = ""
    lines: list[VoiceLineOut] = Field(default_factory=list)
    refusal: str | None = None
    quota_scope: str | None = None


class VoiceEntryIn(BaseModel):
    """Una línea confirmada en el modal: gramos o una medida casera."""

    food_id: int
    grams: float | None = Field(default=None, gt=0, le=5000)
    measure: Measure | None = None
    quantity: float = Field(default=1, gt=0, le=100)
    # Gramos que propuso el modelo y nadie pesó: se guardan como «estimated».
    estimated: bool = False

    @model_validator(mode="after")
    def _one_amount(self) -> "VoiceEntryIn":
        if (self.grams is None) == (self.measure is None):
            raise ValueError("send grams or measure, exactly one")
        return self


class VoiceTextIn(BaseModel):
    """Una frase escrita en vez de dicha («Apuntar lo que has escrito»)."""

    text: str = Field(min_length=1, max_length=500)


class VoiceBatchIn(BaseModel):
    """Todo lo del modal, de una vez: o entra todo o no entra nada."""

    entries: list[VoiceEntryIn] = Field(min_length=1, max_length=20)
    meal_slot: MealSlot | None = None
    logged_at: datetime | None = None


class OutEstimateOut(BaseModel):
    """Las líneas que el modelo leyó, casadas con alimentos. **No escribe nada**:
    es la pantalla de revisión la que decide qué se guarda."""

    lines: list["DraftLineOut"] = Field(default_factory=list)
    # Las líneas de aceite que el modelo puso y Fitit quitó porque lo frito ya
    # trae la grasa de freírlo (`cooking.fat_left_out`, 2026-12-08). Su texto.
    fat_left_out: list[str] = Field(default_factory=list)
    # 'unreadable' | 'quota', como al leer un plan.
    refusal: str | None = None
    quota_scope: str | None = None


class TicketOut(BaseModel):
    """Las líneas de comida de un ticket, casadas con alimentos. **No escribe
    nada**: lo leído pasa por revisión."""

    lines: list["DraftLineOut"] = Field(default_factory=list)
    # 'unreadable' | 'quota', como al leer un plan.
    refusal: str | None = None
    quota_scope: str | None = None


class PantryIn(BaseModel):
    """Lo revisado del ticket. `week_start`, la semana con cuya lista se compara
    la compra; `date`, el día de la compra (ausente, hoy)."""

    items: list[OutItemIn] = Field(min_length=1)
    week_start: Date | None = None
    date: Date | None = None


class PantrySavedOut(BaseModel):
    """Cuántos alimentos se guardaron y cómo fue la compra contra la lista.
    `in_list` y `off_list` a `None` si esa semana no tiene lista."""

    saved: int
    in_list: int | None = None
    off_list: int | None = None
    missing: list[str] = Field(default_factory=list)


class PantryItemOut(BaseModel):
    food_id: int
    name: str
    grams: float
    bought_on: Date


class PlanEntryReplan(BaseModel):
    """Cambiar lo que el plan dice que vas a comer en un hueco que no ha pasado.

    No es `swapped`: ese es «hoy comí otra cosa» y escribe el diario. Esto no
    escribe nada; la fila sigue por confirmar, ahora con otro plato.
    """

    dish_id: int
    # El día alimentario del móvil (`foodDayIso()`), igual que `GET /food-log`.
    # Ausente significa el de ahora en el servidor.
    date: Date | None = None


class PlanEntryItems(BaseModel):
    """Lo que lleva una comida del plan después de cambiarla (#563): todas sus
    líneas, no sólo las tocadas. Ni la receta ni el diario se enteran."""

    items: list[OutItemIn] = Field(min_length=1, max_length=60)
    # Cómo se llama ahora («Contramuslo, arroz y judía verde»); sin él, el del plato.
    name: str | None = Field(default=None, min_length=1, max_length=160)
    # El día alimentario del móvil, como en `PlanEntryReplan`.
    date: Date | None = None


class PlanSlotAheadOut(BaseModel):
    id: int
    log_date: Date
    slot: MealSlot
    dish_id: int | None
    dish_name: str


class PlanAheadOut(BaseModel):
    """Los huecos de esta semana a los que todavía se puede llevar un plato.

    Sin plan, `has_plan` es falso y `entries` va vacía: no es un error, es lo
    que hay que decir («esta semana no tiene plan»).
    """

    week_start: Date
    has_plan: bool
    entries: list[PlanSlotAheadOut] = Field(default_factory=list)


class SlotAdherenceOut(BaseModel):
    slot: MealSlot
    followed: int = 0
    decided: int = 0


class AdherenceOut(BaseModel):
    """Cómo fue la semana, en **dos** métricas, porque ninguna sola sirve.

    Cambiar pollo por pavo es 100 % en la nutricional y 0 % en la literal;
    comerte el plan entero más media tarta es 100 % en la literal y un desastre
    en la nutricional. La que se enseña es la nutricional; la literal es para
    diagnosticar **qué comida se te rompe**.

    Y una tercera cosa que no es una métrica: lo que todavía no ha pasado. A las
    10:00 la cena no está incumplida, está por llegar — así que ni cuenta a
    favor ni en contra, igual que un nutriente que nadie midió no es un cero.
    """

    week_start: Date
    # Nutricional, sobre los días **cerrados** de la semana. Medir a media
    # mañana diría 15 % y no sería verdad: sería la hora que es.
    days: int = 0
    eaten_kcal: float | None = None
    planned_kcal: float | None = None
    # Si lo comido cae dentro de la banda de lo planificado. `None` cuando no
    # hay con qué compararlo.
    within_tolerance: bool | None = None
    # Literal, sobre la semana entera.
    followed: int = 0
    decided: int = 0
    # Días que pasaron sin que dijeras nada. No son incumplidos: son callados,
    # y se cuentan aparte para que la cifra de arriba no mienta por omisión.
    silent: int = 0
    pending: int = 0
    by_slot: list[SlotAdherenceOut] = Field(default_factory=list)
    # Dónde se cae el plan. `None` mientras no haya bastante como para decirlo:
    # un solo fallo no es un patrón.
    weakest_slot: MealSlot | None = None
    weakest_missed: int = 0


class DishIdeasIn(BaseModel):
    """Para qué alimento, y si hay que buscar otra vez aunque haya guardadas."""

    food_id: int
    # «Otras ideas»: la única forma de volver a gastar cuota con algo guardado.
    more: bool = False


class DishIdeaOut(BaseModel):
    """Una receta de la web. **No es un plato**: no tiene ingredientes ni cifras."""

    id: int
    name: str
    url: str
    method: str | None = None
    minutes: int | None = None
    created_at: datetime | None = None
    # Encontrada en esta misma petición. Sólo puede serlo con `more`.
    new: bool = False
    # Tu plato hecho con ella, si la has guardado. Por persona: la idea es de
    # todos, el plato no.
    dish_id: int | None = None
    # Su nombre, que puede no ser el de la idea. `None` si no la has guardado.
    dish_name: str | None = None


class DishIdeasOut(BaseModel):
    """Lo guardado para ese alimento, lo más nuevo primero, y cómo fue buscar.

    Siempre 200, igual que `DishGenerateOut`: sin cuota lo guardado se sigue
    viendo —es para lo que se guardó— y sólo cambia qué se dice debajo.
    """

    ideas: list[DishIdeaOut] = Field(default_factory=list)
    new_count: int = 0
    # 'off' | 'quota' | 'unavailable' | 'unusable'
    refusal: str | None = None
    # 'minute' | 'day' cuando `refusal` es 'quota'.
    quota_scope: str | None = None
    # Cuándo se guardó la búsqueda más reciente. `None` si no hay nada guardado.
    stored_at: datetime | None = None


class DraftFoodOut(BaseModel):
    id: int
    name: str


class DraftLineOut(BaseModel):
    """Una línea de la receta tal como la publica la página, y con qué casa.

    Nada se decide aquí por la persona: «chosen» es una propuesta que se puede
    cambiar, «ambiguous» pregunta y «missing» lo dice. Ningún alimento se da
    de alta desde una línea.
    """

    # Lo que dice la página, sin tocar.
    text: str
    quantity: float | None = None
    unit: str | None = None
    # Gramos de la receta entera, si la línea los da («500 gr»). `None` en «2
    # huevos»: tiene cantidad y no tiene peso. NULL no es 0.
    recipe_grams: float | None = None
    # Gramos en **una** ración (`gramos_por_racion`). `None` si faltan los
    # gramos de la línea o las raciones de la receta.
    grams: float | None = None
    status: Literal["chosen", "ambiguous", "missing"]
    food: DraftFoodOut | None = None
    # Hasta tres, del más probable al menos. Vacía con «missing».
    candidates: list[DraftFoodOut] = Field(default_factory=list)


class ImportedDishOut(BaseModel):
    """Un plato leído de un PDF de plan, sin guardar.

    `existing` es que ya tienes un plato con ese nombre (plegado), y entonces
    no trae líneas: lo que cuenta es el tuyo. `new` trae las líneas del
    documento casadas con alimentos, igual que el borrador de una idea.
    """

    name: str
    slots: list[MealSlot] = Field(default_factory=list)
    status: Literal["new", "existing"]
    dish_id: int | None = None
    lines: list[DraftLineOut] = Field(default_factory=list)


class ImportedSlotOut(BaseModel):
    # Lunes es 0.
    day: int = Field(ge=0, le=6)
    slot: MealSlot
    # Posición del plato en `PlanImportOut.dishes`.
    dish: int


class PlanImportOut(BaseModel):
    """Lo que se leyó de un PDF de plan. **No escribe nada.**

    Siempre 200 cuando hubo a quién preguntar, como la etiqueta: un PDF que no
    se lee es algo que se le dice a quien lo subió, no un error del servidor.
    """

    dishes: list[ImportedDishOut] = Field(default_factory=list)
    week: list[ImportedSlotOut] = Field(default_factory=list)
    # 'unreadable' | 'quota'
    refusal: str | None = None
    # 'minute' | 'day', con `refusal=quota`.
    quota_scope: str | None = None


class PlanTextIn(BaseModel):
    # Un plan semanal en JSON son unos pocos KB; 200 000 caracteres es un tope
    # contra pegar cualquier cosa, no un límite que un plan vaya a rozar.
    text: str = Field(min_length=1, max_length=200_000)


class PautaDishIn(BaseModel):
    """Un plato de lo revisado: uno tuyo (`dish_id`) o uno nuevo con sus
    ingredientes ya casados con alimentos."""

    name: str = Field(min_length=1, max_length=160)
    slots: list[MealSlot] = Field(default_factory=list)
    dish_id: int | None = None
    ingredients: list[DishIngredientIn] = Field(default_factory=list)


class PautaSlotIn(BaseModel):
    day: int = Field(ge=0, le=6)
    slot: MealSlot
    # Posición del plato en `PautaSaveIn.dishes`.
    dish: int = Field(ge=0)


class PautaSaveIn(BaseModel):
    # Desde qué semana vale. Se lleva a su lunes.
    week_start: Date
    dishes: list[PautaDishIn] = Field(default_factory=list)
    week: list[PautaSlotIn] = Field(default_factory=list)


class PautaSaveOut(BaseModel):
    pauta_id: int
    active_from: Date
    # El id de cada plato, en el orden en que llegaron.
    dish_ids: list[int] = Field(default_factory=list)


class DishDraftOut(BaseModel):
    """Una idea abierta como plato, sin guardar.

    Siempre 200, como las ideas: una página sin receta o que no contesta es
    algo que se le dice a quien está delante, no un error del servidor.
    """

    idea_id: int
    name: str
    url: str
    # El modo de la idea, si es uno de los del repertorio.
    method: DishMethod | None = None
    # Las raciones con las que están calculados los gramos: las pedidas, o las
    # que publica la página. `None` = nadie lo ha dicho, y se pregunta.
    servings: float | None = None
    servings_published: bool = False
    lines: list[DraftLineOut] = Field(default_factory=list)
    # 'no_recipe_data' | 'unreachable'
    refusal: str | None = None
    # Tu plato hecho con esta idea, si ya la guardaste.
    dish_id: int | None = None


class ShoppingItemOut(BaseModel):
    """Un artículo de la lista: lo que hay que comprar de un alimento en la semana."""

    food_id: int
    name: str
    brand: str | None = None
    # Gramos de compra: con el hueso dentro si el alimento lo lleva.
    grams: float
    # Envases enteros, si se sabe en cuántos gramos se vende. `None`: al peso.
    packs: int | None = None
    package_grams: float | None = None
    # Dónde se compra, si has dicho dónde compras (`app/shops.py`).
    shop: str | None = None


class ShoppingAisleOut(BaseModel):
    name: str
    items: list[ShoppingItemOut]


class ShoppingToTaskiIn(BaseModel):
    """Lo que se deja fuera del envío: lo marcado «Lo tengo», que sólo sabe el móvil."""

    skip_food_ids: list[int] = []


class ShoppingToTaskiOut(BaseModel):
    # Lo que se ha añadido, y lo que no porque Taski ya lo tenía pendiente.
    added: int
    already: int


class ShoppingListOut(BaseModel):
    """La semana planificada, sumada como se compra y agrupada por pasillo."""

    week_start: Date
    aisles: list[ShoppingAisleOut]
    # Tus tiendas, la principal delante: el orden en que se enseñan.
    shops: list[str] = []
