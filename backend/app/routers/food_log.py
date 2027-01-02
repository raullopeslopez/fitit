"""The diary: what was eaten, on which food day, and what it adds up to.

Every number written here is frozen at the moment of writing. Correcting a food
afterwards changes the catalogue, never the history — which is the whole reason
the macro columns are copies rather than a join.
"""

import logging
from datetime import UTC, date, datetime, timedelta
from time import perf_counter
from typing import get_args

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..auth import get_current_user
from ..config import settings
from ..db import get_session
from uuid import uuid4

from ..models import (
    Dish,
    Food,
    LogEntry,
    Plan,
    PlanEntry,
    User,
    visible_foods,
    visible_portions,
)
from ..schemas import MealSlot
from ..nutrition import (
    desperdicio_de_sobras,
    dump_nutrients,
    escalar_gramos,
    escalar_nutrientes,
    food_log_date,
    gramos_de_medida,
    gramos_de_otra_medida,
    gramos_de_volumen,
    gramos_comestibles,
    gramos_repartidos,
    restante,
    sumar_nutrientes,
)
from ..cooking import basis_check, basis_hint, density_of
from ..quantity import DECLARED, ESTIMATED, STANDARD, Quantity, from_portion, stamp
from ..recompute import rehacer_entradas
from ..refuse import nutrientes_de_lo_pesado
from ..schemas import (
    BoneIn,
    BoneOut,
    FoodDayOut,
    FoodWeekDayOut,
    GroupRestoreIn,
    GroupServingsIn,
    LogEntryIn,
    LogEntryOut,
    LogEntryPatch,
    EntryRestoreIn,
    MoveIn,
    RecomputeIn,
    RecomputeOut,
    RepeatMealIn,
    RestoreIn,
    SwapIn,
    SlotTotalsOut,
)
from ..routers.targets import frozen_target, read_target
from ..serialization import to_entry_out
from ..shops import shops_of
from ..dish_draft import candidate_foods
from ..food_day import read_food_day, read_food_entries
from ..toma import leer_tomas
from ..gemini import LabelUnreadable, VoiceUnavailable, read_voice, read_voice_text
from ..llm_quota import spend_llm_call
from ..groq import transcribe
from ..schemas import DraftFoodOut, VoiceBatchIn, VoiceLineOut, VoiceOut, VoiceTextIn
from ..voice import Habit, parse_heard, voice_lines
from .foods import FREQUENT_WINDOW_DAYS, _most_repeated
from .ideas import ideas_available

router = APIRouter(prefix="/food-log", tags=["food-log"])
log = logging.getLogger("app.voice")


@router.post("", response_model=LogEntryOut, status_code=status.HTTP_201_CREATED)
async def log_food(
    payload: LogEntryIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> LogEntryOut:
    food = (
        await session.execute(
            select(Food)
            .options(selectinload(Food.portions))
            # `visible_foods` y no un `or_` a mano: la regla de qué alimentos
            # existen para ti es una sola, y esta copia se había quedado sin la
            # mitad que descarta lo archivado — se podía registrar un alimento
            # que la búsqueda ya no enseñaba.
            .where(Food.id == payload.food_id, visible_foods(user_id))
        )
    ).scalar_one_or_none()
    if food is None:
        raise HTTPException(status_code=404, detail="food not found")

    # Pesado crudo y las cifras son de cocinado, o al revés: no se convierte
    # con un factor de cocción inventado (#414, `app/cooking.py`).
    if basis_check(payload.weight_basis, food) == "mismatch":
        raise HTTPException(status_code=422, detail=basis_hint(payload.weight_basis, food))
    grams = _resolve_grams(payload, food, user_id)
    volume_ml = payload.ml
    measure_count = payload.quantity if payload.measure else None
    if payload.split_servings is not None:
        # Tu parte de lo que era para varios: gramos, ml y cucharadas a la vez.
        eaten = payload.eaten_servings or 1
        grams = gramos_repartidos(grams, payload.split_servings, eaten)
        if volume_ml is not None:
            volume_ml = gramos_repartidos(volume_ml, payload.split_servings, eaten)
        if measure_count is not None:
            measure_count = gramos_repartidos(measure_count, payload.split_servings, eaten)
    quantity = _app_quantity(payload, food, user_id)
    # The moment carries the phone's offset, and the offset is what decides
    # which food day a supper lands on. Absent means now.
    moment = payload.logged_at or datetime.now(UTC)
    computed, edible = _pesar(food, grams, payload.with_bone)

    entry = LogEntry(
        user_id=user_id,
        # Stored UTC; the food day was already read off the local clock above.
        logged_at=moment.astimezone(UTC) if moment.tzinfo else moment.replace(tzinfo=UTC),
        log_date=food_log_date(moment),
        meal_slot=payload.meal_slot,
        food_id=food.id,
        # A copy of the name, so the row still reads if the food is deleted.
        food_name_snapshot=food.name,
        grams=grams,
        edible_grams=edible,
        nutrients_json=dump_nutrients(computed.pop("nutrients")),
        entry_source=payload.entry_source,
        measure=payload.measure,
        measure_count=measure_count,
        weight_basis=payload.weight_basis,
        volume_ml=volume_ml,
        **computed,
    )
    stamp(entry, quantity)
    session.add(entry)
    await session.flush()
    await responder_al_plan(session, user_id, entry)
    await session.commit()
    await session.refresh(entry)
    return to_entry_out(entry)


async def responder_al_plan(session: AsyncSession, user_id: int, entry: LogEntry) -> None:
    """Apuntar algo en una comida del plan que no tenía respuesta la responde.

    Una sola fuente (reorganización Comida/Plan, 17 oct): en prod el diario se
    llenaba con «Añadir» y el plan seguía sin decir nada, así que la tira de la
    semana salía «0/4» con el día lleno. No fue el plato del plan —eso es
    «Lo comí», que escribe con `done`—, así que es `swapped`. Lo que ya tenía
    respuesta la conserva, y sin comida no hay fila a la que responder.
    """
    if entry.meal_slot is None:
        return
    fila = (
        await session.execute(
            select(PlanEntry)
            .join(Plan, Plan.id == PlanEntry.plan_id)
            .where(
                Plan.user_id == user_id,
                PlanEntry.log_date == entry.log_date,
                PlanEntry.slot == entry.meal_slot,
                PlanEntry.status.is_(None),
            )
        )
    ).scalars().first()
    if fila is not None:
        fila.status = "swapped"
        fila.log_entry_id = entry.id


# --- La voz (docs/registro-por-voz.md) ------------------------------------------

# Treinta segundos de opus son unos 250 KB; esto deja margen sin dejar que una
# subida cualquiera llegue al modelo, que cobra por lo que oye.
VOICE_MAX_BYTES = 2 * 1024 * 1024


async def get_voice_reader():
    """Quien oye una nota de voz, o `None` si no hay clave. Dependencia para
    que los tests la sustituyan, como `get_meal_estimator`."""
    key = settings.gemini_api_key.get_secret_value()
    if not key:
        return None
    groq_key = settings.groq_api_key.get_secret_value()
    fallback = settings.gemini_fallback_model or None

    async def reader(audio: bytes, mime_type: str) -> dict:
        if not groq_key:
            return await read_voice(
                audio, mime_type=mime_type, api_key=key, model=settings.gemini_model, fallback=fallback
            )
        # Oye Whisper; si falla, lo cuenta él (cuota, saturado) y Gemini ni se toca.
        text = await transcribe(
            audio, mime_type=mime_type, api_key=groq_key, model=settings.groq_stt_model
        )
        if not text:
            return {"transcript": "", "lines": []}
        try:
            crudo = await read_voice_text(text, api_key=key, model=settings.gemini_model, fallback=fallback)
        except LabelUnreadable as exc:
            raise VoiceUnavailable(str(exc), transcript=text, quota=exc.quota, detail=exc.detail) from exc
        # Lo oído es lo de Whisper: que el modelo no lo reescriba.
        return {**(crudo if isinstance(crudo, dict) else {}), "transcript": text}

    return reader


async def get_text_reader():
    """Quien lee una frase escrita, o `None` si no hay clave (comida simple,
    «Apuntar lo que has escrito»). Es la segunda mitad de la voz: lo escrito no
    pasa por Whisper, va directo a quien parte la frase en líneas."""
    key = settings.gemini_api_key.get_secret_value()
    if not key:
        return None
    fallback = settings.gemini_fallback_model or None

    async def reader(text: str) -> dict:
        return await read_voice_text(text, api_key=key, model=settings.gemini_model, fallback=fallback)

    return reader


@router.post("/text", response_model=VoiceOut, dependencies=[Depends(spend_llm_call)])
async def read_text(
    payload: VoiceTextIn,
    reader=Depends(get_text_reader),
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> VoiceOut:
    """Una frase escrita, en líneas casadas con tus alimentos. Igual que la voz,
    **no guarda nada**: lo leído pasa por «Revisa lo que entendí» (CLAUDE.md:
    las cifras de un dato interpretado se revisan antes de entrar)."""
    started = perf_counter()
    text = payload.text.strip()

    def note(outcome: str, **fields) -> None:
        parts = " ".join(f"{k}={v}" for k, v in fields.items() if v not in (None, ""))
        elapsed = round((perf_counter() - started) * 1000)
        log.info("text read: outcome=%s ms=%d %s", outcome, elapsed, parts)

    if reader is None:
        note("not_configured")
        raise HTTPException(status_code=503, detail="la lectura de frases no está configurada")
    try:
        crudo = await reader(text)
    except LabelUnreadable as exc:
        if exc.quota:
            note("quota", scope=exc.quota, detail=exc.detail)
            return VoiceOut(transcript=text, refusal="quota", quota_scope=exc.quota)
        if (exc.detail or "").startswith("5"):
            note("busy", detail=exc.detail)
            return VoiceOut(transcript=text, refusal="busy")
        note("unreadable", detail=exc.detail)
        return VoiceOut(transcript=text, refusal="unreadable")
    # Lo escrito es lo tuyo: que el modelo no lo reescriba.
    crudo = {**(crudo if isinstance(crudo, dict) else {}), "transcript": text}
    return await _voice_out(session, user_id, crudo, note)


@router.post("/voice", response_model=VoiceOut, dependencies=[Depends(spend_llm_call)])
async def hear(
    audio: UploadFile = File(...),
    reader=Depends(get_voice_reader),
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> VoiceOut:
    """Una nota de voz, en líneas casadas con tus alimentos. **No guarda nada**,
    ni el audio: lo oído pasa por «Revisa lo que has dicho» (CLAUDE.md)."""
    started = perf_counter()

    def note(outcome: str, **fields) -> None:
        # Una línea por dictado, como `label read`: sin lo transcrito, que es lo
        # que dijiste y no hace falta para saber qué falló.
        parts = " ".join(f"{k}={v}" for k, v in fields.items() if v not in (None, ""))
        elapsed = round((perf_counter() - started) * 1000)
        log.info("voice heard: outcome=%s ms=%d %s", outcome, elapsed, parts)

    if reader is None:
        note("not_configured")
        raise HTTPException(status_code=503, detail="la voz no está configurada")
    data = await audio.read(VOICE_MAX_BYTES + 1)
    kb = len(data) // 1024
    if len(data) > VOICE_MAX_BYTES:
        note("too_big", kb=kb)
        raise HTTPException(status_code=413, detail="la nota de voz es demasiado larga")
    mime = audio.content_type or "audio/webm"
    try:
        crudo = await reader(data, mime)
    except LabelUnreadable as exc:
        # Si se llegó a oír (Whisper), lo oído viaja con el aviso.
        heard_text = getattr(exc, "transcript", "")
        if exc.quota:
            note("quota", kb=kb, scope=exc.quota, detail=exc.detail)
            return VoiceOut(transcript=heard_text, refusal="quota", quota_scope=exc.quota)
        # Un 5xx es el modelo saturado o caído, no un audio que no se entiende:
        # decir «no he entendido nada» a quien habló claro le hace repetir lo
        # mismo contra un modelo que sigue sin poder (2026-10-16, 503 «high
        # demand» en gemini-3.8-flash).
        if (exc.detail or "").startswith("5"):
            note("busy", kb=kb, mime=mime, heard=bool(heard_text), detail=exc.detail)
            return VoiceOut(transcript=heard_text, refusal="busy")
        note("unreadable", kb=kb, mime=mime, heard=bool(heard_text), detail=exc.detail)
        return VoiceOut(transcript=heard_text, refusal="unreadable")
    return await _voice_out(session, user_id, crudo, note, kb=kb, mime=mime)


async def _voice_out(session: AsyncSession, user_id: int, crudo, note, **campos) -> VoiceOut:
    """Lo oído (o escrito), casado con tus alimentos: lo mismo para la voz y
    para la frase, que sólo se distinguen en cómo llega el texto."""
    transcript, heard = parse_heard(crudo)
    if not heard:
        note("nothing_heard", **campos)
        return VoiceOut(transcript=transcript, refusal="unreadable")

    foods = await candidate_foods(session, user_id, [h.name for h in heard])
    habits = await habits_for(session, user_id, [f.id for f in foods])
    lines = voice_lines(
        heard, foods, user_id, habits, (await shops_of(session, user_id)).names
    )
    note(
        "ok",
        **campos,
        lines=len(lines),
        chosen=sum(1 for line in lines if line.status == "chosen"),
        ambiguous=sum(1 for line in lines if line.status == "ambiguous"),
        missing=sum(1 for line in lines if line.status == "missing"),
    )
    return VoiceOut(
        transcript=transcript,
        lines=[
            VoiceLineOut(
                text=line.text,
                status=line.status,
                food=DraftFoodOut(id=line.food.id, name=line.food.name) if line.food else None,
                candidates=[DraftFoodOut(id=f.id, name=f.name) for f in line.candidates],
                grams=line.grams,
                measure=line.measure,
                measure_count=line.measure_count,
                estimated=line.estimated,
                unit_question=line.unit_question,
            )
            for line in lines
        ],
    )


async def habits_for(session: AsyncSession, user_id: int, food_ids: list[int]) -> dict[int, Habit]:
    """Lo que repites de estos alimentos, con la ventana y la moda de `/frequent`:
    lo que la voz elige sola tiene que ser lo mismo que los frecuentes ofrecen."""
    if not food_ids:
        return {}
    since = date.today() - timedelta(days=FREQUENT_WINDOW_DAYS)
    rows = (
        await session.execute(
            select(LogEntry)
            .where(
                LogEntry.user_id == user_id,
                LogEntry.food_id.in_(food_ids),
                LogEntry.log_date >= since,
            )
            .order_by(LogEntry.logged_at.desc(), LogEntry.id.desc())
        )
    ).scalars()
    by_food: dict[int, list[LogEntry]] = {}
    for row in rows:
        by_food.setdefault(row.food_id, []).append(row)
    habits = {}
    for food_id, entries in by_food.items():
        key = _most_repeated((e.measure, e.measure_count, e.grams) for e in entries)
        measure, count, grams = key
        same = [e for e in entries if (e.measure, e.measure_count, e.grams) == key]
        habits[food_id] = Habit(
            times=len(entries),
            grams=grams,
            measure=measure,
            measure_count=count,
            estimated=_usual_estimated(same),
        )
    return habits


def _usual_estimated(entries: list[LogEntry]) -> bool | None:
    """Si tu cantidad de siempre es una estimación (#411): sí si cada vez lo fue,
    no si alguna vez fue cierta, y si no, no se sabe (lo de antes de #411)."""
    if any(e.quantity_estimated is False for e in entries):
        return False
    if all(e.entry_source == ESTIMATED for e in entries):
        return True
    return None


@router.post("/batch", response_model=list[LogEntryOut], status_code=status.HTTP_201_CREATED)
async def log_batch(
    payload: VoiceBatchIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[LogEntryOut]:
    """Lo confirmado en el modal de la voz, **todo o nada**: si una línea apunta a
    un alimento que no existe para ti, no se escribe ninguna. Van como `voice`,
    salvo las de gramos del modelo, que van como `estimated` para que el diario
    las diga igual que lo de «Comer fuera»."""
    ids = {e.food_id for e in payload.entries}
    foods = {
        f.id: f
        for f in (
            await session.execute(select(Food).where(Food.id.in_(ids), visible_foods(user_id)))
        ).scalars()
    }
    if ids - foods.keys():
        raise HTTPException(status_code=404, detail="food not found")

    moment = payload.logged_at or datetime.now(UTC)
    entries = [
        new_entry(
            foods[item.food_id],
            gramos_de_medida(item.measure, item.quantity, density_of(foods[item.food_id]))
            if item.measure
            else item.grams,
            user_id=user_id,
            moment=moment,
            meal_slot=payload.meal_slot,
            entry_source="estimated" if item.estimated else "voice",
            measure=item.measure,
            measure_count=item.quantity if item.measure else None,
            # El lote no dice de dónde salieron los gramos que no estimó el
            # modelo (dichos, tu costumbre, tu ración): no se sabe.
            quantity=Quantity(ESTIMATED, True)
            if item.estimated
            else Quantity(STANDARD, False)
            if item.measure
            else None,
        )
        for item in payload.entries
    ]
    await add_entries(session, user_id, entries)
    await session.commit()
    for entry in entries:
        await session.refresh(entry)
    return [to_entry_out(e) for e in entries]


def new_entry(
    food: Food,
    grams: float,
    *,
    user_id: int,
    moment: datetime,
    meal_slot: str | None,
    entry_source: str,
    measure: str | None = None,
    measure_count: float | None = None,
    quantity: Quantity | None = None,
    with_bone: bool = False,
) -> LogEntry:
    """Una entrada del diario con las cifras congeladas de `food`; con
    `with_bone`, descontando lo que no se come.

    La comparten el lote de la voz y el MCP: el día sale del reloj de `moment`
    (`food_log_date`) y se guarda en UTC, como en `log_food`.
    """
    computed, edible = _pesar(food, grams, with_bone)
    entry = LogEntry(
        user_id=user_id,
        logged_at=moment.astimezone(UTC) if moment.tzinfo else moment.replace(tzinfo=UTC),
        log_date=food_log_date(moment),
        meal_slot=meal_slot,
        food_id=food.id,
        food_name_snapshot=food.name,
        grams=grams,
        edible_grams=edible,
        nutrients_json=dump_nutrients(computed.pop("nutrients")),
        entry_source=entry_source,
        measure=measure,
        measure_count=measure_count,
        **computed,
    )
    if quantity is not None:
        stamp(entry, quantity)
    return entry


def sin_cifras(
    name: str,
    grams: float,
    *,
    user_id: int,
    moment: datetime,
    meal_slot: str | None,
    entry_source: str,
    **_,
) -> LogEntry:
    """Una entrada de algo que Fitit no reconoce (#530): su nombre, sus gramos y
    ninguna cifra. Desconocidas, no cero."""
    return LogEntry(
        user_id=user_id,
        logged_at=moment.astimezone(UTC) if moment.tzinfo else moment.replace(tzinfo=UTC),
        log_date=food_log_date(moment),
        meal_slot=meal_slot,
        food_name_snapshot=name,
        grams=grams,
        entry_source=entry_source,
    )


async def add_entries(session: AsyncSession, user_id: int, entries: list[LogEntry]) -> None:
    """Las añade y el plan se entera (van todas a la misma comida). Sin commit."""
    session.add_all(entries)
    await session.flush()
    if entries:
        await responder_al_plan(session, user_id, entries[0])


# Lo que se contesta cuando se pesa con hueso un alimento del que no se sabe si
# sus kcal lo cuentan. La pantalla no debería llegar aquí —pregunta antes—,
# pero un cliente que no pregunte tiene que enterarse de qué falta.
NO_SE_SABE_EL_HUESO = (
    "no se sabe si las kcal de este alimento son con hueso o de la parte comestible: "
    "dilo en el alimento antes de pesarlo con hueso"
)


def _pesar(food: Food, grams: float, with_bone: bool) -> tuple[dict, float | None]:
    try:
        return nutrientes_de_lo_pesado(food, grams, with_bone)
    except ValueError:
        raise HTTPException(status_code=422, detail=NO_SE_SABE_EL_HUESO) from None


def _app_quantity(payload: LogEntryIn, food: Food, user_id: int) -> Quantity:
    """De dónde sale la cantidad de lo que apuntas en la app (#411).

    Con una ración, lo que diga la ración: una que estimó el chat sigue siendo
    estimación aunque la elijas tú. Con una medida de cocina, su tamaño
    estándar. Con gramos que tecleas (`manual`, `barcode`), los dices tú; los
    que llegan ya puestos de otra entrada (`repeat`, `template`) no se sabe de
    dónde salieron, y lo que no se sabe no se da por cierto."""
    if payload.entry_source == "estimated":
        return Quantity(ESTIMATED, True)
    if payload.portion_id is not None:
        portion = next(p for p in visible_portions(food, user_id) if p.id == payload.portion_id)
        return from_portion(portion)
    if payload.measure is not None:
        return Quantity(STANDARD, False)
    if payload.entry_source in ("manual", "barcode"):
        return Quantity(DECLARED, False)
    return Quantity(None, None)


def _resolve_grams(payload: LogEntryIn, food: Food, user_id: int) -> float:
    """Grams, from whichever of the two ways the client asked.

    "Dos rebanadas" is the point of the portions table: it is the amount you
    actually know, and converting it here means the diary never asks you to
    weigh bread.
    """
    if payload.portion_id is not None:
        portion = next((p for p in visible_portions(food, user_id) if p.id == payload.portion_id), None)
        if portion is None:
            raise HTTPException(status_code=404, detail="portion not found for this food")
        return round(portion.grams * payload.quantity, 2)
    if payload.measure is not None:
        # «2 cdas»: sus ml, por la densidad del alimento si la tiene (aceite).
        return gramos_de_medida(payload.measure, payload.quantity, density_of(food))
    if payload.ml is not None:
        # Sólo con una densidad documentada (#414): sin ella no es agua.
        grams = gramos_de_volumen(payload.ml, density_of(food))
        if grams is None:
            raise HTTPException(
                status_code=422,
                detail=f'no documented density for "{food.name}": millilitres turn into grams '
                "only for cooking oils; send grams",
            )
        return grams
    if payload.grams is None:
        raise HTTPException(
            status_code=422, detail="grams, portion_id, measure or ml is required"
        )
    return payload.grams


@router.get("", response_model=FoodDayOut)
async def get_food_day(
    date_: date | None = Query(default=None, alias="date"),
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> FoodDayOut:
    """One food day, with its totals. Defaults to the day you are in now."""
    log_date = date_ or food_log_date(datetime.now(UTC))
    entries, totals, unknown = await read_food_day(session, user_id, log_date)
    user = await session.get(User, user_id)
    kcal_del_dia = await frozen_target(session, user_id, log_date, user.objetivo_kcal)
    tomas = await leer_tomas(session, (e.food_id for e in entries))
    platos = await _nombres_de_plato(session, user_id, entries)
    return FoodDayOut(
        date=log_date,
        entries=[_con_plato(_con_toma(to_entry_out(e), tomas), platos) for e in entries],
        provisional_food_ids=await _provisional_food_ids(session, user_id, entries),
        totals=totals,
        unknown=unknown,
        by_slot=_by_slot(entries),
        # El objetivo del día, congelado la primera vez que el día se lee. En
        # cuanto la cifra se deriva —y se mueve sola porque bajas de peso o
        # porque hay más historial—, leerla del perfil reescribiría el pasado.
        target_kcal=kcal_del_dia,
        target_protein=user.objetivo_proteina,
        target_fat=user.objetivo_grasa,
        target_carbs=user.objetivo_hidratos,
        remaining_kcal=restante(kcal_del_dia, totals["kcal"]),
        remaining_protein=restante(user.objetivo_proteina, totals["protein"]),
        remaining_fat=restante(user.objetivo_grasa, totals["fat"]),
        remaining_carbs=restante(user.objetivo_hidratos, totals["carbs"]),
        label_reading=bool(settings.gemini_api_key.get_secret_value()),
        dish_ideas=ideas_available(),
        goal=user.goal,
    )


async def _nombres_de_plato(session: AsyncSession, user_id: int, entries) -> dict[int, str]:
    """El nombre **de hoy** de los platos de lo apuntado sin grupo (#503): lo
    de Tus platos de antes del cambio, que no congeló el suyo."""
    ids = {e.dish_id for e in entries if e.dish_id is not None and e.group_id is None}
    if not ids:
        return {}
    rows = await session.execute(
        select(Dish.id, Dish.name).where(Dish.id.in_(ids), Dish.user_id == user_id)
    )
    return dict(rows.all())


def _con_plato(out: LogEntryOut, platos: dict[int, str]) -> LogEntryOut:
    """Sin grupo y con plato: el nombre de hoy del plato y raciones nulas."""
    if out.group_id is None and out.dish_id in platos:
        out.group_name = platos[out.dish_id]
    return out


def _con_toma(out: LogEntryOut, tomas) -> LogEntryOut:
    """La entrada con su nombre corto y su familia (`app/toma.py`)."""
    if out.food_id in tomas:
        out.short_name, out.familia = tomas[out.food_id]
    return out


@router.get("/week", response_model=list[FoodWeekDayOut])
async def get_food_week(
    end: date | None = Query(default=None),
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[FoodWeekDayOut]:
    """Los siete días que acaban en `end` (hoy, si no se dice): lo comido
    contra el objetivo de cada día, para la tira de la semana del diseño nuevo.

    Sólo lee: el objetivo de un día se lee como lo diría `frozen_target`, sin
    congelar nada (lo congela leer ese día, no verlo en la tira).
    """
    last = end or food_log_date(datetime.now(UTC))
    first = last - timedelta(days=6)
    by_day = await read_food_entries(session, user_id, first, last)
    user = await session.get(User, user_id)
    out = []
    for offset in range(7):
        day = first + timedelta(days=offset)
        totals, _ = sumar_nutrientes(by_day.get(day, []))
        out.append(
            FoodWeekDayOut(
                date=day,
                kcal=totals["kcal"],
                target_kcal=await read_target(session, user_id, day, user.objetivo_kcal),
            )
        )
    return out


# Las cinco comidas, en el orden en que se comen y con el montón sin asignar al
# final. Es el mismo orden que la pantalla dibuja, y sale de `MealSlot` para que
# añadir una comida sea un sitio y no tres.
SLOT_ORDER: tuple[str | None, ...] = (*get_args(MealSlot), None)


def _by_slot(entries) -> list[SlotTotalsOut]:
    """Un subtotal por comida, **incluidas las vacías**.

    Salen todas para que la pantalla pueda dibujar un raíl que todavía no tiene
    nada sin sumar por su cuenta: una comida vacía suma `null`, no 0, y esa
    regla vive en `sumar_nutrientes` y en ningún otro sitio.
    """
    out = []
    for slot in SLOT_ORDER:
        totals, unknown = sumar_nutrientes([e for e in entries if (e.meal_slot or None) == slot])
        out.append(SlotTotalsOut(slot=slot, totals=totals, unknown=unknown))
    return out


async def _provisional_food_ids(session: AsyncSession, user_id: int, entries) -> list[int]:
    """Los alimentos del día que trajo un chat y nadie ha revisado todavía.

    Aparte de cada entrada a propósito: la entrada congela, y esto es del
    alimento **ahora** — al confirmarlo deja de salir en todos los días a la vez.
    """
    ids = {e.food_id for e in entries if e.food_id is not None}
    if not ids:
        return []
    rows = await session.scalars(
        select(Food.id).where(
            Food.id.in_(ids), Food.user_id == user_id, Food.needs_review.is_(True)
        )
    )
    return sorted(rows)


@router.post("/recompute", response_model=RecomputeOut)
async def recompute_day(
    payload: RecomputeIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> RecomputeOut:
    """Vuelve a aplicar un alimento corregido a lo registrado de **un** día.

    La única excepción a que `log_entries` congela, y por eso está aquí sola,
    con nombre propio y sin que nada la llame por su cuenta.

    Existe porque la regla del congelado no distinguía dos casos que no son el
    mismo. Si el alimento **cambió** —otra receta, una medición mejor—, lo de
    marzo estaba bien entonces y recalcularlo reescribiría un mes ya cerrado:
    eso es lo que el congelado protege y sigue protegiendo. Pero si el alimento
    estaba **mal tecleado**, no hubo ningún día en que esa cifra fuera cierta, y
    congelarla es conservar el error. Corregir el alimento es justo lo que hace
    alguien que acaba de darse cuenta de lo segundo.

    Dos cosas la mantienen a raya, y las dos son deliberadas:

    - **Sólo un día**, el que se está mirando. El alcance es lo único que separa
      «arreglo lo de hoy» de «un dedo equivocado me cambia el trimestre».
    - **Sólo cuando alguien lo pide.** Guardar una corrección no dispara esto;
      la pantalla ofrece y se puede decir que no, y decir que no deja el diario
      exactamente como estaba.

    La aritmética sigue siendo la de siempre (`calcular_nutrientes`, en
    `nutrition.py`), aplicada a los gramos que cada entrada ya tenía: esto
    re-lee el alimento, no re-pesa la entrada.
    """
    food = (
        await session.execute(
            select(Food).where(Food.id == payload.food_id, visible_foods(user_id))
        )
    ).scalar_one_or_none()
    if food is None:
        raise HTTPException(status_code=404, detail="food not found")

    entries = list(
        (
            await session.execute(
                select(LogEntry).where(
                    LogEntry.user_id == user_id,
                    LogEntry.log_date == payload.date,
                    LogEntry.food_id == food.id,
                )
            )
        )
        .scalars()
        .all()
    )
    updated = rehacer_entradas(food, entries)
    await session.commit()
    return RecomputeOut(updated=updated)


@router.post("/{entry_id}/bone", response_model=BoneOut)
async def weigh_leftover_bone(
    entry_id: int,
    payload: BoneIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> BoneOut:
    """El hueso que sobró en el plato, pesado: el desperdicio de verdad.

    Corrige la entrada —los comestibles pasan a ser lo pesado menos el hueso,
    y los nutrientes se reescalan desde lo congelado, como al repesar— y, si
    el alimento es tuyo, le deja escrito ese desperdicio para la próxima vez.

    El catálogo compartido no se toca: es de todos, y tu muslo de hoy no es la
    media de los muslos. La entrada sí, porque es tuya.

    Sólo para entradas pesadas con hueso cuyas kcal salen de la carne. Con
    kcal «tal cual se vende» el hueso no cambia la cifra, y en una entrada
    pesada sin hueso los gramos ya son la carne: dividir el hueso entre ellos
    daría un desperdicio que no existe.
    """
    entry = await _load_entry(session, entry_id, user_id)
    if entry.edible_grams is None:
        raise HTTPException(status_code=422, detail="esta entrada no se pesó con hueso")
    try:
        refuse = desperdicio_de_sobras(entry.grams, payload.bone_grams)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="el hueso tiene que pesar menos que lo que pesaste",
        ) from None

    food = None
    if entry.food_id is not None:
        food = (
            await session.execute(
                select(Food).where(Food.id == entry.food_id, visible_foods(user_id))
            )
        ).scalar_one_or_none()
    food_updated = food is not None and food.user_id == user_id
    if food_updated:
        food.refuse_pct = refuse

    edible = gramos_comestibles(entry.grams, refuse)
    rescaled = escalar_nutrientes(entry, old_grams=entry.edible_grams, new_grams=edible)
    entry.nutrients_json = dump_nutrients(rescaled.pop("nutrients"))
    for field, value in rescaled.items():
        setattr(entry, field, value)
    entry.edible_grams = edible
    await session.commit()
    await session.refresh(entry)
    return BoneOut(entry=to_entry_out(entry), refuse_pct=refuse, food_updated=food_updated)


@router.patch("/{entry_id}", response_model=LogEntryOut)
async def correct_entry(
    entry_id: int,
    payload: LogEntryPatch,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> LogEntryOut:
    """Re-weigh, re-slot or re-date an entry.

    Changing the grams rescales what was frozen; it does not read the food
    again. Going back to `foods` would quietly adopt any correction made to it
    since, turning "I put 200 g, not 150" into a silent rewrite of the numbers
    you were looking at when you typed it. Moving it in time changes nothing but
    when it happened, for the same reason.
    """
    entry = await _load_entry(session, entry_id, user_id)
    fields = payload.model_dump(exclude_unset=True)
    if counts_measure(fields) and entry.measure is None:
        raise HTTPException(
            status_code=422, detail="esta entrada se pesó en gramos: no tiene medida que contar"
        )
    correct(entry, fields)
    await session.commit()
    await session.refresh(entry)
    return to_entry_out(entry)


def counts_measure(fields: dict) -> bool:
    """Si la corrección cuenta la entrada en su propia medida (#475)."""
    return fields.get("measure_count") is not None or fields.get("measure_size") is not None


def correct(entry: LogEntry, fields: dict) -> None:
    """Repesa, cuenta de nuevo, cambia de comida o de momento una entrada (ver
    `correct_entry`). La comparte `edit_entry` del MCP. `fields` trae sólo lo
    que cambia (`grams`, `measure_count`, `measure_size`, `meal_slot`,
    `logged_at`); contar en la medida pide que la entrada tenga una (lo
    comprueba quien llama). Sin commit."""
    if "meal_slot" in fields:
        if fields["meal_slot"] != entry.meal_slot:
            _leave_dish(entry)
        entry.meal_slot = fields["meal_slot"]
    moment = fields.get("logged_at")
    if moment is not None:
        # El día se deriva del sello con `food_log_date`, la misma regla y el
        # mismo sitio que al escribirla: si el re-fechado tuviera la suya, una
        # entrada movida caería en un día distinto del que caería recién
        # creada a esa misma hora.
        entry.logged_at = moment.astimezone(UTC) if moment.tzinfo else moment.replace(tzinfo=UTC)
        entry.log_date = food_log_date(moment)
    if counts_measure(fields):
        _recount(entry, fields)
        return
    new_grams = fields.get("grams")
    if new_grams is not None and new_grams != entry.grams:
        _rescale(entry, new_grams)
        # Repesada en gramos, ya no es «2 cdas»: lo que hiciste ahora es pesar.
        entry.measure = None
        entry.measure_count = None
        entry.measure_size = None
        # Ni «10 ml» (#414): tampoco es ya un volumen.
        entry.volume_ml = None
        # Y la cantidad la dices tú (#411). Una estimada sigue marcada como la
        # marca la app hasta hoy; el MCP la desmarca él (`_mark_estimate`).
        if entry.entry_source != ESTIMATED:
            stamp(entry, Quantity(DECLARED, False))


def _leave_dish(entry: LogEntry) -> None:
    """Llevar el chorizo a la cena lo saca del plato (#503): en la comida siguen
    las lentejas, y en la cena es una toma suelta. También el `dish_id`, o la
    cena lo agruparía como un plato de antes del cambio, con el nombre del plato
    y un solo ingrediente."""
    entry.dish_id = None
    entry.group_id = None
    entry.group_name = None
    entry.group_servings = None


def _rescale(entry: LogEntry, new_grams: float) -> None:
    """Reescala lo congelado a `new_grams`; no vuelve a leer el alimento."""
    rescaled = escalar_nutrientes(entry, old_grams=entry.grams, new_grams=new_grams)
    entry.nutrients_json = dump_nutrients(rescaled.pop("nutrients"))
    for field, value in rescaled.items():
        setattr(entry, field, value)
    # Pesada con hueso, la parte comestible crece en la misma proporción.
    entry.edible_grams = escalar_gramos(
        entry.edible_grams, old_grams=entry.grams, new_grams=new_grams
    )
    entry.grams = new_grams


def _recount(entry: LogEntry, fields: dict) -> None:
    """«1 cda → 2 cdas» (#475): sigue siendo cucharadas, y cada una pesa lo que
    pesaba en la entrada (`gramos_de_otra_medida`). La talla que no se dice se
    queda; la normal no se guarda. De dónde sale la cantidad no cambia: la
    medida es la misma."""
    count = fields.get("measure_count") or entry.measure_count
    size = fields["measure_size"] if "measure_size" in fields else entry.measure_size
    size = None if size == "normal" else size
    new_grams = gramos_de_otra_medida(
        entry.grams, entry.measure_count, count, entry.measure_size, size
    )
    if new_grams != entry.grams:
        _rescale(entry, new_grams)
    entry.measure_count = count
    entry.measure_size = size


async def _load_group(session: AsyncSession, group_id: str, user_id: int) -> list[LogEntry]:
    entries = (
        await session.execute(
            select(LogEntry)
            .where(LogEntry.user_id == user_id, LogEntry.group_id == group_id)
            .order_by(LogEntry.id)
        )
    ).scalars().all()
    if not entries:
        raise HTTPException(status_code=404, detail="group not found")
    return list(entries)


@router.patch("/groups/{group_id}", response_model=list[LogEntryOut])
async def rescale_group(
    group_id: str,
    payload: GroupServingsIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[LogEntryOut]:
    """Corregir un plato en el diario: el − / + de raciones (#503) o su nombre.

    Las raciones reescalan lo congelado de cada toma, como repesarla
    (`escalar_nutrientes`): ni el plato ni el alimento se vuelven a leer. Parte
    de lo que hay **ahora**, así que un ingrediente que corregiste antes crece
    con su corrección. Una toma contada en su medida sigue en ella («1 cda» →
    «1,5 cdas»).

    El nombre se congela en cada toma, como el que se apuntó. Es el nombre del
    plato **en el diario**: no renombra el de Tus platos, y es el que el chat
    reconoce la próxima vez que lo digas (#504).
    """
    entries = await _load_group(session, group_id, user_id)
    if payload.servings is not None:
        _rescale_group(entries, payload.servings)
    if payload.name is not None:
        for entry in entries:
            entry.group_name = payload.name
    await session.commit()
    for entry in entries:
        await session.refresh(entry)
    return [to_entry_out(e) for e in entries]


def _rescale_group(entries: list[LogEntry], servings: float) -> None:
    antes = entries[0].group_servings
    if antes is None:
        raise HTTPException(status_code=422, detail="este plato no guardó sus raciones")
    factor = servings / antes
    for entry in entries:
        _rescale(entry, round(entry.grams * factor, 2))
        if entry.measure_count is not None:
            entry.measure_count = round(entry.measure_count * factor, 3)
        if entry.volume_ml is not None:
            entry.volume_ml = round(entry.volume_ml * factor, 2)
        entry.group_servings = servings


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(
    group_id: str,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Borra el plato entero del diario: todas sus tomas, y el plan se entera
    de cada una (`remove_entry`). Lo deshace `POST /food-log/groups`."""
    for entry in await _load_group(session, group_id, user_id):
        await remove_entry(session, entry, user_id)
    await session.commit()


@router.post("/groups", response_model=list[LogEntryOut], status_code=status.HTTP_201_CREATED)
async def restore_group(
    payload: GroupRestoreIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[LogEntryOut]:
    """Deshacer el borrado de un plato (#503): vuelve a escribir sus tomas como
    un grupo, con su nombre, sus raciones y su hora.

    Como el «Deshacer» de una toma suelta, **vuelve a escribir**, no recupera:
    las cifras salen del alimento con los gramos que tenía cada toma. La medida
    se guarda tal cual para que se lea igual; los gramos mandan.
    """
    ids = {e.food_id for e in payload.entries}
    foods = {
        f.id: f
        for f in (
            await session.execute(select(Food).where(Food.id.in_(ids), visible_foods(user_id)))
        ).scalars()
    }
    if ids - foods.keys():
        raise HTTPException(status_code=404, detail="food not found")
    dish_id = payload.dish_id
    if dish_id is not None:
        dish = await session.get(Dish, dish_id)
        if dish is None or dish.user_id != user_id:
            dish_id = None
    moment = payload.logged_at or datetime.now(UTC)
    group_id = uuid4().hex
    entries = []
    for item in payload.entries:
        entry = new_entry(
            foods[item.food_id],
            item.grams,
            user_id=user_id,
            moment=moment,
            meal_slot=payload.meal_slot,
            entry_source="estimated" if item.estimated else "dish",
            measure=item.measure,
            measure_count=item.measure_count if item.measure else None,
            quantity=Quantity(ESTIMATED, True) if item.estimated else None,
        )
        entry.measure_size = item.measure_size if item.measure else None
        entry.dish_id = dish_id
        entry.group_id = group_id
        entry.group_name = payload.name
        entry.group_servings = payload.servings
        entries.append(entry)
    await add_entries(session, user_id, entries)
    await session.commit()
    for entry in entries:
        await session.refresh(entry)
    return [to_entry_out(e) for e in entries]


@router.post("/repeat", response_model=list[LogEntryOut], status_code=status.HTTP_201_CREATED)
async def repeat_meal(
    payload: RepeatMealIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[LogEntryOut]:
    """«Repetir hoy» (#524, #528): apunta ahora la comida entera de otro día, toda o nada.

    Es apuntar, no copiar: la cantidad y cómo se dijo (medida, «≈», hueso) son las
    de aquel día, y las cifras salen del alimento de hoy, como en cualquier toma
    nueva. Cada plato vuelve como un plato suyo, no como más de aquél.
    """
    before = (
        await session.execute(
            select(LogEntry)
            .where(
                LogEntry.user_id == user_id,
                LogEntry.log_date == payload.from_date,
                LogEntry.meal_slot == payload.meal_slot,
            )
            .order_by(LogEntry.logged_at, LogEntry.id)
        )
    ).scalars().all()
    if not before:
        raise HTTPException(status_code=404, detail="nothing to repeat")
    ids = {e.food_id for e in before} - {None}
    foods = {
        f.id: f
        for f in (
            await session.execute(select(Food).where(Food.id.in_(ids), visible_foods(user_id)))
        ).scalars()
    }
    if ids - foods.keys():
        raise HTTPException(status_code=404, detail="food not found")
    moment = payload.logged_at or datetime.now(UTC)
    groups = {e.group_id: uuid4().hex for e in before if e.group_id}
    entries = []
    for old in before:
        estimated = old.entry_source == "estimated" or old.quantity_estimated is True
        entry = (sin_cifras if old.food_id is None else new_entry)(
            old.food_name_snapshot if old.food_id is None else foods[old.food_id],
            old.grams,
            user_id=user_id,
            moment=moment,
            meal_slot=payload.meal_slot,
            entry_source="estimated" if estimated else "repeat",
            measure=old.measure,
            measure_count=old.measure_count,
            with_bone=old.edible_grams is not None,
        )
        entry.measure_size = old.measure_size
        entry.quantity_source = old.quantity_source
        entry.quantity_estimated = old.quantity_estimated
        entry.weight_basis = old.weight_basis
        entry.volume_ml = old.volume_ml
        entry.dish_id = old.dish_id
        entry.group_id = groups.get(old.group_id)
        entry.group_name = old.group_name
        entry.group_servings = old.group_servings
        entries.append(entry)
    await add_entries(session, user_id, entries)
    await session.commit()
    for entry in entries:
        await session.refresh(entry)
    return [to_entry_out(e) for e in entries]


def _dish_key(entry: LogEntry) -> tuple | None:
    """De qué plato es una toma; los de antes de los grupos, por plato y hora."""
    if entry.group_id:
        return ("group", entry.group_id)
    return ("dish", entry.dish_id, entry.logged_at) if entry.dish_id is not None else None


@router.post("/move", response_model=list[LogEntryOut])
async def move_entries(
    payload: MoveIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[LogEntryOut]:
    """Lleva tomas a otra comida del mismo día, todas o ninguna (#562).

    Cambia dónde se comió, no qué: las cifras congeladas no se tocan. Un plato
    que va entero sigue siendo un plato; un ingrediente suelto sale de él, como
    en `correct`. Con `group_id` vuelve al plato del que salió.
    """
    ids = set(payload.ids)
    entries = (
        await session.execute(
            select(LogEntry)
            .where(LogEntry.user_id == user_id, LogEntry.id.in_(ids))
            .order_by(LogEntry.id)
        )
    ).scalars().all()
    if len(entries) != len(ids):
        raise HTTPException(status_code=404, detail="entry not found")
    if payload.group_id is not None:
        plato = (await _load_group(session, payload.group_id, user_id))[0]
        for entry in entries:
            entry.meal_slot = plato.meal_slot
            entry.dish_id = plato.dish_id
            entry.group_id = plato.group_id
            entry.group_name = plato.group_name
            entry.group_servings = plato.group_servings
    else:
        quedan = (
            await session.execute(
                select(LogEntry).where(
                    LogEntry.user_id == user_id,
                    LogEntry.log_date.in_({e.log_date for e in entries}),
                    LogEntry.id.not_in(ids),
                )
            )
        ).scalars().all()
        partidos = {_dish_key(e) for e in quedan} - {None}
        for entry in entries:
            if entry.meal_slot != payload.meal_slot and _dish_key(entry) in partidos:
                _leave_dish(entry)
            entry.meal_slot = payload.meal_slot
    await session.commit()
    for entry in entries:
        await session.refresh(entry)
    return [to_entry_out(e) for e in entries]


@router.delete("/meals", status_code=status.HTTP_204_NO_CONTENT)
async def delete_meal(
    day: date = Query(alias="date"),
    meal_slot: MealSlot | None = Query(default=None),
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Borra una comida entera del diario (#528), y el plan se entera de cada
    toma (`remove_entry`). Sin `meal_slot`, lo que no se asignó a ninguna. Lo
    deshace `POST /food-log/restore`."""
    entries = (
        await session.execute(
            select(LogEntry)
            .where(
                LogEntry.user_id == user_id,
                LogEntry.log_date == day,
                LogEntry.meal_slot == meal_slot if meal_slot else LogEntry.meal_slot.is_(None),
            )
            .order_by(LogEntry.id)
        )
    ).scalars().all()
    if not entries:
        raise HTTPException(status_code=404, detail="nothing to delete")
    for entry in entries:
        await remove_entry(session, entry, user_id)
    await session.commit()


@router.post("/restore", response_model=list[LogEntryOut], status_code=status.HTTP_201_CREATED)
async def restore_entries(
    payload: RestoreIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[LogEntryOut]:
    """Deshacer un borrado: una toma, un plato o una comida, toda o nada (#528).

    **Vuelve a escribir**, no recupera: las cifras salen del alimento con los
    gramos que tenía cada toma. Todo lo demás —la medida, el «≈», el hueso, el
    plato— vuelve como estaba, para que se lea igual.
    """
    entries = await _escribir(session, user_id, payload.entries)
    await add_entries(session, user_id, entries)
    await session.commit()
    for entry in entries:
        await session.refresh(entry)
    return [to_entry_out(e) for e in entries]


@router.post("/swap", response_model=list[LogEntryOut], status_code=status.HTTP_201_CREATED)
async def swap_entries(
    payload: SwapIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[LogEntryOut]:
    """Quita unas tomas y escribe otras en su lugar, todo o nada (#562).

    Lo que entra se congela ahora, desde su alimento; lo que se queda no se toca.
    Con el `group_id` de un plato que está en el diario entra en él, aunque lo que
    sale fuera lo último que tenía; con otro, es un plato nuevo.
    """
    ids = set(payload.remove)
    fuera = (
        await session.execute(
            select(LogEntry)
            .where(LogEntry.user_id == user_id, LogEntry.id.in_(ids))
            .order_by(LogEntry.id)
        )
    ).scalars().all()
    if len(fuera) != len(ids):
        raise HTTPException(status_code=404, detail="entry not found")
    entries = await _escribir(session, user_id, payload.add)
    # Primero lo nuevo: si es del mismo plato, la comida del plan pasa a ello y
    # sigue como estaba. Si no, quitar la deja sin respuesta y lo nuevo la da.
    session.add_all(entries)
    await session.flush()
    await lock_plan_meals(session, user_id, fuera)
    for entry in fuera:
        await remove_entry(session, entry, user_id)
    await responder_al_plan(session, user_id, entries[0])
    await session.commit()
    for entry in entries:
        await session.refresh(entry)
    return [to_entry_out(e) for e in entries]


async def _escribir(
    session: AsyncSession, user_id: int, olds: list[EntryRestoreIn]
) -> list[LogEntry]:
    """Las tomas de `olds`, con las cifras de su alimento. Sin añadirlas."""
    ids = {e.food_id for e in olds} - {None}
    if any(e.food_id is None and not e.food_name for e in olds):
        raise HTTPException(status_code=422, detail="an entry without a food needs its name")
    foods = {
        f.id: f
        for f in (
            await session.execute(select(Food).where(Food.id.in_(ids), visible_foods(user_id)))
        ).scalars()
    }
    if ids - foods.keys():
        raise HTTPException(status_code=404, detail="food not found")
    dish_ids = {e.dish_id for e in olds if e.dish_id is not None}
    mios = set(
        (await session.scalars(select(Dish.id).where(Dish.id.in_(dish_ids), Dish.user_id == user_id))).all()
    )
    suyos = {e.group_id for e in olds if e.group_id}
    # Si su plato sigue en el diario (se quitó un ingrediente, #562), vuelve a él.
    siguen = set(
        (
            await session.scalars(
                select(LogEntry.group_id).where(
                    LogEntry.group_id.in_(suyos), LogEntry.user_id == user_id
                )
            )
        ).all()
    )
    groups = {g: g if g in siguen else uuid4().hex for g in suyos}
    entries = []
    for old in olds:
        entry = (sin_cifras if old.food_id is None else new_entry)(
            old.food_name if old.food_id is None else foods[old.food_id],
            old.grams,
            user_id=user_id,
            moment=old.logged_at,
            meal_slot=old.meal_slot,
            entry_source=old.entry_source,
            measure=old.measure,
            measure_count=old.measure_count,
            with_bone=old.edible_grams is not None,
        )
        entry.measure_size = old.measure_size
        entry.quantity_source = old.quantity_source
        entry.quantity_estimated = old.quantity_estimated
        entry.weight_basis = old.weight_basis
        entry.volume_ml = old.volume_ml
        entry.dish_id = old.dish_id if old.dish_id in mios else None
        if old.group_id:
            entry.group_id = groups[old.group_id]
            entry.group_name = old.group_name
            entry.group_servings = old.group_servings
        entries.append(entry)
    return entries


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_entry(
    entry_id: int,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Borra una entrada del diario, y el plan se entera.

    Si la entrada la escribió «Lo comí» (la comida del plan la enlaza), lo que
    pasa con el plan depende de lo que quede de ese plato en esa comida: si
    queda otro ingrediente —un plato de dos son dos entradas—, el enlace pasa a
    él y la comida sigue confirmada; si no queda nada, la confirmación se
    deshace y la comida vuelve a no tener respuesta. Antes el enlace se vaciaba
    solo (`ON DELETE SET NULL`) y el plan seguía diciendo «Comido» sin nada
    detrás. Se hace aquí y no confiando en la base: SQLite ni lo vacía.
    """
    entry = await _load_entry(session, entry_id, user_id)
    await remove_entry(session, entry, user_id)
    await session.commit()


async def lock_plan_meals(session: AsyncSession, user_id: int, entries: list[LogEntry]) -> None:
    """Bloquea las filas del plan de las comidas de `entries`, todas a la vez y
    **por id**. Un orden fijo es lo que evita el interbloqueo: dos lotes que
    tocan desayuno y comida no pueden quedarse esperando cada uno la del otro.
    Quien ya las tiene (un lote que las bloqueó antes de borrar una a una)
    vuelve a pedirlas sin esperar."""
    meals = sorted({(e.log_date, e.meal_slot) for e in entries if e.meal_slot is not None})
    if not meals:
        return
    await session.execute(
        select(PlanEntry.id)
        .join(Plan, Plan.id == PlanEntry.plan_id)
        .where(
            Plan.user_id == user_id,
            or_(*(and_(PlanEntry.log_date == d, PlanEntry.slot == s) for d, s in meals)),
        )
        .order_by(PlanEntry.id)
        .with_for_update(of=PlanEntry)
    )


async def remove_entry(session: AsyncSession, entry: LogEntry, user_id: int) -> None:
    """Borra la entrada y deshace lo que hizo en el plan (ver `delete_entry`).
    La comparte el «deshacer» del MCP. Sin commit.

    Antes de mirar el plan bloquea las filas de esa comida (`FOR UPDATE`), así
    que dos borrados de la misma comida van uno detrás de otro. Sin eso, uno
    podía pasar el enlace a la otra entrada mientras el otro, que ya la había
    visto sin enlaces, la borraba: la base vaciaba el enlace y la comida se
    quedaba en `swapped` sin nada detrás. SQLite no bloquea filas (los tests
    van de uno en uno); Postgres sí.
    """
    await lock_plan_meals(session, user_id, [entry])
    enlazadas = (
        await session.execute(select(PlanEntry).where(PlanEntry.log_entry_id == entry.id))
    ).scalars().all()
    hermana = None
    # La hermana es lo que queda de esa comida con el mismo origen: otro
    # ingrediente del plato, o —si lo enlazado se apuntó a mano (`dish_id`
    # nulo)— otra cosa apuntada a mano en esa comida.
    if enlazadas:
        hermana = (
            await session.execute(
                select(LogEntry.id).where(
                    LogEntry.user_id == user_id,
                    LogEntry.log_date == entry.log_date,
                    LogEntry.meal_slot == entry.meal_slot,
                    LogEntry.dish_id == entry.dish_id,
                    LogEntry.id != entry.id,
                ).order_by(LogEntry.id).limit(1)
            )
        ).scalar_one_or_none()
    for fila in enlazadas:
        fila.log_entry_id = hermana
        if hermana is None:
            fila.status = None
    await session.delete(entry)
    await session.flush()


async def _load_entry(session: AsyncSession, entry_id: int, user_id: int) -> LogEntry:
    entry = await session.get(LogEntry, entry_id)
    if entry is None or entry.user_id != user_id:
        raise HTTPException(status_code=404, detail="entry not found")
    return entry
