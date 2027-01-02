from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    or_,
    event,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    # Null for an account that only ever signs in with Google: there is no
    # password to hash, and a placeholder hash would be a password nobody set.
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Deliberately not writable over HTTP. Linking a Google sign-in to an
    # existing account keys off this column, so an address the user merely
    # typed at registration would be a way into somebody else's history.
    email: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)
    # Google's stable per-account id (`sub`). Survives the user renaming
    # themselves or changing their Gmail address, which the email does not.
    google_sub: Mapped[str | None] = mapped_column(
        String(255), unique=True, index=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Un objetivo diario, fijo por usuario y no por día: cuánto y (de proteína)
    # cuánto quieres comer. `NULL` es «todavía no lo has fijado», no cero — igual
    # que un nutriente sin medir en `foods`, la ausencia no es una medida.
    objetivo_kcal: Mapped[float | None] = mapped_column(Float, nullable=True)
    objetivo_proteina: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Grasa e hidratos entran por la misma puerta, y por un motivo de pantalla:
    # la cabecera de Comida pinta lo que **falta** de cada macro, y sin objetivo
    # no hay nada que faltar. Una barra sin meta no mide nada.
    #
    # No hay objetivo de fibra: la cabecera no la pinta, y una columna que nada
    # lee es una que se acaba llenando de cifras que nadie mira.
    objetivo_grasa: Mapped[float | None] = mapped_column(Float, nullable=True)
    objetivo_hidratos: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Lo que hace falta para que las kcal dejen de teclearse: qué quieres que le
    # pase a tu cuerpo, y lo mínimo sobre él para poder estimar el gasto
    # mientras no haya historial con el que medirlo.
    #
    # Todo nullable, y no es pereza: una app que no sabe tu altura no debe
    # inventarse una media. Sin estos datos `targets.py` dice qué le falta en
    # vez de estimar a ciegas.
    goal: Mapped[str | None] = mapped_column(String(12), nullable=True)  # cut|maintain|gain
    goal_rate: Mapped[float | None] = mapped_column(Float, nullable=True)  # kg por semana
    height_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    birth_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sex: Mapped[str | None] = mapped_column(String(8), nullable=True)  # male|female
    # La meta de pasos diaria que enseña el widget de Android («8.432 / 10.000»).
    # `NULL` es «no la has fijado», no cero — Health Connect se lee en el
    # teléfono; aquí sólo se guarda el número contra el que comparar.
    steps_goal: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # El plan: a qué peso quieres llegar, y desde dónde y cuándo arrancó. El
    # inicio lo escribe `accept` y lo borra cambiar de meta u objetivo —es otro
    # plan—; `NULL` es «aún no hay plan», no «empezó el día cero».
    goal_weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    plan_started_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    plan_start_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    # La ficha: lo que un chat apunta de ti en la primera consulta —horarios, lo
    # que no comes, dónde fallas—. Vive aquí y no en la memoria de un chat para
    # que cualquiera te conozca sin volver a preguntar (docs/mcp-diseno.md §9).
    # Texto libre: Fitit la guarda y la devuelve, no calcula con ella. `NULL` es
    # que no hay ficha.
    profile_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Dónde compras, en orden y con la principal delante (`app/shops.py`). `NULL`
    # es que nunca lo has dicho, y entonces lo dice tu diario; la lista vacía es
    # «en ninguna en particular», que es una respuesta.
    shops: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    # A la pregunta del principio dijiste «Ahora no» (#566): no se repite. Aparte de
    # `shops` porque no es «en ninguna»: el diario sigue pudiendo decirlo.
    shops_asked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # El día de la semana en que la app pregunta «¿apuntaste todo?» (`weekday()`
    # de Python: lunes 0 … domingo 6). NOT NULL a propósito: no es un dato del
    # cuerpo que pueda faltar, es una preferencia con valor por defecto.
    review_weekday: Mapped[int] = mapped_column(Integer, default=6, server_default="6")


class Exercise(Base):
    __tablename__ = "exercises"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_exercises_user_id_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    muscle_group: Mapped[str | None] = mapped_column(String(60), nullable=True)
    # The one thing worth remembering about how you do this lift — the grip, the
    # seat height, the shoulder that complains. It hangs off the exercise, not
    # off a set, because it is true of every session and you want it in front of
    # you before the first rep, not buried in last week's log.
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # "strength" (weight × reps) or "cardio" (duration + optional distance).
    kind: Mapped[str] = mapped_column(
        String(16), default="strength", server_default="strength", nullable=False
    )

    sets: Mapped[list["SetEntry"]] = relationship(back_populates="exercise")


class Day(Base):
    """A calendar date of training that groups one or more workouts."""

    __tablename__ = "days"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_days_user_id_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Newest first, matching the day feed itself (Day.date.desc()). The workout
    # you're still in is the one you want at the top of the screen, not the one
    # you finished this morning. Spec: tests/features/newest_first.feature
    workouts: Mapped[list["Workout"]] = relationship(
        back_populates="day",
        cascade="all, delete-orphan",
        order_by="Workout.id.desc()",
    )


class Workout(Base):
    __tablename__ = "workouts"

    id: Mapped[int] = mapped_column(primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("days.id", ondelete="CASCADE"), index=True)
    name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Por dónde entró: 'chat' para lo que apuntó el MCP (#427). NULL es «no
    # consta», que es lo que vale para todo el histórico: no se le inventa
    # un origen que nadie registró.
    source: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # Lo que duró, dicho por ti (#519). Manda sobre lo que miden sus series; NULL
    # es «no lo dijiste», y entonces se mide (`session_length.workout_seconds`).
    stated_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)

    day: Mapped["Day"] = relationship(back_populates="workouts")
    sets: Mapped[list["SetEntry"]] = relationship(
        back_populates="workout",
        cascade="all, delete-orphan",
        order_by="SetEntry.set_index",
    )
    blocks: Mapped[list["ActivityBlock"]] = relationship(
        back_populates="workout",
        cascade="all, delete-orphan",
        order_by="ActivityBlock.position",
    )


class ActivityBlock(Base):
    """Un tramo de una sesión contado en resumen: «15 min andando a 5–5,5 km/h».

    Cuelga de un `Workout` como las series, y no las sustituye ni las imita: no
    tiene repeticiones ni cargas porque nadie las dijo. Una sesión puede tener
    bloques, series o las dos cosas; cuando tiene bloques, son ellos los que
    dicen su tiempo y las series son el detalle (docs/actividad.md §3).

    La duración es un rango en segundos (`min == max` si se dijo un número) y
    `duration_exact` distingue «15 min» de «unos 15». Todo lo demás es nulo
    cuando nadie lo dijo: desconocido, nunca cero. Contrato: `app/activity.py`.
    """

    __tablename__ = "activity_blocks"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('strength', 'walk', 'run', 'cardio')", name="ck_activity_blocks_kind"
        ),
        CheckConstraint(
            "duration_min_s > 0 AND duration_max_s >= duration_min_s",
            name="ck_activity_blocks_duration",
        ),
        CheckConstraint(
            "(speed_min_kmh IS NULL) = (speed_max_kmh IS NULL)",
            name="ck_activity_blocks_speed_pair",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workout_id: Mapped[int] = mapped_column(
        ForeignKey("workouts.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(16))
    label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    duration_min_s: Mapped[int] = mapped_column(Integer)
    duration_max_s: Mapped[int] = mapped_column(Integer)
    duration_exact: Mapped[bool] = mapped_column(Boolean)
    speed_min_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)
    speed_max_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    incline_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    intensity: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # ¿Contó el móvil los pasos de este tramo? NULL: no se sabe (#431 lo trata
    # como solapamiento posible, no como «no»).
    in_step_count: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )

    workout: Mapped["Workout"] = relationship(back_populates="blocks")


class ActivityChange(Base):
    """Un cambio en una sesión de actividad: alta, corrección o retirada (#427).

    Como `FoodChange`: lo escriben las puertas que tocan bloques y nada más, y
    nunca se reescribe. `before`/`after` son los bloques en JSON tal como
    quedaron (`before` nulo al dar de alta, `after` nulo al retirar), así que
    una corrección se puede leer y deshacer sin haber perdido nada.
    `workout_id` pasa a NULL si la sesión se borra: el rastro se queda.
    """

    __tablename__ = "activity_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    workout_id: Mapped[int | None] = mapped_column(
        ForeignKey("workouts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(12))
    channel: Mapped[str] = mapped_column(String(8))
    mcp_operation_id: Mapped[int | None] = mapped_column(
        ForeignKey("mcp_operations.id", ondelete="SET NULL"), nullable=True
    )
    before: Mapped[str | None] = mapped_column(Text, nullable=True)
    after: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


class SetEntry(Base):
    __tablename__ = "sets"

    id: Mapped[int] = mapped_column(primary_key=True)
    workout_id: Mapped[int] = mapped_column(
        ForeignKey("workouts.id", ondelete="CASCADE"), index=True
    )
    exercise_id: Mapped[int] = mapped_column(ForeignKey("exercises.id"), index=True)
    set_index: Mapped[int] = mapped_column(Integer)
    # Strength metrics (null for cardio sets). `weight` is kilos — there is no
    # other unit, so there is nothing to record alongside it and nothing to
    # convert. It used to carry `unit` + a canonical `weight_kg` beside it; both
    # went with the kg/lb toggle they existed to serve.
    reps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weight: Mapped[float | None] = mapped_column(Float, nullable=True)
    rpe: Mapped[float | None] = mapped_column(Float, nullable=True)
    note: Mapped[str | None] = mapped_column(String(280), nullable=True)
    # Cardio metrics (null for strength sets).
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    distance: Mapped[float | None] = mapped_column(Float, nullable=True)  # kilometres
    # The workout carries the date, the set carries the moment — it's what
    # separates a tight five-set block from one spread over an hour.
    #
    # Both defaults on purpose. Sessions run with expire_on_commit=False, so a
    # server_default alone is never read back after INSERT and the API would
    # answer created_at: null for the set it just wrote. The Python default
    # populates the object; the server default still covers rows inserted
    # outside the ORM (migrations, manual SQL).
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    # The id the phone stamped on the set when it was logged, so a retry from an
    # offline queue is recognised instead of logged twice. Null for sets from a
    # client that sends none — and NULLs never collide under the unique index,
    # so two such sets stay two sets. Spec: tests/features/log_set.feature
    client_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Por dónde entró: 'chat' para lo que apuntó el MCP (#441), 'typed' para lo
    # que escribiste o dictaste en la app (#519). NULL es «no consta»: el marcador
    # y todo el histórico. Las dos primeras se cuentan a toro pasado y no tienen
    # un momento que medir, así que no cronometran la sesión (`timing_moments`).
    # Las del chat son lo único que `correct_sets` puede tocar.
    source: Mapped[str | None] = mapped_column(String(8), nullable=True)

    __table_args__ = (
        Index("uq_sets_workout_client_id", "workout_id", "client_id", unique=True),
    )

    workout: Mapped["Workout"] = relationship(back_populates="sets")
    exercise: Mapped["Exercise"] = relationship(back_populates="sets")


class Food(Base):
    """An item you can put in the diary — a CIQUAL row, or one you typed.

    `user_id` is null for the shared catalogue (CIQUAL, and later Open Food
    Facts): those rows are reference data, not somebody's belongings, and
    duplicating three thousand of them per account would be storing the same
    measurement over and over. A food you created yourself carries your id, is
    only ever yours, and is the only kind you are allowed to correct.
    """

    __tablename__ = "foods"
    # La clave de procedencia, y lo que hace idempotente el import de CIQUAL:
    # un `alim_code` es un alimento, ejecutar el import dos veces actualiza en
    # vez de duplicar. Los alimentos manuales llevan `source_ref` a NULL y no
    # chocan entre sí — Postgres y SQLite tratan cada NULL como distinto.
    __table_args__ = (
        UniqueConstraint("source", "source_ref", name="uq_foods_source_source_ref"),
        # Por usuario y no global, que es donde este esquema se separa del que
        # el plan escribió cuando esto era una app de un solo usuario. Un EAN
        # identifica el mismo producto para todo el mundo, pero el alimento que
        # lo lleva es de quien lo dio de alta: con una clave global, el segundo
        # en escanear un Actimel chocaría contra la fila del primero.
        #
        # Los NULL no chocan entre sí ni en Postgres ni en SQLite, así que los
        # alimentos sin código —CIQUAL entero— caben sin estorbar.
        UniqueConstraint("user_id", "barcode", name="uq_foods_user_barcode"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(160))
    # Accent-stripped, lowercased, whitespace-collapsed — the key the search
    # box matches on. Stored rather than computed per query because there is no
    # portable SQL for it: Postgres would need `unaccent` and SQLite has
    # nothing. Same reasoning, and the same folding function, as exercise names
    # (see app/naming.py).
    name_folded: Mapped[str] = mapped_column(String(160), index=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Plegada, y por el mismo motivo que `name_folded`: sin forma portable de
    # quitar acentos en SQL, buscar "dia" no encontraría un yogur de "Día". La
    # marca es la mitad de cómo recuerdas un producto envasado —"el de
    # Hacendado"—, así que tiene que entrar en la búsqueda igual que el nombre.
    brand_folded: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    # El código de barras del envase, cuando lo tiene. Es lo que hace que la
    # segunda vez que escaneas el mismo yogur no se le pregunte a nadie: se
    # busca aquí, se encuentra, y no hay ni red ni modelo de por medio.
    #
    # Columna y no tabla aparte: un alimento es un producto y un producto lleva
    # un código. Si algún día hicieran falta dos EAN para el mismo alimento —el
    # mismo yogur en pack de 4 y de 8—, esto se promueve a tabla sin perder
    # nada por el camino.
    barcode: Mapped[str | None] = mapped_column(String(14), index=True, nullable=True)
    # 'ciqual' | 'off' | 'manual' | 'fdc' | 'chat'
    source: Mapped[str] = mapped_column(String(16), default="manual", server_default="manual")
    source_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 'available' (the European convention CIQUAL uses, fibre counted apart) or
    # 'by_difference' (the US one, fibre inside the carbohydrate figure). Two
    # numbers that mean different things must not be added together silently.
    carb_convention: Mapped[str] = mapped_column(
        String(16), default="available", server_default="available"
    )
    # Every one of these is nullable on purpose. Null is "nobody measured it",
    # which a zero would misreport as "measured, and there is none".
    kcal_100g: Mapped[float | None] = mapped_column(Float, nullable=True)
    protein_100g: Mapped[float | None] = mapped_column(Float, nullable=True)
    fat_100g: Mapped[float | None] = mapped_column(Float, nullable=True)
    carbs_100g: Mapped[float | None] = mapped_column(Float, nullable=True)
    fiber_100g: Mapped[float | None] = mapped_column(Float, nullable=True)
    # True when `kcal_100g` is not a measurement but Atwater over the macros —
    # CIQUAL rows that carry no energy figure (see scripts/ciqual.py). An
    # estimate may fill the gap; it may not pass itself off as a measurement.
    kcal_estimated: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    # Everything CIQUAL carries beyond the five macros, as a JSON object.
    nutrients_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Qué % del peso en crudo, tal cual se compra, es hueso (o espina, o
    # cabeza): 30 en unos muslos. NULL es «nadie lo ha dicho», y entonces
    # manda la tabla de `app/refuse.py`; 0 es «no lleva hueso». Sólo lo escribe
    # quien es dueño del alimento, a mano o pesando el hueso que sobró.
    refuse_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Cuántos gramos trae el envase con el que se vende («500 g», «4 × 125 g» son
    # 500). Lo trae Open Food Facts en `quantity`; sirve para que la lista de la
    # compra hable en envases. NULL es «no se sabe»: entonces se compra al peso.
    package_grams: Mapped[float | None] = mapped_column(Float, nullable=True)
    # A qué se refieren las kcal: 'edible' (la parte que se come), 'as_sold'
    # (el producto con su hueso) o 'unknown'. NULL es que nadie lo ha dicho, y
    # entonces se supone (`refuse.hueso_de`) — y la suposición no se guarda.
    kcal_basis: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # A qué parte del envase se refieren las cifras por 100 g (#413): 'net' (el
    # contenido tal cual, con su líquido) o 'drained' (el producto escurrido).
    # NULL es que nadie lo ha dicho, y entonces un formato con peso escurrido no
    # se usa para pasar «medio bote» a gramos: neto y escurrido no se mezclan
    # (`app/packages.py`). No es procedencia de nutrientes: dice de qué peso son.
    package_basis: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # La clasificación de CIQUAL, en códigos. `0201` es verdura, `0203`
    # legumbre, `0202` tubérculo — el mapa a familias vive en
    # `app/food_groups.py`. Nullable porque hay 45 filas de CIQUAL sin grupo y
    # porque ningún alimento que des de alta a mano lo trae: eso es **sin
    # clasificar**, nunca «no es verdura».
    group_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    subgroup_code: Mapped[str | None] = mapped_column(String(8), index=True, nullable=True)
    is_recipe: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Hidden from search without breaking the entries that point at it.
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Dado de alta por un chat (`source = 'chat'`) con cifras que buscó él: se
    # apunta ya, pero queda marcado hasta que lo revises en la app (confirmar o
    # corregir). Es la frontera de «dato interpretado» de CLAUDE.md, movida de
    # antes del alta a después: el chat no espera, y nada lo da por bueno solo.
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # De dónde salen las cifras de un alimento que trajo un chat: la URL o
    # «etiqueta del envase». Sin ella no se da de alta (docs/mcp-diseno.md §8).
    source_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Qué clase de fuente es `source_note`: 'off' (Open Food Facts por el
    # código), 'label' (la etiqueta del envase), 'brand' (la web de la marca) o
    # 'supermarket' (la del súper). Valen más las cifras del producto que las que
    # se encuentran sobre él (2026-12-06). Nulo: nadie lo dijo — lo tecleado en la
    # app y el catálogo, que ya lleva su origen en `source`.
    source_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # La identidad de producto (docs/identidad-producto.md, 2026-12-08). Todo
    # nulo a propósito: NULL es «nadie lo ha dicho», nunca «no tiene».
    # - `manufacturer`: quien lo fabrica, cuando no es la marca (un Hacendado lo
    #   fabrica otro). Casi siempre desconocido.
    # - `retailer`: el súper que lo vende, escrito. El de una marca blanca se
    #   deduce al leer (`product_identity.retailer_of`) y no se guarda.
    # - `variant`: lo que separa dos productos de mismo nombre y marca («natural»,
    #   «con fresa», «lonchas finas»). Dos variantes nunca se funden al buscar.
    # - `state`: 'raw' | 'cooked' | 'cold_cut'. Escrito manda; si no, se deduce
    #   del grupo de CIQUAL y del nombre, y se dice que es deducido.
    manufacturer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    retailer: Mapped[str | None] = mapped_column(String(60), nullable=True)
    # Plegado, como `brand_folded`: «dia» tiene que encontrar «Día».
    retailer_folded: Mapped[str | None] = mapped_column(String(60), nullable=True)
    variant: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(12), nullable=True)
    # La trazabilidad de las cifras (docs/trazabilidad-catalogo.md, #412). Todo
    # nulo a propósito, y nada lo rellena a toro pasado: una fila de antes se lee
    # como «no se sabe», nunca como verificada.
    # - `nutrient_basis`: '100g' | '100ml'. Las columnas se llaman `_100g`, pero
    #   en una bebida de Open Food Facts las cifras son por 100 ml. NULL: nadie
    #   lo dijo (CIQUAL es siempre por 100 g, y eso se dice al leer).
    # - `verified_at`: cuándo alguien dio las cifras por buenas — tú en un
    #   formulario, tu «vale» en el chat, «Confirmar» o una corrección — o Fitit
    #   las leyó de Open Food Facts por el código de barras.
    # - `verified_by`: 'user' (una persona) | 'barcode' (identificado por su
    #   código, sin que nadie las mirara).
    nutrient_basis: Mapped[str | None] = mapped_column(String(8), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # La llamada MCP que lo dio de alta: qué chat fue.
    mcp_operation_id: Mapped[int | None] = mapped_column(
        ForeignKey("mcp_operations.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    aliases: Mapped[list["FoodAlias"]] = relationship(
        back_populates="food", cascade="all, delete-orphan"
    )
    portions: Mapped[list["Portion"]] = relationship(
        back_populates="food", cascade="all, delete-orphan", order_by="Portion.id"
    )
    # Los formatos con que se vende (#413). `selectin`: los lee toda respuesta
    # que describe un alimento (`FoodOut`, el chat), y así ninguna consulta tiene
    # que acordarse de pedirlos.
    packages: Mapped[list["FoodPackage"]] = relationship(
        back_populates="food",
        cascade="all, delete-orphan",
        order_by="FoodPackage.id",
        lazy="selectin",
    )


@event.listens_for(Food, "init")
def _food_starts_without_packages(target, args, kwargs):
    # Un alimento recién creado no tiene formatos hasta que alguien los da: así
    # leerlos no va a la base (en async, una carga perezosa revienta).
    kwargs.setdefault("packages", [])


class FoodPackage(Base):
    """Un formato comercial de un alimento: cómo se vende (#413).

    «Garbanzos cocidos, bote de 400 g, 240 g escurridos»; «yogur, pack de 4 ×
    125 g»; «refresco, lata de 330 ml». Es del alimento, como sus cifras: lo
    escriben las mismas puertas (`POST`/`PATCH /foods`, `create_food`), y el del
    catálogo sólo los imports. Tus medidas de casa no son esto: van en
    `portions` con tu `user_id`.

    Todo nulo a propósito: NULL es «nadie lo ha dicho», y una regla que necesita
    el dato y no lo tiene deja la línea pendiente en vez de suponerlo
    (`app/packages.py`, docs/formatos-comerciales.md).
    """

    __tablename__ = "food_packages"

    id: Mapped[int] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), index=True)
    # Cómo se llama el envase, si alguien lo dijo: «bote», «lata», «pack 4».
    label: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # El contenido neto y en qué: 'g' (masa) o 'ml' (volumen). Un volumen no se
    # pasa a gramos: haría falta una densidad que nadie ha dado.
    net_quantity: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_unit: Mapped[str | None] = mapped_column(String(2), nullable=True)
    # El peso escurrido de la etiqueta, en gramos. Sólo vale si las cifras del
    # alimento son del producto escurrido (`foods.package_basis = 'drained'`).
    drained_grams: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Cuántas unidades trae (4 yogures). NULL: no se sabe, o no va por unidades.
    units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # De dónde salió: el vocabulario de `foods.source_kind` ('off', 'label',
    # 'brand', 'supermarket'). NULL: nadie lo dijo.
    source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Lo confirmaste tú. NULL: no se sabe. Con fuente o confirmado, lo que se
    # apunte con él es una cantidad cierta; sin ninguna de las dos, no se sabe.
    confirmed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # El peso de una unidad tal como lo **declara** la etiqueta o la ficha (#417).
    # No es el medio de dividir el envase entre `units`: ese se calcula y no se
    # guarda. NULL: nadie lo declaró.
    unit_grams: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Dónde se leyó el formato, para poder comprobarlo: la URL de la ficha,
    # «etiqueta de la bolsa». NULL: nadie lo dijo.
    reference: Mapped[str | None] = mapped_column(String(300), nullable=True)

    food: Mapped["Food"] = relationship(back_populates="packages")


def visible_foods(user_id: int):
    """Las filas de `foods` que existen para este usuario.

    El catálogo compartido más lo tuyo, sin lo archivado. Vive aquí y no en un
    router porque los dos la necesitan —el catálogo para buscar, el diario para
    no dejarte registrar un alimento que retiraste— y dos copias de esta regla
    es como `food_log` acabó pudiendo escribir contra filas que la búsqueda ya
    no enseñaba.
    """
    return (Food.archived.is_(False)) & (or_(Food.user_id.is_(None), Food.user_id == user_id))


class FoodChange(Base):
    """Un cambio en un alimento tuyo: cuándo, por dónde, qué y con qué fuente (#412).

    Lo escriben las tres puertas que cambian un alimento —darlo de alta
    (`add_food`), corregirlo (`fix_food`) y confirmarlo— y nada más; nunca se
    reescribe ni se borra a mano. `changes` es un objeto JSON `{campo: [antes,
    después]}` con sólo lo que cambió; al dar de alta, `antes` es `null`.
    `channel`: 'app' o 'chat' (y entonces `mcp_operation_id` dice qué llamada).
    `source_note`/`source_kind`: la fuente de las cifras tal como quedó.
    `redone_entries`: cuántas entradas rehízo una corrección de un provisional.
    El catálogo compartido no tiene historial: lo escriben los imports.
    """

    __tablename__ = "food_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    action: Mapped[str] = mapped_column(String(12))
    channel: Mapped[str] = mapped_column(String(8))
    mcp_operation_id: Mapped[int | None] = mapped_column(
        ForeignKey("mcp_operations.id", ondelete="SET NULL"), nullable=True
    )
    changes: Mapped[str] = mapped_column(Text)
    source_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    source_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    redone_entries: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FoodAlias(Base):
    """Another name the same food answers to — "judías", "alubias", "habichuelas"."""

    __tablename__ = "food_aliases"

    id: Mapped[int] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(160))
    alias_folded: Mapped[str] = mapped_column(String(160), index=True)

    food: Mapped["Food"] = relationship(back_populates="aliases")


class Portion(Base):
    """A household measure — "rebanada", "unidad mediana", "cazo".

    The point of the whole table is that logging one slice of bread should not
    make you weigh it.
    """

    __tablename__ = "portions"

    id: Mapped[int] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(60))
    grams: Mapped[float] = mapped_column(Float)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # De quién es la ración. `NULL`: del alimento, la ve quien ve el alimento (las
    # de siempre). Con valor: tuya sobre un alimento cualquiera, también del
    # catálogo, que no se puede editar — «un huevo pesa 60 g» es tu dato, no el
    # de CIQUAL (docs/registro-por-voz.md). Nadie más la ve.
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    # Quién puso el peso (#411, `app/quantity.py`): 'declared' (tú), 'estimated'
    # (el chat, `measure_grams`) o 'package' (el envase, #413). `NULL` es que
    # nadie lo apuntó: las de antes y las del alimento. No es «cierta».
    provenance: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # La confirmaste o recalibraste. `NULL`: no se sabe. Sólo un acto tuyo la
    # pone a True (`mark_portion_confirmed`); reutilizarla no la confirma.
    confirmed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    food: Mapped["Food"] = relationship(back_populates="portions")

    @property
    def estimated(self) -> bool | None:
        """Si su peso es una estimación (`quantity.portion_estimated`)."""
        from .quantity import portion_estimated

        return portion_estimated(self)


def visible_portions(food: "Food", user_id: int) -> list[Portion]:
    """Las raciones de `food` que existen para ti: las del alimento y las tuyas.

    `Food.portions` las trae todas, las de cualquiera; nada fuera de aquí debería
    leerla sin pasar por esto."""
    return [p for p in food.portions if p.user_id is None or p.user_id == user_id]


class LogEntry(Base):
    """One thing eaten, with its nutrients frozen at the moment it was recorded.

    The macro columns are a copy, not a reference, and that is the design: a
    food corrected next March must not rewrite what last September's total said.
    Nothing recomputes them from `foods` — see app/nutrition.py.
    """

    __tablename__ = "log_entries"
    # Every read of the diary is "this user, this day", so that is the index.
    __table_args__ = (Index("idx_log_entries_user_date", "user_id", "log_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # The instant, stored UTC (SQLite hands it back naive; every moment here is
    # UTC, same convention as sets).
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The food day it belongs to: 04:00 → 04:00 on the clock the client sent.
    # Derived once, on write, because the offset that decided it is not
    # recoverable from a UTC timestamp afterwards.
    log_date: Mapped[date] = mapped_column(Date)
    meal_slot: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Nullable, and deliberately not cascading: deleting a food you no longer
    # buy must not delete the fortnight you ate it. The snapshot below is what
    # keeps the row readable once the pointer is gone.
    food_id: Mapped[int | None] = mapped_column(
        ForeignKey("foods.id", ondelete="SET NULL"), index=True, nullable=True
    )
    food_name_snapshot: Mapped[str] = mapped_column(String(160))
    grams: Mapped[float] = mapped_column(Float)
    # FROZEN. Never recalculated from `foods`.
    kcal: Mapped[float | None] = mapped_column(Float, nullable=True)
    protein: Mapped[float | None] = mapped_column(Float, nullable=True)
    fat: Mapped[float | None] = mapped_column(Float, nullable=True)
    carbs: Mapped[float | None] = mapped_column(Float, nullable=True)
    fiber: Mapped[float | None] = mapped_column(Float, nullable=True)
    nutrients_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Cuando `grams` se pesó con hueso y los nutrientes salen de la carne: los
    # gramos que se comen de verdad. Congelado como lo demás. NULL es que
    # `grams` ya era lo que se come (o que las kcal ya contaban el hueso).
    edible_grams: Mapped[float | None] = mapped_column(Float, nullable=True)
    # De qué plato salió esta entrada, cuando salió de uno. No cascadea y no
    # manda: los macros ya están congelados arriba y la fila se lee igual sin
    # él. Sirve para una sola cosa, que es agrupar en pantalla las cinco filas
    # de unas lentejas bajo el nombre del plato.
    dish_id: Mapped[int | None] = mapped_column(
        ForeignKey("dishes.id", ondelete="SET NULL"), index=True, nullable=True
    )
    # El plato al que pertenece en el diario (#503): las tomas de unas lentejas
    # comparten `group_id` y cada una repite el nombre y las raciones que se
    # apuntaron. Congelados como las macros: renombrar el plato no los toca, y
    # el − / + de raciones reescala lo congelado de cada toma. Cambiar una toma
    # de comida la saca del grupo. `NULL` en los tres: no es de ningún plato
    # (o se apuntó antes de esto).
    group_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    group_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    group_servings: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Apuntada con una medida casera: «2 cdas». `grams` ya lleva lo que pesan
    # según `nutrition.MEDIDAS`, y las macros salen de ahí como siempre; esto
    # sólo recuerda lo que hiciste, para enseñarlo y repetirlo. `NULL` en las
    # dos es que se pesó en gramos (docs/medidas-caseras.md).
    measure: Mapped[str | None] = mapped_column(String(8), nullable=True)
    measure_count: Mapped[float | None] = mapped_column(Float, nullable=True)
    # La talla de esa toma (#475): 'small' | 'large' (`nutrition.TALLAS`). `NULL`
    # es la normal, la que pesa la medida. Sólo con `measure`.
    measure_size: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # 'manual' | 'barcode' | 'template' | 'repeat' | 'voice' | 'dish' — kept from day one
    # so that, a month in, "how much do I actually use the voice parser?" is a
    # query rather than a guess.
    entry_source: Mapped[str] = mapped_column(String(16), default="manual", server_default="manual")
    # De dónde salió la cantidad (#411, `app/quantity.py`): 'declared' |
    # 'estimated' | 'portion' | 'standard' | 'usual' | 'package' (#413). `NULL`
    # es que no se sabe. Congelada como las macros.
    quantity_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Si la cantidad es una estimación: True, False (cierta) o `NULL` (no se
    # sabe). Con True, `entry_source` es además 'estimated', la marca que ya
    # leen la app y el MCP. Es incertidumbre de cantidad: los nutrientes
    # desconocidos siguen siendo `NULL` aparte.
    quantity_estimated: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Cómo se pesaron los gramos: 'raw' | 'cooked' (#414, `app/cooking.py`).
    # Es de la entrada, no del alimento: el estado del producto es de #409.
    # `NULL`: nadie lo dijo. Nunca se convierte entre los dos.
    weight_basis: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # Los mililitros dichos, cuando la cantidad fue un volumen («10 ml de
    # aceite»): `grams` sale de ellos con una densidad documentada
    # (`nutrition.gramos_de_volumen`). Congelado; `NULL` si no fue un volumen.
    volume_ml: Mapped[float | None] = mapped_column(Float, nullable=True)
    # La llamada MCP que la apuntó (`entry_source = 'mcp'`). Es lo que deja a un
    # chat deshacer lo suyo y nada más: ni lo apuntado en la app ni lo de otro
    # cliente (docs/mcp-diseno.md §4).
    mcp_operation_id: Mapped[int | None] = mapped_column(
        ForeignKey("mcp_operations.id", ondelete="SET NULL"), index=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


class BodyWeight(Base):
    """Lo que pesas un día, y sólo eso.

    Una fila por día y por usuario: la báscula no acumula, mide. Pesarte dos
    veces el mismo día reescribe la cifra del día en vez de añadir una segunda,
    porque las dos son medidas del mismo hecho y la buena es la última.

    `measured_on` es una fecha civil, no un instante, y **no pasa por
    `food_log_date()`**: el corte de las 04:00 es del diario de comida, donde
    una cena de la 01:00 pertenece al día anterior. Aplicarlo aquí haría que
    pesarte de madrugada contara para ayer, que no significa nada — una pesada
    no tiene hora útil.

    No hay columna nullable que valga: si no te pesaste, no hay fila. La
    ausencia es ausencia, y quien la lea tiene que tratarla como desconocida y
    no como un cero (ver `app/weight.py`).
    """

    __tablename__ = "body_weights"
    __table_args__ = (
        UniqueConstraint("user_id", "measured_on", name="uq_body_weights_user_day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    measured_on: Mapped[date] = mapped_column(Date, index=True)
    kg: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DailySteps(Base):
    """Los pasos de un día, tal como los cuenta el móvil.

    Una fila por día y por usuario. La cuenta la lleva Health Connect y la app
    de Android la sube; el servidor no suma nada. Como el recuento crece a lo
    largo del día, una lectura posterior del mismo día es la más completa y
    escribe encima de la anterior (`PUT /steps`).

    `date` es un día civil, el que dice el teléfono, y **no pasa por
    `food_log_date()`**: por lo mismo que `BodyWeight.measured_on`, el corte de
    las 04:00 es del diario de comida. Los pasos de la 01:00 son de ese día.

    Un día sin fila es desconocido — la pantalla imprime `—`. Nadie sintetiza
    filas con 0: un cero aquí es un cero que el móvil midió.
    """

    __tablename__ = "daily_steps"
    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_daily_steps_user_day"),
        CheckConstraint("steps >= 0", name="ck_daily_steps_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date)
    steps: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Dish(Base):
    """Un plato: lo que de verdad te comes.

    Un plato **no es un alimento** y no vive en `foods`. La diferencia no es de
    forma —los dos tienen nombre y macros— sino de procedencia: un alimento es
    una medida (CIQUAL, una etiqueta, un código de barras) y un plato es una
    combinación tuya de medidas. Colarlos en el catálogo llenaría la búsqueda de
    cosas que no son alimentos y dejaría a `POST /foods` de ser la única puerta
    que es.

    `basis` dice **cómo lo pesas**, que es la decisión que sin tomar hace mentir
    a un plan entero: un filete pierde en torno a un cuarto de su peso al
    cocinarse. No hay conversión automática entre las dos bases y es a
    propósito: si el plato habla en cocinado, sus ingredientes tienen que ser
    filas de catálogo medidas en cocinado — CIQUAL trae las dos. Convertir sin
    un factor de merma con fuente sería inventarse la cifra.

    Un plato no se borra: se corrige. Igual que un alimento, y por lo mismo —
    hay entradas congeladas apuntándolo, y las habrá de planes.
    """

    __tablename__ = "dishes"
    __table_args__ = (
        UniqueConstraint("user_id", "name_folded", name="uq_dishes_user_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # NOT NULL, al revés que en `foods`: no hay catálogo compartido de platos.
    # Una receta es de quien la cocina.
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    # Plegado con `fold_exercise_name()`, igual que alimentos y ejercicios.
    # Nada de FTS5: no existe ni en Postgres ni en el SQLite de los tests.
    name_folded: Mapped[str] = mapped_column(String(160), index=True)
    # 'air_fryer' | 'plancha' | 'horno' | 'sarten' | 'cocido' | 'crudo'. Nullable
    # porque hay platos que no se cocinan.
    method: Mapped[str | None] = mapped_column(String(24), nullable=True)
    # 'raw' | 'cooked'. NOT NULL: un plato que no dice cómo se pesa es un plato
    # que miente a medias.
    basis: Mapped[str] = mapped_column(String(8), default="raw", server_default="raw")
    servings: Mapped[float] = mapped_column(Float, default=1, server_default="1")
    # Huecos en los que sirve, separados por comas. NULL es «no lo has dicho»,
    # y se lee como «vale para cualquiera»: el repertorio que ya existe no lo
    # declaró, y negárselo lo dejaría fuera del plan entero.
    slots: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # «Aquí no»: las comidas en las que dijiste que no va, separadas por comas.
    # Aparte de `slots` porque no es lo mismo no haberlo dicho que haber dicho
    # que no: esto es lo que se le recuerda al modelo para que no vuelva.
    not_slots: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Un guiso es lo que es —450 kcal y punto— y no aporta ajuste (§39). El
    # resto del día compensa. Sin esto, exigir que todo plato sea ajustable
    # manda al generador hacia platos de báscula.
    is_block: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # La idea de la que salió, si salió de una. En el plato y no en la idea: la
    # idea es de todos y el plato es tuyo, así que «Guardado» se lee por usuario.
    idea_id: Mapped[int | None] = mapped_column(
        ForeignKey("dish_ideas.id"), nullable=True, index=True
    )
    # 'casa' | 'fuera'. Un sitio donde comes fuera es un plato más, con sus
    # líneas y su cifra por ración (registro sin huecos, fase 3), pero no es
    # algo que cocines: ni sale en tus platos ni lo pone el generador.
    kind: Mapped[str] = mapped_column(String(8), default="casa", server_default="casa")
    # Los gramos los puso un modelo y nadie los ha corregido. Lo que se apunta
    # desde aquí va como `estimated` hasta que lo corrijas.
    estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # De qué receta publicada salió (importar recetas, docs/importar-recetas.md):
    # su URL canónica, la misma para `youtu.be/X` y `watch?v=X`. Es lo que dice
    # que ya la tienes cuando el chat la vuelve a importar.
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    # Los pasos, uno por línea (#530).
    notes: Mapped[str | None] = mapped_column(String(4000), nullable=True)
    # Con qué se cocina, a cuánto y cuánto rato, en orden (`mcp_recipe.Cooking`).
    # NULL es que no se sabe. `method` es otra cosa: una palabra, para el plan.
    cooking_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Los ingredientes que no casaron con ningún alimento, con los gramos del
    # plato entero (`app/pending.py`). No van en `dish_ingredients` porque ahí
    # todo tiene alimento: con uno de éstos, el total del plato es desconocido.
    pending_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    ingredients: Mapped[list["DishIngredient"]] = relationship(
        back_populates="dish",
        cascade="all, delete-orphan",
        order_by="DishIngredient.id",
    )


class Batch(Base):
    """Una olla: un plato cocinado en tanda y pesado al sacarlo del fuego
    (registro sin huecos, fase 5).

    La báscula se saca una vez por tanda. Cada comida es una fracción de la olla
    y lo que se congela es esa fracción de la receta entera
    (`gramos_de_fraccion`). El peso cocinado sólo traduce la fracción a gramos
    de lo que se sirve: las cifras salen de los ingredientes, como siempre.
    """

    __tablename__ = "batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), index=True)
    cooked_grams: Mapped[float] = mapped_column(Float)
    cooked_on: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PantryItem(Base):
    """Algo que hay en casa: una línea revisada de un ticket de la compra
    (registro sin huecos, fase 6.1). Un alimento y lo comprado en gramos, con el
    día de la compra. No se descuenta lo que se come: «en casa» es lo comprado
    hace poco (`EN_CASA`)."""

    __tablename__ = "pantry_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id"))
    grams: Mapped[float] = mapped_column(Float)
    bought_on: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ShoppingRun(Base):
    """La compra de una semana: cuándo se mandó su lista a Taski y cuándo se subió
    el ticket que la cierra (plan v2).

    Va aparte de `plans` a propósito: regenerar la semana borra el plan y crea
    otro, y la compra ya ha pasado — un menú nuevo no la deshace. Una por semana;
    volver a mandar la lista la reabre (`ticket_at` vuelve a `NULL`), porque es
    otra ida a la tienda que también tendrá su ticket.
    """

    __tablename__ = "shopping_runs"
    __table_args__ = (UniqueConstraint("user_id", "week_start", name="uq_shopping_runs_user_week"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    week_start: Mapped[date] = mapped_column(Date)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ticket_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DishIngredient(Base):
    """Un alimento dentro de un plato, en gramos.

    Los gramos son los del plato entero, no los de una ración: dividir por
    raciones es cosa de `nutrition.py`, que es donde vive toda la aritmética.
    """

    __tablename__ = "dish_ingredients"

    id: Mapped[int] = mapped_column(primary_key=True)
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), index=True)
    # Sin `ondelete`: un alimento no se borra en esta app, así que no hay
    # huérfanos que planear. Si algún día los hubiera, el plato tendría que
    # decirlo en vez de quedarse callado sumando de menos.
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id"), index=True)
    grams: Mapped[float] = mapped_column(Float)
    # La banda de lo que el generador puede mover. NULL **no** es un número
    # desconocido: es que nadie ha dicho que este ingrediente se pueda tocar, y
    # sin banda se queda donde la receta lo puso.
    min_grams: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_grams: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Importar recetas: los gramos los dedujo el chat, la fuente no los decía.
    estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # La línea de la receta de la que sale («A good beef ribeye»), para poder
    # corregirla sabiendo qué decía y para medir lo que se estimó mal.
    source_text: Mapped[str | None] = mapped_column(String(200), nullable=True)

    dish: Mapped["Dish"] = relationship(back_populates="ingredients")


class FavoriteFood(Base):
    """Un alimento que marcaste como favorito (#561), tuyo o del catálogo.

    Aparte de `foods` porque el catálogo compartido (`user_id IS NULL`) no es de
    nadie: la marca es de quien la pone, y marcar no escribe en el alimento. Sin
    fila no es favorito; no hay un «no» que guardar.
    """

    __tablename__ = "favorite_foods"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FavoriteDish(Base):
    """Un plato tuyo que marcaste como favorito (#561). Como `FavoriteFood`."""

    __tablename__ = "favorite_dishes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DailyTarget(Base):
    """Lo que tocaba comer **ese día**, congelado.

    En cuanto el objetivo se deriva, congelarlo por día deja de ser opcional.
    `comida-pendiente.md` ya avisaba de que un objetivo del perfil reescribe el
    pasado al cambiarlo; con un número que se mueve solo —porque bajas de peso,
    porque hay más historial— eso pasa de molestia a garantizar un pasado falso:
    la racha de septiembre medida contra el objetivo de diciembre.

    Se escribe una fila por día **la primera vez que ese día se lee**, y nunca
    se reescribe sola. Los días anteriores a esta feature no tienen fila y no se
    les inventa una: no había objetivo congelado, y rellenarlo hacia atrás sería
    exactamente la mentira que esto viene a evitar.

    Sólo kcal. El reparto en macros es de las reglas — otra capa y otra fase.
    """

    __tablename__ = "daily_targets"
    __table_args__ = (
        UniqueConstraint("user_id", "log_date", name="uq_daily_targets_user_day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    log_date: Mapped[date] = mapped_column(Date, index=True)
    kcal: Mapped[float] = mapped_column(Float)
    # 'formula' | 'measured' | 'manual'. Lo que la pantalla necesita para no
    # pintar una estimación con la misma tinta que una medición.
    source: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Phase(Base):
    """Una fase: lo que querías que le pasara a tu cuerpo, desde el día que empezó.

    Bajar, mantener o volumen (`cut` | `maintain` | `gain`, lo mismo que
    `users.goal`, que es siempre la fase actual). Acaba el día antes de que
    empiece la siguiente, así que no guarda fin: un fin guardado podría
    contradecir al inicio de la que viene.

    Cambiar de fase **no reescribe nada**: lo que cada día pedía comer está
    congelado en `daily_targets`, y las cifras de una fase pasada se leen de lo
    que pasó en sus días (`app/phases.py`). Por eso se pueden comparar.
    """

    __tablename__ = "phases"
    __table_args__ = (UniqueConstraint("user_id", "started_on", name="uq_phases_user_start"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    started_on: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class Rule(Base):
    """Una regla que sigues al comer.

    Tres cosas la describen y las tres hacen falta: **ámbito** (`day`, `week`,
    `slot`), **condición** (`training`, `rest`, o ninguna) y **dureza** (`hard`,
    `soft`). Sin ámbito, «verdura» no dice dónde; sin condición, «más hidratos
    los días que entreno» no se puede expresar; y sin dureza, un día normal
    incumpliría siempre y el número dejaría de mirarse.

    `params_json` y no columnas: los seis tipos piden cosas distintas —una banda
    por kilo, un porcentaje, una familia, un modo de cocinado— y seis juegos de
    columnas mayormente nulas describen peor lo que hay. **La garantía la dan
    el validador y los tests, no el esquema**: `app/rules.py` tiene el catálogo
    cerrado y nada llega aquí sin pasar por él.

    **Una regla no se borra: se retira**, poniéndole `active_to`. Cambiar de
    opinión en octubre no puede reescribir cómo se juzgó septiembre — la misma
    razón por la que las entradas del diario congelan sus macros.
    """

    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(24))
    scope: Mapped[str] = mapped_column(String(8))
    # Sólo cuando `scope` es 'slot': desayuno | comida | cena | snack.
    slot: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # 'training' | 'rest' | NULL. NULL es «todos los días», no «ninguno».
    day_condition: Mapped[str | None] = mapped_column(String(12), nullable=True)
    hardness: Mapped[str] = mapped_column(String(4), default="soft", server_default="soft")
    params_json: Mapped[str] = mapped_column(Text)
    active_from: Mapped[date] = mapped_column(Date)
    # NULL es «sigue vigente». Retirarla es ponerle fecha, no borrar la fila.
    active_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Plan(Base):
    """Una semana generada.

    Se guarda **la semilla**, no sólo el resultado: sin ella el plan no se puede
    volver a obtener, y entonces «regenerar con una regla nueva y comparar las
    dos semanas» no existe — sólo habría una semana nueva sin nada con que
    medirla.
    """

    __tablename__ = "plans"
    __table_args__ = (UniqueConstraint("user_id", "week_start", name="uq_plans_user_week"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    seed: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    entries: Mapped[list["PlanEntry"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="PlanEntry.id",
    )


class PlanEntry(Base):
    """Un hueco del plan: qué plato, qué día, y con cuántos gramos.

    `grams_json` **congela** los gramos que el generador resolvió. Volver a
    resolverlos mañana daría otra cifra —el objetivo se mueve con el peso— y
    habrías comido la de hoy: es la misma razón por la que `log_entries` no se
    recalcula desde `foods`.

    `status` es nullable y **NULL es «no dicho», no «saltado»**. Un plan que
    diera por incumplido lo que todavía no ha pasado contaría mal la adherencia
    desde el lunes por la mañana.
    """

    __tablename__ = "plan_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    log_date: Mapped[date] = mapped_column(Date)
    slot: Mapped[str] = mapped_column(String(16))
    # Sin `ondelete`: un plato no se borra en esta app, se corrige. NULL es un
    # hueco de cocina sin rellenar.
    dish_id: Mapped[int | None] = mapped_column(ForeignKey("dishes.id"), nullable=True)
    grams_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # La parte del día que guarda un hueco de cocina (`{"kcal": …, "protein": …}`),
    # congelada como los gramos: es lo que cuenta mientras no tiene plato y a lo
    # que se ajusta el plato que lo rellena. NULL en una comida que nació con plato.
    reserved_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Lo que has cambiado de esta comida (#563): `{"name": …, "items": [{"food_id",
    # "grams", "with_bone"}]}`. Manda sobre el plato y `grams_json`, que se quedan
    # con lo que propuso el plan. NULL es «como la puso el plan».
    changed_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 'done' | 'swapped' | 'skipped' | NULL.
    status: Mapped[str | None] = mapped_column(String(12), nullable=True)
    log_entry_id: Mapped[int | None] = mapped_column(
        ForeignKey("log_entries.id", ondelete="SET NULL"), nullable=True
    )
    # Gramos de hidrato que esta comida ganó (+) o cedió (−) porque ese día se
    # entrenó (`hidrato_del_entreno`). NULL es «no se movió». En cuanto una fila
    # del día lo tiene, el día ya se ajustó y no se vuelve a ajustar.
    carbs_shift: Mapped[float | None] = mapped_column(Float, nullable=True)

    plan: Mapped["Plan"] = relationship(back_populates="entries")


class Pauta(Base):
    """El plan que no genera la app: el del nutricionista, leído de un PDF.

    Fija qué plato va en cada comida de cada día de la semana, y se repite
    cada semana hasta que llega otra. La vigente para una semana es la más
    reciente con `active_from` en o antes de su lunes. No se borra: la
    adherencia de las semanas que vivió se midió contra ella.

    Lo que la pauta no dice —una comida sin plato— lo sigue eligiendo el
    generador. Las cantidades tampoco son suyas: las calcula el ajustador
    contra tu objetivo, igual que en una semana generada.
    """

    __tablename__ = "pautas"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Un lunes: el de la semana en que se subió.
    active_from: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    entries: Mapped[list["PautaEntry"]] = relationship(
        back_populates="pauta",
        cascade="all, delete-orphan",
        order_by="PautaEntry.id",
    )


class PautaEntry(Base):
    __tablename__ = "pauta_entries"
    __table_args__ = (
        UniqueConstraint("pauta_id", "weekday", "slot", name="uq_pauta_entries_slot"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    pauta_id: Mapped[int] = mapped_column(ForeignKey("pautas.id", ondelete="CASCADE"), index=True)
    # Lunes es 0, como `date.weekday()`.
    weekday: Mapped[int] = mapped_column(Integer)
    slot: Mapped[str] = mapped_column(String(16))
    # Sin `ondelete`: un plato no se borra en esta app, se corrige.
    # NULL es un hueco de cocina: la comida guarda su parte del día y el plato
    # se decide más tarde, hablando (docs/mcp-diseno.md §9).
    dish_id: Mapped[int | None] = mapped_column(ForeignKey("dishes.id"), nullable=True)

    pauta: Mapped["Pauta"] = relationship(back_populates="entries")


class DishIdea(Base):
    """Una receta de la web con un alimento dentro. **No es un plato.**

    Es un escaparate: nombre, cómo se hace, cuánto tarda y el enlace a la
    original. Nada de ingredientes ni de cifras — lo que se cocina de verdad
    entra en `dishes` cuando alguien lo guarda, y eso es la fase 2.

    **Se guarda por alimento y sin `user_id`.** Una receta de acelgas no es un
    dato tuyo: lo que buscó otra persona sirve igual, y es cuota que nadie
    vuelve a gastar. Por lo mismo lo que la identifica es el enlace, no cómo la
    llamó el modelo esa vez: la misma receta encontrada dos veces es una idea.
    """

    __tablename__ = "dish_ideas"
    __table_args__ = (UniqueConstraint("food_id", "url", name="uq_dish_ideas_food_url"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # Sin `ondelete`: un alimento no se borra en esta app, se corrige.
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    url: Mapped[str] = mapped_column(String(1000))
    # Texto libre y corto («sartén», «olla», «horno»): es lo que dice la receta,
    # no un modo del repertorio. NULL si no lo dijo.
    method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # NULL si la receta no lo dice. Nunca 0: cero minutos no es «no lo sé».
    minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Lo que publica la página (JSON: `found`, `ingredients`, `servings`,
    # `fetched_at`), leído una vez. NULL = todavía no se ha leído; una página
    # sin receta se guarda con `found: false`, que no es lo mismo.
    recipe_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WeeklyReview(Base):
    """La respuesta a «¿Apuntaste todo lo que comiste?» de una semana.

    El gasto medido supone que lo comido está apuntado; una semana apuntada a
    medias lo hunde. Por eso se pregunta, y una semana contestada «No» deja de
    contar en la medición. `review_date` es el día de revisión; el periodo
    revisado son los siete días **anteriores**, [D−7, D−1].

    `accepted` sólo dice que la propuesta de esa revisión se aceptó tal cual:
    el objetivo lo cambia `POST /targets/accept`, nunca esta fila (decisión 18).
    """

    __tablename__ = "weekly_reviews"
    __table_args__ = (
        UniqueConstraint("user_id", "review_date", name="uq_weekly_reviews_user_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    review_date: Mapped[date] = mapped_column(Date)
    # 'all' | 'most' | 'none'. «Casi todo» cuenta como «Sí»: sólo 'none' excluye.
    answer: Mapped[str] = mapped_column(String(8))
    # Lo que proponía la app con esa respuesta. `NULL` si no pudo proponer nada.
    proposed_kcal: Mapped[float | None] = mapped_column(Float, nullable=True)
    accepted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LlmUsage(Base):
    """Cuántas llamadas al modelo ha hecho una cuenta en un día UTC.

    Lo escribe y lo lee `app/llm_quota.py`, y nada más. Un día sin llamadas no
    tiene fila. Se cuenta el intento, no el éxito: una llamada que el modelo
    rechaza también ha gastado clave.
    """

    __tablename__ = "llm_usage"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    calls: Mapped[int] = mapped_column(Integer)


class ExternalIdentity(Base):
    """Una cuenta de un proveedor de identidad externo vinculada a un usuario de Fitit.

    La identidad es el par `(issuer, subject)` y no el `subject` solo: dos
    emisores pueden repetir un `sub`, y aceptar el de otro emisor abriría el
    diario de alguien que nunca autorizó nada. Hoy el único emisor es Neon Auth,
    que firma los tokens con los que Claude llama a `/mcp`.

    El vínculo es explícito: lo crea `scripts/link_identity.py`, nunca el primer
    acceso. Una cuenta de Neon sin vínculo no ve ningún diario.
    """

    __tablename__ = "external_identities"
    __table_args__ = (UniqueConstraint("issuer", "user_id"),)

    issuer: Mapped[str] = mapped_column(String(255), primary_key=True)
    subject: Mapped[str] = mapped_column(String(255), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))


class McpGrant(Base):
    """Lo que un cliente MCP concreto puede hacer con el diario de un vínculo.

    El permiso es del par vínculo + `client_id` del token, no del vínculo solo:
    la misma cuenta de Neon puede autorizar a varios chats, y conceder algo a
    uno no se lo da a los demás. Es también el consentimiento que el servidor
    puede comprobar: lo que se aceptó en `/consent` lo guarda Neon, que lo
    recuerda por cliente y renueva tokens sin volver a preguntar, así que un
    chat autorizado con un texto anterior no se distingue por su token. Sin
    fila, el cliente no ve nada.

    `access`: `read` (leer el diario y dejar notas) o `write` (además, apuntar y
    deshacer lo suyo). Sólo lo crea, cambia y quita `scripts/link_identity.py`,
    y el servidor lo consulta en cada llamada.
    """

    __tablename__ = "mcp_grants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["issuer", "subject"],
            ["external_identities.issuer", "external_identities.subject"],
            ondelete="CASCADE",
        ),
        CheckConstraint("access IN ('read', 'write')", name="ck_mcp_grants_access"),
    )

    issuer: Mapped[str] = mapped_column(String(255), primary_key=True)
    subject: Mapped[str] = mapped_column(String(255), primary_key=True)
    client_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    access: Mapped[str] = mapped_column(String(8))
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class McpOperation(Base):
    """Una llamada MCP que escribió, con lo que contestó.

    `request_id` lo pone el cliente: si la respuesta se pierde y repite la
    llamada, se le devuelve `result_json` en vez de escribir otra vez. La misma
    clave con otra petición (`request_hash` distinto) se rechaza.
    """

    __tablename__ = "mcp_operations"
    __table_args__ = (UniqueConstraint("user_id", "client_id", "tool", "request_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[str] = mapped_column(String(255))
    tool: Mapped[str] = mapped_column(String(32))
    request_id: Mapped[str] = mapped_column(String(64))
    request_hash: Mapped[str] = mapped_column(String(64))
    result_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class McpFeedback(Base):
    """Lo que un chat no pudo hacer con Fitit, o propone (docs/mcp-diseno.md §5).

    `gap` e `idea` los escribe el modelo; `signal`, el servidor. Un mismo
    tropiezo repetido es una fila con `occurrences`, no muchas: la agrupa
    `fingerprint` mientras no se haya cerrado. Los textos tienen tope y se
    rechazan, no se recortan. Sólo se leen desde la base (Claude Code), nunca por
    el MCP, y lo evaluado se borra a los 90 días de cerrarse.
    """

    __tablename__ = "mcp_feedback"
    # Un solo incidente abierto por huella: dos llamadas a la vez no crean dos.
    __table_args__ = (
        Index(
            "uq_mcp_feedback_open_incident",
            "user_id",
            "fingerprint",
            unique=True,
            postgresql_where=text("status IN ('new', 'accepted')"),
            sqlite_where=text("status IN ('new', 'accepted')"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(8))  # 'gap' | 'idea' | 'signal'
    tool: Mapped[str] = mapped_column(String(32))
    intent: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    example: Mapped[str | None] = mapped_column(String(300), nullable=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    # 'new' → 'accepted' | 'rejected' | 'duplicate' → 'done'
    status: Mapped[str] = mapped_column(String(12), default="new")
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # El intento de importar una receta del que habla la nota, si habla de uno:
    # enlaza la queja con su traza (`recipe_import_attempts`).
    attempt_id: Mapped[str | None] = mapped_column(String(32), nullable=True)


class RecipeImportAttempt(Base):
    """Un intento de importar una receta desde un enlace (docs/importar-recetas.md).

    Lo abre `import_recipe` con lo que pasó paso a paso (`steps_json`) y lo
    cierra `save_dish` con lo que se guardó. Es para ver **dónde** falla una
    importación y si el chat estima bien, no un historial del usuario: sólo
    URLs públicas y recuentos, y se borra a los 90 días.

    Los recuentos del cierre son `NULL` mientras no se ha guardado, y
    `n_changed_by_user` también si no hubo vista previa con la que comparar:
    no haber medido no es haber acertado.
    """

    __tablename__ = "recipe_import_attempts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )
    input_url: Mapped[str] = mapped_column(String(2048))
    canonical_url: Mapped[str | None] = mapped_column(String(2048), nullable=True, index=True)
    kind: Mapped[str | None] = mapped_column(String(8), nullable=True)  # 'youtube' | 'web'
    video_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    steps_json: Mapped[str] = mapped_column(Text, default="[]")
    description_len: Mapped[int | None] = mapped_column(Integer, nullable=True)
    has_ingredient_section: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    links_found: Mapped[int] = mapped_column(Integer, default=0)
    links_tried: Mapped[int] = mapped_column(Integer, default=0)
    jsonld_found: Mapped[int] = mapped_column(Integer, default=0)
    result: Mapped[str] = mapped_column(String(8))  # 'ok' | 'partial' | 'error'
    result_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # La primera `preview_dish` del intento: con qué se compara lo guardado.
    first_preview_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    saved: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dish_id: Mapped[int | None] = mapped_column(
        ForeignKey("dishes.id", ondelete="SET NULL"), nullable=True
    )
    n_ingredients: Mapped[int | None] = mapped_column(Integer, nullable=True)
    n_estimated: Mapped[int | None] = mapped_column(Integer, nullable=True)
    n_from_source: Mapped[int | None] = mapped_column(Integer, nullable=True)
    n_unresolved_first_try: Mapped[int | None] = mapped_column(Integer, nullable=True)
    n_changed_by_user: Mapped[int | None] = mapped_column(Integer, nullable=True)
