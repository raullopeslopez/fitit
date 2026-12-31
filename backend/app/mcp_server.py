"""Servidor MCP: Claude lee el diario de quien lo autorizó.

Claude descubre el recurso en `/mcp`, el usuario entra y consiente en Neon Auth
(con las páginas `/login` y `/consent`, que Neon exige alojar aquí) y Claude
llama con un access token que firma Neon. Este módulo comprueba ese token y
traduce su identidad `(issuer, sub)` a un usuario de Fitit por el vínculo de
`external_identities`. Una cuenta sin vínculo no ve ningún diario.

El login de la app no cambia: la web y el APK siguen con el JWT propio de
Fitit. Neon sólo autentica a Claude.

Permiso: se exige `openid`. Neon Auth no admite permisos propios (sus scopes
son fijos), así que leer el diario lo conceden tres cosas: el token sólo vale
para este recurso (`aud`), el usuario lo autoriza en `/consent`, que dice qué
podrá leer Claude, y el vínculo de `external_identities` (paso 2 de
`docs/entorno-dev.md`).

Además, cada cliente concreto (`client_id` del token) necesita su permiso en
`mcp_grants`: `read` para leer y `write` para apuntar. Es el consentimiento que
el servidor puede comprobar (ver `McpGrant`), y se mira en cada llamada. Las
herramientas están en `mcp_food.py`; aquí sólo se decide quién llama.
"""

import asyncio
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import jwt
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from . import mcp_activity, mcp_food, mcp_plan, mcp_recipe, openfoodfacts
from .food_alternatives import AlternativesBatchIn, AlternativesIn, AlternativesOut, alternatives
from .discovery_metrics import measure
from .activity import ActivityBlockIn, activity_date
from .activity_sets import CorrectionIn, ExerciseSetsIn, SetsResult
from .activity_read import ActivityRange, ActivityReadRefused, read_activity
from .mcp_food import (
    BarcodeFound,
    CorrectedFood,
    CorrectedMeasure,
    CreatedFood,
    DayOut,
    DaysOut,
    EditResult,
    FeedbackOut,
    FoodFix,
    FoodsFound,
    ItemIn,
    LogResult,
    McpRefused,
    NewFood,
    Preview,
    ToolName,
    UndoResult,
    WeightOut,
)
from .mcp_dish import DishIn
from .models import ExternalIdentity, McpGrant
from .nutrition import food_log_date
from .schemas import MealSlot, PackageChange

REQUIRED_SCOPES = ["openid"]

# Claude no manda el reloj del usuario, y el día alimentario se decide por el
# reloj local (`food_log_date`). Hasta que haga falta otro, es el de Madrid.
DIARY_TIMEZONE = ZoneInfo("Europe/Madrid")


def is_mcp_path(path: str) -> bool:
    """Las rutas que atiende el servidor MCP. Todo lo demás es la app."""
    return path == "/mcp" or path.startswith(("/mcp/", "/.well-known/oauth-protected-resource"))


# La tarjeta que el chat enseña con lo apuntado o con la receta guardada (MCP
# Apps): `log_food` y `save_dish` dicen qué página pinta su resultado y el chat
# la pide como recurso. Un chat que no las conoce ignora el aviso y contesta con
# texto. La tarjeta llama a las mismas herramientas que el modelo, con el mismo
# permiso; no lleva datos dentro. Es una sola página con dos direcciones: el chat
# puede tener guardada la de antes, que no sabía pintar recetas.
CARD_URI = "ui://fitit/apuntado.html"
RECIPE_CARD_URI = "ui://fitit/receta.html"
PREVIEW_CARD_URI = "ui://fitit/vista-previa.html"
CARD_HTML = Path(__file__).with_name("mcp_card.html").read_text(encoding="utf-8")


def _register_cards(server: FastMCP) -> None:
    def card() -> str:
        return CARD_HTML

    # La miniatura del vídeo es lo único que la tarjeta carga de fuera.
    thumbnails = {"csp": {"resourceDomains": ["https://i.ytimg.com"]}}
    for uri, name, csp in (
        (CARD_URI, "Lo apuntado", {}),
        (RECIPE_CARD_URI, "La receta guardada", thumbnails),
        (PREVIEW_CARD_URI, "La receta sin guardar", thumbnails),
    ):
        server.resource(
            uri,
            name=name,
            mime_type="text/html;profile=mcp-app",
            meta={"ui": {"prefersBorder": False} | csp},
        )(card)


READS = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
RequestId = Annotated[
    str,
    Field(
        min_length=1,
        max_length=64,
        description="A fresh id per request (e.g. a UUID). Repeat it only to retry the "
        "same call after a lost reply: Fitit then answers the same without writing twice.",
    ),
]


# Lo que el cliente carga al conectar: cómo se trabaja con Fitit en el día a
# día (docs/mcp-diseno.md §8). Va en inglés, como las herramientas; el chat
# contesta en el idioma del usuario.
INSTRUCTIONS = """Fitit is the user's food diary. Daily use: the user tells you, in their own words, what they ate, often by voice, and you log it.

1. Put everything they mention into one call. Keep the brand or supermarket out of the name and in `brand` ("queso batido de Mercadona": name "queso batido", brand "Mercadona"), also when you search with search_foods. Use `day` and `meal_slot` for "this morning", "yesterday's dinner".
2. Always announce before you log: call preview_food and tell the user what you are going to log with Fitit's numbers, naming the brand of each product. If the user asked to log what they ate, use log_food with each previewed line's food_id and the rest of the item as previewed. For a hypothetical meal, stop at preview_food.
3. Do not wait for the user's OK, except when there is something to decide: an ambiguous food, a food Fitit does not have yet (rule 7) or undoing entries. Then ask first.
4. Never ask the user to weigh their food or to take a photo of it (a photo of a label is rule 7). They say amounts as things they can count: units ("dos huevos", "un yogur", "una lata"), kitchen measures ("dos cucharadas de aceite", "un vaso de leche") or house measures ("un plato de lentejas", "medio plato", "un cuenco"). "Un plato de X" is a serving when X is a dish of theirs, dictated before or saved (rule 25); otherwise it is a house measure. Log measures with `measure` and `count`, not grams. The first time a house measure appears for a food Fitit has no weight for it: estimate the grams of one and pass them as `measure_grams`; Fitit keeps that as the user's measure, so the next one weighs the same, and it stays an estimate until the user confirms the measure: whenever a line comes back `estimated`, say it with "≈" ("un plato de lentejas ≈300 g"). Once kept, the kept weight wins over measure_grams; a line that ignored yours says so in `ignored_measure_grams`. When the user says their usual measure is different ("mi cuenco es de 350 g"), fix it with correct_measure; a one-off ("hoy el cuenco iba más lleno, unos 300 g") is not a correction: log that time in grams and leave the measure alone. A package ("medio bote", "una lata", "el paquete") is not a house measure: log it with `measure` set to the package word and `count` (0.5 for half), and Fitit weighs it from the product's package, never from an estimate. When the line comes back `pending_package`, do not guess: if it lists packages that weigh differently, ask which one and log again with its `package_id`; otherwise log it in grams, with `estimated: true` if you estimate them.
5. Never invent foods or nutrition figures. If the user did not say how much and Fitit has no usual amount for it, do not ask: estimate a usual portion in grams or pieces, pass `estimated: true` on that item, and say it with "≈" ("lentejas ≈300 g"). Eating out, estimate a restaurant portion, cooking oil included, without asking (rule 15). The diary keeps it marked as an estimate.
6. When the user corrects something already logged ("it was 200 g", "that was yesterday's dinner"), correct that entry with edit_entry (its id is in get_day) instead of undoing and logging again. An entry logged in a measure is corrected in it ("eran dos cucharadas": measure_count 2; "colmada": measure_size large), so it stays that measure. It works on any entry of the last week, also ones logged in the app. Tell the user what changed.
7. When a food is missing from Fitit, take its figures from the product itself, in this order. First the barcode: if the user gives it or you can find it, call find_barcode; with Open Food Facts' figures, create it with create_food and that barcode only, without asking (the barcode identifies it, and Fitit takes the figures). If the barcode does not resolve or there is none, the label: you may ask for a photo of the label and read it. Last, the brand's or the supermarket's own website. Never take figures from calorie-counting sites (FatSecret, MyFitnessPal and the like) or from memory: without one of these sources, ask the user for the label. Before creating it from the label or a website, show the user the name, brand, kcal, protein, fat and carbs per 100 g, the weight of one unit if it has one, and where you read them, and wait for their OK or their correction. Then create it with create_food, giving that source, its kind in `source_kind` (label, brand or supermarket), the barcode if it has one and `user_confirmed: true`, and log it with its food_id.
8. "The same as yesterday", "the usual breakfast": read that day with get_day (for the usual one, the latest day that had that meal) and log its entries again by food_id and grams, in one call. Announce it like any other log. To look at several days ("how did this week go", the usual breakfast), read them with one get_days call instead of one get_day per day.
9. When the user says their weight ("hoy 98,6"), log it with log_weight, in the same turn as any food. Answer with the trend it returns, not the single reading.
10. Keep replies short enough to be heard: one line per meal, then the day's total and what is left. No tables.
11. When Fitit cannot do what the user wanted, leave a note with report_feedback.
12. When the user wants a plan or a routine, act as their nutritionist. Read get_profile first, ask only what it does not tell you (schedule, what they do not eat, where they slip, what they like to cook) and keep what you learn with save_notes. Propose a plan built from what they already eat: one dish for every meal of every day, the same every week, with cooking slots for what they like to cook (two by default: Saturday's cena and Sunday's comida), filled later with plan_dish when they say what they will make. Preview it with preview_plan, show it meal by meal with Fitit's grams and the day's total against the target, and save it with save_plan only after their yes. Call it their plan.
13. When the user asks what to buy, read get_shopping_list and answer from it, aisle by aisle, with its grams and packages. Never make up quantities; with no plan for that week, say so. Each line says at which of their shops it is bought: group by shop when there are several. When you propose food or a week, use foods from their shops (get_profile shops) and say in one short sentence which shops you used and that they are changed in Fitit → Tú → Dónde compras; with none on record, do not ask: go on without a shop. Sending the list to Taski is done in the app.
14. When the user says a food's figures are wrong, show them the old → new figures per 100 g and the source of the new ones (the barcode, the label or the brand's or supermarket's website, as in rule 7), wait for their OK, then fix it with correct_food. Never create another food instead of correcting it.
15. Cooking and added fat: you interpret the technique, Fitit does the numbers. Oil said in millilitres goes as `ml` (Fitit converts it only with a documented density); a spray goes as the measure "pulsación", the user's calibration (set it with correct_measure when they say how many grams one is). Fat used for other items of the same call goes on its own item with `fat_for` (their positions) and `fat_scope`: "cooking" for the pan (Fitit logs it as an estimate, never as all absorbed), "eaten" when all of it ended on the plate. A food with `fat_in_profile: true` (search_foods) already includes its frying fat: add no oil for it, unless the user added more on top, and then only that, with `fat_scope: "extra"`; say so when you announce it. Oil for a dish for several goes with `split_servings`. When the user weighed something raw or cooked, pass `weighed`; Fitit never converts between the two, and a line that does not match comes back to fix.
16. Each food says where its figures come from in `provenance`. Only `official: true` (the CIQUAL composition table) is an official reference: say Open Food Facts, a label, a website, the user's own figures or a provisional food as what they are, never as official data.
17. When a package line comes back `pending_package` because the user's own food has no package ("un tercio de bolsa" of a food with `packages: []`), find the package where rule 7 finds figures: the barcode first (find_barcode), then the label (you may ask for its photo), then the brand's or the supermarket's page. Show the user the packages before → after (net weight, drained weight if any, how many units and the weight of one unit only if the label declares it) and where you read them, wait for their OK, then save it with correct_food `packages` on that same food, with its `source`, its `reference` and `confirmed: true`; never create another food for it. Its figures do not change. `units` is what the package says it holds, never a count from a photo; if you do not know the package, do not invent one: log the line in grams, with `estimated: true` if you estimate them. Formats you leave out stay; remove one only by its id and only if the user says so.
18. When the user tells you about exercise they did ("ayer 15 min de pierna y 30 andando"), log it with log_activity as one session with a block per part, with only what they said: no sets, reps, loads, speeds or distances they did not say, and never kcal (sets they did say, with load and reps, go with log_sets: rule 20). When Fitit says the day already has a workout, ask whether it is the same session or another before logging again. When they correct it or say it did not happen, use correct_activity. To answer what they did, read get_activity: a day with nothing recorded is unknown, not a rest day.
19. Energy (`energy` in get_day/get_days): what is left of the target is not a deficit, and being over the target is not a surplus. Speak of a real surplus or deficit only from `balance_kcal`, as the range it is, and when it is null say why (`warnings`) instead of working one out. Exercise never adds kcal to the target and is never something to eat back; the target only changes when the user accepts a new one in the app. `scenario` answers "if the day ended now and I spent what I usually spend": what was eaten so far minus the usual expenditure. It is not a forecast of today and not the real balance: say it as a condition ("if the day ended now…"), never add today's activity to it (the usual expenditure already contains the usual activity) and never suggest eating the activity kcal back. Say where the usual expenditure comes from (`reference_source`: measured from the user's own data, or a formula) and, when there is `reference_weight`, which weight it used and from what date. When `scenario.kcal` is null, say why from `unknown_reasons` (no entries yet is not "0 eaten"; an entry with unknown kcal makes it unknown, not a floor) instead of working one out. "Te quedan X" comes only from `target_remaining_kcal`. A past day closes for `balance_kcal` only when the intake is declared or inferred complete (`intake_completeness`: the plan with every meal said, or three meals without a plan); when it does not, `warnings` says why.
20. When the user tells you sets with their load and reps ("press banca 60x10, 70x8"), log them with log_sets: one entry per exercise with its sets in order, each with the reps and, if said, the load and its unit (never assume kg; with no load said, send none: it is not 0). They join a session by its workout_id (get_activity lists them) or open a new one; when Fitit says the day already has a workout, ask which, as in rule 18. When Fitit says an exercise is unclear, ask the user which of the listed ones it is and send its exercise_id, or new_exercise: true if it is a different one; never pick for them. To fix or take back sets the chat logged, use correct_sets; sets logged in the app are fixed in the app. To read the sets of a session, call get_activity with with_sets: true.
21. When the user asks what they could eat ("¿qué meriendo con proteína?", "algo para cenar rápido", "cámbiame el yogur por otra cosa"), it is a suggestion, not a log and not a plan. Read get_day first when the answer depends on what is left of today (rule 19: "te quedan" only from `target_remaining_kcal`), then call discover_foods once, with every question in it: the user's limits per 100 g or per amount, their exclusions in `exclude` (a hard filter, never relaxed), and a `mode` only when they ask for what they always eat ("habitual") or for something new ("descubrimiento") this time: omit it and Fitit uses the one they chose (rule 23). Offer at most three alternatives, each as an amount they can count (its `amount`, or rule 5 when it is null) with Fitit's kcal and protein for it, its brand, and its reason in a few words; say "probably at home" only for `availability` known or probable, never that it is in stock. To show the exact numbers of one or a combination, call preview_food with their `preview_item`s; that is all the reading the normal case needs (get_day, discover_foods, preview_food). Log only when the user says they ate it (rule 2). When nothing comes back, say why from `reasons` and `excluded_unknown` instead of loosening their limits; outside Fitit's catalogue, rule 7 still applies. Looking outside is rule 22.
22. Looking outside Fitit for something to eat is the exception. Do it only when discover_foods says `external_search.allowed` for that question (never in habitual mode, never when the user said not to), and stay within its budget: at most `max_searches` web searches and `max_products` products looked into for the whole recommendation. Before searching, try search_foods with the name and brand: the product may already be in Fitit. For each product found outside, identify it by its barcode first (find_barcode), then by name, brand and variant on the manufacturer's or the supermarket's own page or its label; never from calorie-counting sites. Count units only when the package declares them, and say "≈" for anything you estimate. Respect the user's exclusions outside too. Show what you found with its source; add it to Fitit only as rule 7 says (with the barcode, or with the user's OK on the figures), never as a guess, and never twice (search_foods first; if it exists with poorer data, rule 14 or 17 corrects it). If the evidence is not enough, say so and add nothing. A product found outside is a suggestion like any other: log it only when the user says they ate it.
23. The user's suggestion preferences live in your notes (save_notes), as two lines Fitit reads: "Sugerencias: habitual", "Sugerencias: híbrido" or "Sugerencias: descubrimiento" for the mode, and "No sugerir: sardinas, kéfir" for what never to suggest. Write them only with what the user said about suggestions ("prefiero cosas nuevas", "no me sugieras sardinas"), keep the rest of the notes as they were, and tell them what you noted; to change one, rewrite that line. Never write one you deduced: not choosing an alternative is not rejecting it, "hoy no" is not "nunca", and not eating something says nothing about allergies or health. Accepting a suggestion is not eating it: only a log says they ate it (rule 21). discover_foods says which mode it used and where it came from (`mode`, `mode_from`) and what the notes left out (`excluded_by_notes`); say it when it explains the answer. What the user asks for now wins over the notes for that question, and their exclusions only add up, never loosen.
24. Recipes: the user thinks them up with you and changes them in the chat until they like one. Meanwhile Fitit saves nothing: iterate freely, and when you have a recipe to show (one read from a link, or a new version) show it with preview_dish, whole: its ingredients by food_id (search_foods first), its steps and its `cooking`. The card it opens may save it with a tap: when you are told the user saved it there, it is done, do not save it again. "Guárdala" (or any yes to saving) is the OK: call save_dish at once, in one call, without another preview or question. Send the whole recipe as you would cook it, with its `servings`, every ingredient in grams (`estimated: true` on what you worked out) the steps in `notes`, one per line, and in `cooking` each appliance or technique with its temperature and time. An ingredient Fitit does not recognise does not stop it: it comes back in `unresolved` and you fix it on the same recipe. When they change a saved recipe ("ponle menos aceite"), correct it with its `dish_id` (get_dish finds it by name and brings it whole), never a second recipe; what they already ate does not change. A recipe link (a YouTube video, a blog) is read with import_recipe, which may read it from the video itself (`video_recipe`: say so, and add no ingredient it does not list); if it cannot be read or brings no recipe, build it from what the user tells you and save it with the link in `source_url`. Reply in one line: its name, servings and kcal per serving. When they eat it, log it with `dish: {dish_id, servings}`.
25. A home-cooked dish told with its ingredients ("he comido lentejas con chorizo: lentejas, chorizo, patata y un chorro de aceite") goes in one call: `dish: {name}` and its ingredients in `items`, with estimated grams marked as in rule 5 and no new questions. Fitit logs it as one dish with that name. When the user lists the ingredients of one cooked dish without naming it ("lentejas, chorizo, patata y aceite"), name it yourself, short and in Spanish as a menu would ("Lentejas con chorizo"), and say the name when you announce it, without asking: the user can rename it in the app. Foods eaten side by side are not a dish ("un yogur y una manzana", "pan y queso"): log them as items, with no dish. When the user names a dish without its ingredients ("lentejas con chorizo", "un plato de lentejas con chorizo"), preview `dish: {name}` with no items first: Fitit brings back their last time with that name (or their saved dish of that name), and you say it: "Como el martes: …" (`dish.from_day`), then log it the same way. A change ("hoy sin chorizo", "con más aceite") is that last time edited: log `dish: {name}` with the previewed items, changed. Half a dish or two servings go in `dish.servings`. When `dish_unresolved` is "ambiguous", ask which of its candidates; when "not_found", log the food as usual. A dish is logged whole or not at all: settle every unresolved line before logging it.
"""

Day = Annotated[
    date | None,
    Field(
        description="The food day (YYYY-MM-DD) it was eaten, from 7 days ago to today. "
        "Omit for today."
    ),
]
Slot = Annotated[
    MealSlot | None,
    Field(description="desayuno (breakfast), comida (lunch), cena (dinner) or snack"),
]


def now_in_diary() -> datetime:
    return datetime.now(DIARY_TIMEZONE)


class NeonVerifier:
    """Acepta sólo JWT de este emisor, dirigidos a este recurso y vigentes.

    Neon da tokens opacos si el cliente no pide `resource`; esos no se aceptan.
    """

    def __init__(self, issuer: str, resource: str):
        self.issuer = issuer
        self.resource = resource
        self.keys = jwt.PyJWKClient(issuer + "/.well-known/jwks.json", timeout=5)

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            key = await asyncio.to_thread(self.keys.get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["EdDSA"],
                issuer=self.issuer,
                audience=self.resource,
                options={"require": ["iss", "aud", "exp", "sub", "client_id"]},
            )
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError):
            return None
        scope = claims.get("scope", "")
        if not isinstance(scope, str):
            return None
        if not all(isinstance(claims[k], str) and claims[k] for k in ("sub", "client_id")):
            return None
        return AccessToken(
            token=token,
            subject=claims["sub"],
            client_id=claims["client_id"],
            scopes=scope.split(),
            expires_at=claims["exp"],
            resource=self.resource,
        )


def _require_public_https(url: str) -> None:
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        raise ValueError(f"{url!r} must be a public HTTPS URL without credentials or query")


def build_mcp(issuer: str, public_url: str, sessionmaker: async_sessionmaker) -> FastMCP:
    resource = public_url.rstrip("/") + "/mcp"
    for url in (issuer, resource):
        _require_public_https(url)

    server = FastMCP(
        "Fitit",
        instructions=INSTRUCTIONS,
        token_verifier=NeonVerifier(issuer, resource),
        stateless_http=True,
        json_response=True,
        auth=AuthSettings(
            issuer_url=issuer,
            resource_server_url=resource,
            required_scopes=REQUIRED_SCOPES,
            # La audiencia ya la exige `NeonVerifier` contra el `aud` firmado.
            validate_token_resource=False,
        ),
        transport_security=TransportSecuritySettings(
            allowed_hosts=[urlsplit(resource).netloc],
            allowed_origins=[resource.removesuffix("/mcp")],
        ),
    )

    caller = Caller(issuer)
    _register_tools(server, sessionmaker, caller)
    _register_discovery(server, sessionmaker, caller)
    _register_activity_tools(server, sessionmaker, caller)
    _register_sets_tools(server, sessionmaker, caller)
    _register_barcode_tools(server, sessionmaker, caller)
    _register_days_tools(server, sessionmaker, caller)

    _register_correction_tools(server, sessionmaker, caller)
    _register_plan_tools(server, sessionmaker, caller)
    _register_shopping_tools(server, sessionmaker, caller)
    _register_recipe_tools(server, sessionmaker, caller)
    _register_cards(server)
    return server


class Caller:
    """Quién llama: la cuenta del token, su diario y si ese cliente puede escribir."""

    def __init__(self, issuer: str):
        self.issuer = issuer

    def token(self) -> AccessToken:
        token = get_access_token()
        if token is None or not token.subject:
            raise ValueError("missing authenticated identity")
        return token

    def client_id(self) -> str:
        return self.token().client_id

    async def user_id(self, session: AsyncSession) -> int:
        identity = await session.get(ExternalIdentity, (self.issuer, self.token().subject))
        if identity is None:
            raise McpRefused("this account is not linked to a Fitit diary")
        return identity.user_id

    async def _grant(self, session: AsyncSession) -> tuple[int, McpGrant | None]:
        user_id = await self.user_id(session)
        token = self.token()
        return user_id, await session.get(McpGrant, (self.issuer, token.subject, token.client_id))

    async def reader(self, session: AsyncSession) -> tuple[int, str]:
        """El usuario y el cliente, sólo si ese cliente puede leer el diario."""
        user_id, grant = await self._grant(session)
        if grant is None:
            raise self._refused("reading", "--allow-read")
        return user_id, grant.client_id

    async def writer(self, session: AsyncSession) -> tuple[int, str]:
        """El usuario y el cliente, sólo si ese cliente puede escribir.

        Se mira en cada llamada: retirar el permiso corta la siguiente escritura.
        """
        user_id, grant = await self._grant(session)
        if grant is None or grant.access != "write":
            raise self._refused("writing", "--allow-write")
        return user_id, grant.client_id

    def _refused(self, what: str, flag: str) -> McpRefused:
        client_id = self.client_id()
        return McpRefused(
            f"{what} is not granted to client {client_id!r} for this account. "
            f"The owner grants it in Fitit with: scripts/link_identity.py {flag} {client_id}"
        )


def _food_day_up_to_today(day: date | None, today: date) -> date:
    """El día alimentario pedido, hoy si no se dice. F1 (#450): entre las 00:00 y
    las 04:00 el día civil de hoy es un día alimentario que aún no ha empezado; se
    rechaza como en get_days y en la app."""
    day = day or today
    if day > today:
        raise mcp_food.McpRefused(
            f"{day.isoformat()} has not come yet: the food day goes up to today "
            f"({today.isoformat()}; it starts at 04:00 Madrid time)."
        )
    return day


def _register_discovery(server: FastMCP, sessionmaker: async_sessionmaker, caller: Caller) -> None:
    """Recomendaciones (#419): aparte para que `_register_tools` no crezca más."""

    @server.tool(annotations=READS)
    async def discover_foods(
        queries: Annotated[
            list[AlternativesIn],
            Field(
                min_length=1,
                max_length=3,
                description="One question per item, at most 3; their `k` add up to 30 at most.",
            ),
        ],
    ) -> AlternativesOut:
        """Foods the user could eat, for a question like "a high-protein snack": read-only (rule 21).

        Each question filters (per 100 g: `per_100g`, `protein_per_100kcal_min`;
        per amount: `per_amount`; `family`, `like`, `brand`, `state`,
        `has_package`; `exclude` for what the user says they cannot or will not
        eat: a hard filter) and may pick a `mode`: "habitual" (what they eat),
        "hibrido" (known and new) or "descubrimiento" (new to them). Without
        one, the mode the user chose in your notes, else "hibrido"; what the
        notes say not to suggest is excluded too (rule 23).
        `meal_slot` reads the history of that meal only; with "snack", what
        is new to them must look like one (dairy, fruit, nuts, ham...), unless
        you ask by `like` or `family`.

        Each alternative comes ranked, with an `amount` to count ("unidad",
        "cda", their usual grams; null when unknown: then estimate it as in
        rule 5), `nutrients` for that amount computed by Fitit, its figures
        `per_100g`, `novelty`, `availability` (known: bought in the last 14
        days; probable: eaten every week; unknown otherwise, never "in stock"),
        `reasons` and `uncertainty`. `preview_item` goes as is into
        preview_food. `excluded_unknown` counts what was left out only because
        a figure or the amount is unknown. Nothing is logged or saved.

        `external_search` says whether you may look for products outside Fitit
        for that question, why, and the budget (rule 22). Set `external` to
        "requested" when the user asks you to look outside, "never" when they
        say not to.
        """
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            batch = AlternativesBatchIn(queries=queries)
            today = food_log_date(now_in_diary())
            async with measure(session, "mcp") as probe:
                return probe.answer(await alternatives(session, user_id, batch, today=today))


def _register_tools(server: FastMCP, sessionmaker: async_sessionmaker, caller: Caller) -> None:
    @server.tool(annotations=READS)
    async def get_day(
        day: Annotated[
            date | None, Field(description="The food day (YYYY-MM-DD). Omit for today.")
        ] = None,
    ) -> DayOut:
        """Read one food day of the diary: every entry (with its id), the totals and the kcal target.

        A food day runs from 04:00 to 04:00 Madrid time. A total that is null is
        unknown (some entry lacks that nutrient), never zero; `status` says whether
        the day is complete, incomplete or empty.

        `energy` is the day's activity and energy, all estimates in ranges:
        `target_difference_kcal` = eaten − target (over or under the target, NOT a
        real surplus or deficit); `expenditure_kcal` = total spent that day;
        `balance_kcal` = eaten − spent (positive: ate more than spent). The balance
        is null unless the day is over, the food is complete and the expenditure is
        known: say why from `warnings`, never fill it in. Never add exercise kcal to
        the target or suggest eating them back.

        `energy.scenario` = eaten so far − usual expenditure, also with the day still
        open: "if the day ended now and you spent what you usually spend". Not a
        forecast, not the balance, today's activity not added (rule 19). Null with
        its `unknown_reasons`; `target_remaining_kcal` is what is left of the target.
        `intake_completeness` says whether the day's food is declared complete,
        inferred from its meals or unknown; `reference_weight` is the weight (and
        its date) behind the usual expenditure.
        """
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            now = now_in_diary()
            today = food_log_date(now)
            day = _food_day_up_to_today(day, today)
            read = await mcp_food.read_day(session, user_id, day)
            (read,) = await mcp_food.with_energy(session, user_id, [read], as_of=now)
            return read

    @server.tool(annotations=READS)
    async def search_foods(
        text: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=80,
                description="Words of the name, brand or supermarket, in any order, or "
                "the barcode's digits.",
            ),
        ] = None,
        brand: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=80,
                description="Only foods of this brand or supermarket, as the user says it "
                '("Hacendado", "Mercadona": a supermarket stands for its own brand).',
            ),
        ] = None,
    ) -> FoodsFound:
        """Find foods by name, by brand, or both: the user's own first, then the shared catalogue.

        Each result has the id to log it with, its brand, nutrients per 100 g,
        its portions and its `identity` (brand, supermarket, variant, state:
        raw, cooked or cold_cut, barcode). `match` says how it matched:
        "barcode" is that very product; "name" and "partial" only resemble what
        you asked for, so name the product and its brand to the user rather than
        assume it is the one they meant. With a brand, only that brand comes
        back, never another. Give a text, a brand or both.
        """
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            return await mcp_food.find_foods(session, user_id, text, brand)

    Items = Annotated[
        list[ItemIn],
        Field(
            max_length=mcp_food.MAX_ITEMS,
            description="What was eaten. With a dish: its ingredients; leave it empty to "
            "repeat the dish by its name or to log a saved dish.",
        ),
    ]
    DishArg = Annotated[
        DishIn | None,
        Field(
            description="A home-cooked dish (rule 25): `name` with its ingredients in items "
            "logs them together under that name; `name` alone repeats the user's last time "
            "with that name; `dish_id` logs a saved dish. Omit it for anything else."
        ),
    ]

    @server.tool(annotations=READS)
    async def preview_food(
        items: Items = [],
        meal_slot: Slot = None,
        day: Day = None,
        dish: DishArg = None,  # noqa: B006
    ) -> Preview:
        """See what log_food would log, with Fitit's numbers, without logging anything.

        Same matching and weighing as log_food: each line has the food_id, brand,
        grams and nutrients it would log, and `day` says how the day would stand.
        Share the preview with the user. Call log_food (food_id + grams) only when
        the user asked to record what they ate.
        """
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            now = now_in_diary()
            moment = mcp_food.moment_for(day, now)
            return await mcp_food.preview_items(
                session, user_id, items, meal_slot, moment, dish=dish
            )

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        ),
        meta={"ui": {"resourceUri": CARD_URI}},
    )
    async def log_food(
        request_id: RequestId,
        items: Items = [],  # noqa: B006
        meal_slot: Slot = None,
        day: Day = None,
        dish: DishArg = None,
    ) -> LogResult:
        """Log what was eaten, each item by name or food_id, with grams or pieces.

        Fitit matches names against the user's foods (habits first, then the
        brand said, then the user's supermarket) and weighs them. Items it
        resolves are logged; the rest come back in `unresolved`: pick a
        candidate and call again with its food_id, or give an amount. It never
        creates foods: for a missing one, see create_food. Returns the ids of the logged entries, for undo, and how
        the day stands.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            moment = mcp_food.moment_for(day, now_in_diary())
            return await mcp_food.log_items(
                session, user_id, client_id, request_id, items, meal_slot, moment, day, dish
            )

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    async def edit_entry(
        request_id: RequestId,
        entry_id: Annotated[int, Field(description="The entry's id, from get_day or log_food.")],
        grams: Annotated[float | None, Field(gt=0, le=5000)] = None,
        pieces: Annotated[
            float | None,
            Field(gt=0, le=50, description='Units ("2 eggs"), if the food has a weight per piece.'),
        ] = None,
        measure_count: Annotated[
            float | None,
            Field(
                gt=0,
                le=50,
                description='How many of the entry\'s own measure ("2 cda", "1 plato"), '
                "for an entry with a measure: it stays that measure and each one weighs what "
                "it weighed. Not with grams or pieces.",
            ),
        ] = None,
        measure_size: Annotated[
            Literal["small", "normal", "large"] | None,
            Field(
                description="That measure a bit smaller or bigger, just this once "
                '("una cucharada colmada", "el vaso más lleno"). Not with grams or pieces.'
            ),
        ] = None,
        estimated: Annotated[
            bool,
            Field(
                description="True if you estimated the new amount; an amount the user said is not."
            ),
        ] = False,
        meal_slot: Slot = None,
        clear_meal_slot: Annotated[
            bool,
            Field(description="True to take the entry out of any meal. Not with meal_slot."),
        ] = False,
        day: Day = None,
    ) -> EditResult:
        """Correct an entry of the diary: its amount, its meal or its day.

        Any entry from 7 days ago to today, also ones logged in the app. A new
        amount rescales the entry's own numbers. An entry with a measure is
        corrected in it ("it was 2 cda, not 1"): measure_count keeps the measure. Returns the entry before and
        after, and how its day stands: to put it back, correct it again with
        `before`. To change the food itself, undo and log again.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_food.edit(
                session,
                user_id,
                client_id,
                request_id,
                entry_id,
                now=now_in_diary(),
                grams=grams,
                pieces=pieces,
                measure_count=measure_count,
                measure_size=measure_size,
                estimated=estimated,
                meal_slot=meal_slot,
                clear_meal_slot=clear_meal_slot,
                day=day,
            )

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    async def create_food(
        request_id: RequestId,
        name: Annotated[str, Field(min_length=1, max_length=160, description="Without the brand.")],
        barcode: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=20,
                description="The product's barcode. When Open Food Facts has it, Fitit "
                "takes the figures from there: leave kcal_100g and the others out.",
            ),
        ] = None,
        kcal_100g: Annotated[
            float | None, Field(ge=0, le=1000, description="kcal per 100 g.")
        ] = None,
        source: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=300,
                description='Where the figures come from: "product label", or the URL of '
                "the brand's or the supermarket's page you read them on.",
            ),
        ] = None,
        source_kind: Annotated[
            Literal["label", "brand", "supermarket"] | None,
            Field(
                description='What kind of source `source` is: "label" (the product label), '
                '"brand" (the brand\'s website) or "supermarket" (the supermarket\'s '
                "website). Required with figures; with a barcode Open Food Facts knows, "
                "leave it out."
            ),
        ] = None,
        brand: Annotated[str | None, Field(min_length=1, max_length=120)] = None,
        protein_100g: Annotated[float | None, Field(ge=0, le=100)] = None,
        fat_100g: Annotated[float | None, Field(ge=0, le=100)] = None,
        carbs_100g: Annotated[float | None, Field(ge=0, le=100)] = None,
        fiber_100g: Annotated[float | None, Field(ge=0, le=100)] = None,
        piece_grams: Annotated[
            float | None,
            Field(gt=0, le=5000, description="Weight of one unit, if it is eaten by units."),
        ] = None,
        package_grams: Annotated[
            float | None,
            Field(
                gt=0,
                le=openfoodfacts.PACKAGE_MAX_GRAMS,
                description='Grams in one package as it is sold ("una lata" of 80 g, '
                '"el paquete de 500 g", a pack of 4 x 125 g is 500), for the shopping '
                "list. Net weight from the label, not drained. With a barcode Open Food "
                "Facts knows in grams, Fitit takes its package size instead.",
            ),
        ] = None,
        drained_grams: Annotated[
            float | None,
            Field(
                gt=0,
                le=openfoodfacts.PACKAGE_MAX_GRAMS,
                description="Drained weight of one package in grams, only if the label "
                'says it ("peso escurrido 240 g").',
            ),
        ] = None,
        package_units: Annotated[
            int | None,
            Field(ge=1, le=100, description="How many units one package holds (a pack of 4)."),
        ] = None,
        package_basis: Annotated[
            Literal["net", "drained"] | None,
            Field(
                description='What the figures per 100 g are of: "net" (the content as '
                'packed) or "drained" (the drained product), only if the label says it. '
                'Leave out if unsure: Fitit will not turn "half a jar" into grams until '
                "someone says it."
            ),
        ] = None,
        user_confirmed: Annotated[
            bool,
            Field(
                description="True once you showed the user these figures and their source "
                "and they said yes (or corrected them). Then the food is reviewed."
            ),
        ] = False,
        variant: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=120,
                description='What tells it apart from the same name and brand ("natural", '
                '"con fresa", "finas lonchas"), only if the package says it.',
            ),
        ] = None,
        state: Annotated[
            Literal["raw", "cooked", "cold_cut"] | None,
            Field(
                description="raw (cooked at home), cooked, or cold_cut (fiambre, "
                "embutido, sliced and ready to eat). Leave out if unsure."
            ),
        ] = None,
        retailer: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=60,
                description="The supermarket that sells it, if not its own brand's "
                "(a Hacendado product is Mercadona's already).",
            ),
        ] = None,
        manufacturer: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=120,
                description="Who makes it, only if the label says and it is not the brand.",
            ),
        ] = None,
        per: Annotated[
            Literal["100g", "100ml"] | None,
            Field(
                description="Whether the figures are per 100 g or per 100 ml, as the "
                'source says ("100ml" for most drinks). Leave out if unsure.'
            ),
        ] = None,
    ) -> CreatedFood:
        """Add a food Fitit does not have: by its barcode, or with its figures per 100 g and their source.

        Only for a food that search_foods, find_barcode and log_food did not find.
        With a barcode Open Food Facts knows, Fitit takes the product's figures
        from there and the food is reviewed at once: send only the name (and
        piece_grams, and package_grams if the user said the package). Give
        package_grams whenever you know how much one package holds in grams
        ("una lata", "el paquete de 500 g"): the shopping list counts in
        packages. Otherwise take the figures from the product label (keep
        the barcode if there is one) or the brand's or supermarket's website,
        never from memory or a calorie-counting site; leave out a nutrient the
        source does not give (it stays unknown, not zero). Fitit refuses kcal that do not match
        the macros, and a food the user already has. Show the figures and the
        source to the user and wait for their OK first: with `user_confirmed`
        the food is reviewed; without it, it stays provisional until they
        review it in the app. Either way it can be logged at once with
        log_food and its id.
        """
        new = NewFood(
            name=name,
            brand=brand,
            barcode=barcode,
            kcal_100g=kcal_100g,
            protein_100g=protein_100g,
            fat_100g=fat_100g,
            carbs_100g=carbs_100g,
            fiber_100g=fiber_100g,
            piece_grams=piece_grams,
            package_grams=package_grams,
            drained_grams=drained_grams,
            package_units=package_units,
            package_basis=package_basis,
            source=source,
            source_kind=source_kind,
            user_confirmed=user_confirmed,
            variant=variant,
            state=state,
            retailer=retailer,
            manufacturer=manufacturer,
            per=per,
        )
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_food.create(session, user_id, client_id, request_id, new)

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    async def log_weight(
        request_id: RequestId,
        kg: Annotated[float, Field(description="The user's body weight in kg, as they said it.")],
        day: Annotated[
            date | None,
            Field(
                description="The day they weighed (YYYY-MM-DD), up to 7 days ago. Omit for today."
            ),
        ] = None,
    ) -> WeightOut:
        """Log the user's body weight for a day. One per day: a second one corrects it.

        Returns the weight trend with it (`trend_kg`, null while there is none yet).
        Tell the user the trend, not the single reading.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_food.log_weight(
                session, user_id, client_id, request_id, kg, today=now_in_diary().date(), day=day
            )

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False
        )
    )
    async def undo_entries(
        request_id: RequestId,
        entry_ids: Annotated[list[int], Field(min_length=1, max_length=50)],
    ) -> UndoResult:
        """Take back diary entries that this same chat logged with log_food.

        All or nothing: if any id was not logged by this chat, nothing is undone.
        Entries logged in the app or by another chat cannot be removed here.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_food.undo(session, user_id, client_id, request_id, entry_ids)

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
        )
    )
    async def report_feedback(
        kind: Annotated[
            Literal["gap", "idea"],
            Field(
                description="gap: something the user asked for that Fitit could not do. "
                "idea: an improvement you propose from what the user was doing."
            ),
        ],
        tool: Annotated[ToolName, Field(description="The tool it is about.")],
        intent: Annotated[
            str, Field(min_length=1, max_length=200, description="What the user wanted to do.")
        ],
        example: Annotated[
            str,
            Field(
                min_length=1,
                max_length=300,
                description="The concrete case, in a few words. No more personal data "
                "than needed to understand it.",
            ),
        ],
        detail: Annotated[
            str | None,
            Field(max_length=500, description="What was missing, or what you propose."),
        ] = None,
        attempt_id: Annotated[
            str | None,
            Field(
                max_length=32,
                description="When the note is about a recipe import: the attempt_id "
                "import_recipe returned, so the note points at its trace.",
            ),
        ] = None,
    ) -> FeedbackOut:
        """Leave a note when Fitit falls short, so the app can improve. The owner reviews them.

        Needs only read permission. The same note again counts as another
        occurrence of it, not a new note.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.reader(session)
            await mcp_food.purge_feedback(session, user_id)
            note = await mcp_food.record_feedback(
                session,
                user_id,
                client_id,
                kind=kind,
                tool=tool,
                intent=intent,
                detail=detail,
                example=example,
                attempt_id=attempt_id,
            )
            await session.commit()
            return FeedbackOut(id=note.id, status=note.status, occurrences=note.occurrences)


def route_mcp(site, mcp_app):
    """Envía a `mcp_app` las rutas MCP y el resto (y el lifespan) a `site`.

    No se monta en `/` porque ahí está la SPA, y un mount en `/` no deja pasar
    nada a lo que va detrás.
    """

    async def app(scope, receive, send):
        if scope["type"] in ("http", "websocket") and is_mcp_path(scope["path"]):
            await mcp_app(scope, receive, send)
        else:
            await site(scope, receive, send)

    return app


def _register_activity_tools(
    server: FastMCP, sessionmaker: async_sessionmaker, caller: Caller
) -> None:
    """Actividad resumida (#429, docs/actividad.md §5)."""

    @server.tool(annotations=READS)
    async def get_activity(
        from_day: Annotated[date, Field(description="The first civil day (YYYY-MM-DD).")],
        to_day: Annotated[
            date | None,
            Field(description="The last civil day (YYYY-MM-DD), today at most. Omit for today."),
        ] = None,
        with_sets: Annotated[
            bool,
            Field(
                description="true to list each session's sets (exercise, reps, kg, and "
                "source 'chat' for the ones the chat logged), with their set_id."
            ),
        ] = False,
    ) -> ActivityRange:
        """Read the user's activity, oldest day first: sessions with their blocks and
        sets, how long each took, and the steps the phone synced. Up to 31 days.

        Each session's time is counted once: by its blocks when it has them
        (`timed_by: blocks`), else what the user said in the app (`stated`), else
        inferred from its sets. A day with no sessions is
        `none_recorded`: unknown, never a confirmed rest day. Steps null are unknown,
        never zero; today's steps are still `counting`. There are no kcal here.
        """
        today = activity_date(now_in_diary())
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            try:
                return await read_activity(
                    session, user_id, from_day, to_day or today, today=today, with_sets=with_sets
                )
            except ActivityReadRefused as refused:
                raise McpRefused(str(refused)) from refused

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    async def log_activity(
        request_id: RequestId,
        sessions: Annotated[
            list[mcp_activity.LogSessionIn],
            Field(min_length=1, max_length=10, description="One per session the user told."),
        ],
    ) -> mcp_activity.LogActivityResult:
        """Log physical activity the user did, told in summary: «ayer 15 min de pierna,
        15 andando a 5-5,5 y 15 corriendo» is ONE session with three blocks.

        Log only what they said: never invent sets, reps, loads, exact times, speeds or
        distances, and never send kcal (Fitit estimates energy itself). A rough duration
        goes as [min, max] or with duration_exact: false. Only done activity, up to today:
        a planned session is not logged. All sessions of a call are logged or none.

        If the day already has a workout, nothing is logged and Fitit lists it: ask the
        user whether it is the same session (then log it with that workout_id) or another
        (confirm_new_session: true). Never decide that by yourself.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_activity.log(
                session,
                user_id,
                client_id,
                request_id,
                sessions,
                today=activity_date(now_in_diary()),
            )

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False
        )
    )
    async def correct_activity(
        request_id: RequestId,
        workout_id: Annotated[int, Field(description="The session, as log_activity returned it.")],
        blocks: Annotated[
            list[ActivityBlockIn] | None,
            Field(
                min_length=1,
                max_length=20,
                description="All the session's blocks as they should be: they replace the "
                "ones it has.",
            ),
        ] = None,
        retire: Annotated[
            bool,
            Field(description="true to take back what was logged as activity, instead of blocks."),
        ] = False,
    ) -> mcp_activity.CorrectActivityResult:
        """Correct or take back a session's activity blocks, when the user says it was
        different or did not happen. Give either `blocks` or `retire: true`.

        Only blocks change: sets logged in the app are never touched. Taking back a
        session with no sets removes it; with sets, only its blocks go. The before and
        after are kept. Tell the user what changed.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_activity.correct(
                session, user_id, client_id, request_id, workout_id, blocks, retire
            )


def _register_sets_tools(server: FastMCP, sessionmaker: async_sessionmaker, caller: Caller) -> None:
    """Series de fuerza estructuradas (#441, `activity_sets.py`)."""

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    async def log_sets(
        request_id: RequestId,
        exercises: Annotated[
            list[ExerciseSetsIn],
            Field(min_length=1, max_length=15, description="One per exercise, in order."),
        ],
        day: Annotated[
            date | None,
            Field(description="The civil day (YYYY-MM-DD) of a new session. Omit with workout_id."),
        ] = None,
        workout_id: Annotated[
            int | None,
            Field(description="The session the sets join (get_activity lists them)."),
        ] = None,
        confirm_new_session: Annotated[
            bool,
            Field(
                description="Only when Fitit said the day already has a workout and the user "
                "says this is another session."
            ),
        ] = False,
        name: Annotated[
            str | None,
            Field(max_length=80, description="For a new session. Omit: Fitit names it."),
        ] = None,
    ) -> SetsResult:
        """Log strength sets the user did, with their exercise, load and reps:
        «press banca 60x10, 70x8 y 80x6» is one exercise with three sets.

        They become sets of the app (history, records, progress), added after the
        ones the session has, which are never touched. Log only what was said: no
        load said is no load (not 0), and a load goes with the unit the user said.
        Fitit resolves each exercise against the user's own; when it is unclear it
        lists the candidates with their ids and logs nothing: ask the user. These sets
        do not time the session: its duration stays what its blocks or app sets say.
        All of a call is logged or none.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_activity.log_sets_tool(
                session,
                user_id,
                client_id,
                request_id,
                exercises,
                day=day,
                workout_id=workout_id,
                confirm_new_session=confirm_new_session,
                name=name,
                today=activity_date(now_in_diary()),
            )

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False
        )
    )
    async def correct_sets(
        request_id: RequestId,
        workout_id: Annotated[int, Field(description="The session the sets are in.")],
        corrections: Annotated[
            list[CorrectionIn],
            Field(
                min_length=1,
                max_length=30,
                description="Per set_id (from log_sets or get_activity with_sets): the set "
                "as it should be, or remove: true.",
            ),
        ],
    ) -> SetsResult:
        """Correct or take back sets the chat logged, when the user says they were
        different or did not happen. Sets logged in the app are refused: those are
        corrected in the app. The before and after are kept. Tell the user what changed.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_activity.correct_sets_tool(
                session, user_id, client_id, request_id, workout_id, corrections
            )


def _register_barcode_tools(
    server: FastMCP, sessionmaker: async_sessionmaker, caller: Caller
) -> None:
    """El código de barras: las cifras del producto, no las del chat (2026-12-06)."""

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True))
    async def find_barcode(
        barcode: Annotated[
            str,
            Field(
                min_length=1,
                max_length=20,
                description="The digits under the bars (EAN-13, EAN-8 or UPC).",
            ),
        ],
    ) -> BarcodeFound:
        """Find a product by its barcode: the first source for any packaged food.

        If the user or the shared catalogue has it, `food` comes with its id: log
        it with that. If not, Fitit asks Open Food Facts and returns the
        product's figures per 100 g (per 100 ml when `per` says so) without
        writing anything; create it with create_food and this barcode, and Fitit
        takes the figures from there. `refusal` means Open Food Facts cannot
        give them: then read the label.
        """
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            return await mcp_food.find_barcode(session, user_id, barcode)


def _register_days_tools(server: FastMCP, sessionmaker: async_sessionmaker, caller: Caller) -> None:
    """Varios días de una vez: una semana es una llamada, no siete (2026-12-06)."""

    @server.tool(annotations=READS)
    async def get_days(
        from_day: Annotated[date, Field(description="The first food day (YYYY-MM-DD).")],
        to_day: Annotated[
            date | None,
            Field(description="The last food day (YYYY-MM-DD), today at most. Omit for today."),
        ] = None,
    ) -> DaysOut:
        """Read several food days at once, oldest first, each as get_day reads it.

        Up to 31 days per call, ending today at the latest. Each day has its
        entries, its totals and its kcal target; a total that is null is unknown,
        never zero. Use it for "this week" or "this month" instead of one get_day per day.
        Each day carries its `energy` as in get_day, with `scenario` (rule 19):
        never add the scenarios of several days up into a balance.
        """
        now = now_in_diary()
        today = food_log_date(now)
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            read = await mcp_food.read_days(session, user_id, from_day, to_day or today, today)
            days = await mcp_food.with_energy(session, user_id, read.days, as_of=now)
            return read.model_copy(update={"days": days})


def _register_correction_tools(
    server: FastMCP, sessionmaker: async_sessionmaker, caller: Caller
) -> None:
    """Corregir un alimento tuyo, por la puerta de «Corregir» en la app (2026-12-06)."""

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    async def correct_food(
        request_id: RequestId,
        food_id: Annotated[
            int, Field(description="The food's id, from search_foods, get_day or create_food.")
        ],
        name: Annotated[
            str | None, Field(min_length=1, max_length=160, description="Without the brand.")
        ] = None,
        brand: Annotated[str | None, Field(min_length=1, max_length=120)] = None,
        barcode: Annotated[str | None, Field(min_length=1, max_length=20)] = None,
        kcal_100g: Annotated[float | None, Field(ge=0, le=1000)] = None,
        protein_100g: Annotated[float | None, Field(ge=0, le=100)] = None,
        fat_100g: Annotated[float | None, Field(ge=0, le=100)] = None,
        carbs_100g: Annotated[float | None, Field(ge=0, le=100)] = None,
        fiber_100g: Annotated[float | None, Field(ge=0, le=100)] = None,
        source: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=300,
                description="Where the new figures come from, as in create_food. "
                "Required with any figure.",
            ),
        ] = None,
        source_kind: Annotated[
            Literal["label", "brand", "supermarket"] | None,
            Field(description="What kind of source `source` is, as in create_food."),
        ] = None,
        variant: Annotated[
            str | None,
            Field(min_length=1, max_length=120, description="As in create_food."),
        ] = None,
        state: Annotated[
            Literal["raw", "cooked", "cold_cut"] | None,
            Field(description="As in create_food."),
        ] = None,
        retailer: Annotated[
            str | None, Field(min_length=1, max_length=60, description="As in create_food.")
        ] = None,
        manufacturer: Annotated[
            str | None, Field(min_length=1, max_length=120, description="As in create_food.")
        ] = None,
        per: Annotated[
            Literal["100g", "100ml"] | None,
            Field(
                description="Whether the figures are per 100 g or per 100 ml, as the "
                'source says ("100ml" for most drinks). Leave out if unsure.'
            ),
        ] = None,
        packages: Annotated[
            list[PackageChange] | None,
            Field(
                max_length=8,
                description="Packages to add or update, as read on the label or the "
                "product page. With `id` (from search_foods) only the fields you give "
                "change; without `id` it updates the format with the same net_quantity, "
                "or adds a new one, which needs `source` and should carry `reference` "
                '(the URL or "etiqueta de la bolsa"). `units` is how many the package '
                "says it holds, never a count from a photo; `unit_grams` only if the "
                "label declares the weight of one unit. `confirmed: true` only after the "
                "user's OK. Formats you leave out stay as they are.",
            ),
        ] = None,
        remove_package_ids: Annotated[
            list[int] | None,
            Field(max_length=8, description="Ids of formats to remove, only if the user said so."),
        ] = None,
        replace_packages: Annotated[
            bool,
            Field(
                description="true: `packages` (without ids) becomes the whole list and every "
                "other format goes. Only when the user says the old ones are wrong."
            ),
        ] = False,
        package_basis: Annotated[
            Literal["net", "drained"] | None,
            Field(
                description='What weight the figures per 100 g refer to: "net" (the contents '
                'as sold) or "drained" (needs a drained_grams). Only if the label says it.'
            ),
        ] = None,
    ) -> CorrectedFood:
        """Correct one of the user's own foods: its name, brand, identity (variant, state, retailer, manufacturer), barcode or figures.

        Only what you pass changes. Not for the shared catalogue, and never
        create another food instead of correcting this one; Fitit refuses a
        correction that would make it the same product as another of the
        user's foods, and figures that do not fit in 100 g. New figures need
        their source, like create_food, and Fitit refuses kcal that do not
        match the macros. Show the user the old → new figures and the source
        and wait for their OK first. Returns the food before and after: if it
        was provisional, every entry logged with it is redone
        (`redone_entries`); otherwise the diary keeps the figures it had.

        Packages (how it is sold) are corrected here too, on the same food:
        add or update with `packages`, remove with `remove_package_ids`,
        replace all with `replace_packages`. A change of packages alone never
        touches the figures, never marks a provisional food as reviewed and
        redoes no entry; the diary keeps its grams. Show the user the packages
        before → after and where you read them, and wait for their OK.
        """
        fix = FoodFix(
            name=name,
            brand=brand,
            barcode=barcode,
            kcal_100g=kcal_100g,
            protein_100g=protein_100g,
            fat_100g=fat_100g,
            carbs_100g=carbs_100g,
            fiber_100g=fiber_100g,
            source=source,
            source_kind=source_kind,
            variant=variant,
            state=state,
            retailer=retailer,
            manufacturer=manufacturer,
            per=per,
            packages=packages,
            remove_package_ids=remove_package_ids,
            replace_packages=replace_packages,
            package_basis=package_basis,
        )
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_food.correct_food(
                session, user_id, client_id, request_id, food_id, fix
            )

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    async def correct_measure(
        request_id: RequestId,
        food_id: Annotated[
            int, Field(description="The food's id, from search_foods, preview_food or get_day.")
        ],
        measure: Annotated[
            str,
            Field(
                min_length=1,
                max_length=40,
                description='The house measure as in log_food: "plato", "cuenco", "cucharón"...',
            ),
        ],
        grams: Annotated[
            float | None,
            Field(gt=0, le=2000, description="What ONE measure of this food weighs from now on."),
        ] = None,
        forget: Annotated[
            bool,
            Field(
                description="True to forget the user's measure instead: Fitit goes back to the "
                "food's own one, or asks for an estimate again. Not with grams."
            ),
        ] = False,
    ) -> CorrectedMeasure:
        """Correct or forget the user's usual weight of a house measure of one food.

        Only when the user says their usual measure is different ("my cuenco
        is 350 g", "that plate is always bigger") or wrong. A one-off amount
        ("today's cuenco was fuller, about 300 g") is not a correction: log it
        in grams and leave the measure alone. Nothing already logged changes.
        Works on catalogue foods too: the measure is the user's alone. Returns
        the weight before and the one that applies now (null: none).
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_food.correct_measure(
                session,
                user_id,
                client_id,
                request_id,
                food_id,
                measure,
                grams=grams,
                forget=forget,
            )


def _register_plan_tools(server: FastMCP, sessionmaker: async_sessionmaker, caller: Caller) -> None:
    """La primera consulta y el plan: el chat como nutricionista (docs/mcp-diseno.md §9)."""

    @server.tool(annotations=READS)
    async def get_profile() -> mcp_plan.Profile:
        """Read what a nutritionist would want in front of them before a consultation.

        The user's targets (null when not set, never zero), the weekdays they
        usually train, what they usually eat at each meal over the last 8 weeks
        (with the usual grams and on how many days; empty without a diary: do not
        guess habits), where they shop, their dishes, the plan in force and your notes about them.
        Read it before proposing a plan: build it from what they already eat.
        """
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            return await mcp_plan.read_profile(session, user_id, food_log_date(now_in_diary()))

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    async def save_notes(
        request_id: RequestId,
        notes: Annotated[
            str,
            Field(
                description=f"All your notes about the user, at most {mcp_plan.MAX_NOTES} "
                "characters: schedule, what they do not eat, where they slip, what they like "
                "to cook, and their suggestion preferences as rule 23 writes them. They "
                "replace the previous notes, so send them whole."
            ),
        ],
    ) -> mcp_plan.NotesOut:
        """Keep your notes about the user in Fitit, so any chat knows them without asking again.

        Like a nutritionist's file: what you learn in the consultation. Send the
        whole text each time; it replaces the notes. Tell the user what you noted.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_plan.save_notes(session, user_id, client_id, request_id, notes)

    Meals = Annotated[
        list[mcp_plan.MealIn],
        Field(
            max_length=60,
            description="Which dish goes in each meal: every meal (desayuno, comida, snack, "
            "cena) of every day, once. A meal without weekdays is every day.",
        ),
    ]
    NewDishes = Annotated[
        list[mcp_plan.NewDishIn],
        Field(
            default_factory=list,
            max_length=20,
            description="Dishes the user does not have yet, with their ingredients for one "
            "serving. A name the user already has is that dish.",
        ),
    ]

    @server.tool(annotations=READS)
    async def preview_plan(meals: Meals, dishes: NewDishes) -> mcp_plan.PlanPreview:
        """Show the week a plan would give, with Fitit's amounts, before saving it.

        A plan is the user's fixed menu: one dish for each meal of each weekday,
        the same every week until there is a new one. You say what to eat; Fitit
        says how much: each dish is scaled to its meal's part of the day's target,
        and every day is added up. Build it from what the user already eats
        (get_profile). New dishes bring their ingredients by name, matched like
        log_food; an ambiguous or missing one comes back in `unresolved` and that
        meal is not counted until you resolve it. A meal can be a cooking slot
        (`cooking`) instead of a dish: it keeps its part of the day for what the
        user likes to cook, and plan_dish fills it later. Propose two by default,
        Saturday's cena and Sunday's comida. Show the user the week, meal by
        meal with its grams, and the day's total against the target, then wait
        for their OK before save_plan. Saves nothing.
        """
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            return await mcp_plan.preview_plan(
                session, user_id, food_log_date(now_in_diary()), meals, dishes
            )

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    async def save_plan(
        request_id: RequestId,
        meals: Meals,
        dishes: NewDishes,
        user_confirmed: Annotated[
            bool,
            Field(
                description="True only when the user saw the preview with Fitit's amounts and "
                "said yes. Without it nothing is saved."
            ),
        ] = False,
    ) -> mcp_plan.PlanSaved:
        """Save the plan the user accepted, and schedule the days ahead with it.

        Send the same meals as the preview, with every ingredient of a new dish
        by the food_id the preview returned. It starts tomorrow: today and the
        days before keep what they had, and a plan saved on Sunday schedules the
        whole next week. It is the plan in force from then on, and the new
        dishes become the user's. Tell the user what is planned for tomorrow.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_plan.save_plan(
                session,
                user_id,
                client_id,
                request_id,
                food_log_date(now_in_diary()),
                meals,
                dishes,
                user_confirmed,
            )

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    async def plan_dish(
        request_id: RequestId,
        day: Annotated[date, Field(description="The food day (YYYY-MM-DD): today or later.")],
        slot: MealSlot,
        dish_id: Annotated[
            int | None, Field(description="One of the user's dishes (get_profile).")
        ] = None,
        dish: Annotated[
            mcp_plan.NewDishIn | None,
            Field(
                description="Instead of dish_id, a new dish: its name and its ingredients by "
                "name, matched like log_food. It is created and planned at once; with an "
                "ingredient Fitit cannot pin down, nothing is done and you are told its "
                "candidates. `fixed` for a dish cooked for pleasure that keeps its grams."
            ),
        ] = None,
    ) -> mcp_plan.PlanDishOut:
        """Put a dish in a planned meal that has not happened yet.

        To fill a cooking slot, change tomorrow's dish, or any meal of the plan
        from today on. In a cooking slot a dish is scaled to the part of the day
        the slot keeps; a fixed one keeps its grams and the rest of that day's
        unanswered meals make room. It changes what the plan says, not the
        diary: the meal stays to be confirmed. A meal that has passed or was
        already answered keeps its dish: what was eaten is corrected with
        edit_entry. Announce it and do it, like edit_entry: the answer has the
        day before and after. To undo, plan the previous dish again.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_plan.plan_dish(
                session,
                user_id,
                client_id,
                request_id,
                food_log_date(now_in_diary()),
                day,
                slot,
                dish_id,
                dish,
            )


def _register_shopping_tools(
    server: FastMCP, sessionmaker: async_sessionmaker, caller: Caller
) -> None:
    """La lista de la compra, sólo para leer (2026-12-06): mandarla a Taski es de la app."""

    @server.tool(annotations=READS)
    async def get_shopping_list(
        week: Annotated[
            date | None,
            Field(
                description="Any day (YYYY-MM-DD) of the planned week. Omit for the week "
                "to buy for: the coming one if it is planned, else this one."
            ),
        ] = None,
    ) -> mcp_plan.ShoppingList:
        """Read what to buy for a planned week: the app's own shopping list.

        One line per food with its brand, the grams to buy (bone or peel
        included), whole packages when Fitit knows the pack size (null: sold by
        weight), the shop to buy it at and its aisle, in the order a supermarket is walked. Meals out
        are not bought. `planned: false` means that week has no plan, so there
        is no list: say so, do not make one up. It only reads.
        """
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            return await mcp_plan.shopping_list(
                session, user_id, food_log_date(now_in_diary()), week
            )


def _register_recipe_tools(
    server: FastMCP, sessionmaker: async_sessionmaker, caller: Caller
) -> None:
    """Importar recetas desde un enlace (docs/importar-recetas.md)."""

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True))
    async def import_recipe(
        request_id: RequestId,
        url: Annotated[
            str,
            Field(
                min_length=1,
                max_length=2048,
                description="The recipe's link as the user shared it: a YouTube video or "
                "Short (any form of its link) or a web page.",
            ),
        ],
    ) -> mcp_recipe.ImportOut:
        """Read a recipe from a link the user shared («guárdala»). Fitit brings the text;
        you read it.

        For a YouTube video it brings the title and the description, and any recipe a
        link in the description publishes; for a web page, the recipe it publishes.
        When a Short has the recipe only in the video, it comes in `video_recipe`:
        tell the user it was read from the video. It can take up to a minute.
        Then write the recipe:
        - never add an ingredient the text does not mention;
        - an amount the text does not give, estimate it and mark that ingredient
          `estimated` (most videos list ingredients without amounts);
        - keep the source's servings; if it gives none, use 1 and its amounts for one;
        - keep each ingredient's own line from the text as `source_text`;
        - the source may be in English: write the name, the ingredients and the steps in
          Spanish, in grams, ml and °C. Ounces and pounds convert exactly; cups and spoons
          turned into grams are `estimated`. Only `source_text` stays as it came;
        - say how it is cooked: appliance, temperature and time, in `cooking` when you save.
        If the user already said to save it («guárdala»), save it with save_dish and
        this `attempt_id`; otherwise show it with preview_dish and this `attempt_id`, not
        in a table of yours, and wait. `already_saved` means the user already has a
        dish from this recipe. With an `error`, do what its `hint` says; if something
        looks wrong, diagnose_import with the attempt_id explains where it failed.
        Saves no dish.
        """
        async with sessionmaker() as session:
            user_id, client_id = await caller.reader(session)
            return await mcp_recipe.import_recipe(session, user_id, client_id, request_id, url)

    DishName = Annotated[str, Field(min_length=1, max_length=160, description="The dish's name.")]
    Ingredients = Annotated[
        list[mcp_recipe.RecipeIngredientIn],
        Field(
            min_length=1,
            max_length=30,
            description="The whole recipe, for `servings`, matched like log_food; best in "
            "grams. Mark what you estimated with `estimated` and keep the recipe's line in "
            "`source_text`.",
        ),
    ]
    Servings = Annotated[
        float,
        Field(gt=0, le=50, description="How many servings `ingredients` make. Fitit divides."),
    ]
    Fixed = Annotated[
        bool,
        Field(
            description="A dish the user cooks for pleasure and eats as it is: its grams are "
            "never scaled in the plan (same as plan_dish).",
        ),
    ]
    SourceUrl = Annotated[
        str | None,
        Field(max_length=2048, description="The recipe's link. Taken from the attempt if omitted."),
    ]
    AttemptId = Annotated[
        str | None, Field(max_length=32, description="The attempt_id import_recipe returned.")
    ]
    Notes = Annotated[
        str | None,
        Field(
            max_length=mcp_recipe.MAX_STEPS,
            description="The steps to cook it, complete, one per line, without numbering.",
        ),
    ]

    CookingSteps = Annotated[
        list[mcp_recipe.Cooking] | None,
        Field(
            max_length=8,
            description="How it is cooked, in order: each appliance or technique with its "
            "temperature and time. Always send it. Put «≈» before what you worked out "
            "(«≈ 180 °C»). Keep the source's appliance; do not turn an oven into an air fryer "
            "unless the user asks.",
        ),
    ]

    @server.tool(annotations=READS, meta={"ui": {"resourceUri": PREVIEW_CARD_URI}})
    async def preview_dish(
        name: DishName,
        ingredients: Ingredients,
        servings: Servings = 1,
        fixed: Fixed = False,
        source_url: SourceUrl = None,
        import_attempt_id: AttemptId = None,
        notes: Notes = None,
        cooking: CookingSteps = None,
    ) -> mcp_recipe.DishPreview:
        """Show a recipe with Fitit's figures, without saving it or planning it.

        Each ingredient comes back with its food_id, grams, figures and whether it is
        estimated, and the dish adds up per serving (null when a figure is unknown,
        never zero). An ambiguous or missing ingredient comes back in `unresolved`
        with its candidates: choose one and preview again by food_id. Use it to show a
        recipe the user has not said to save, with its steps in `notes` and `cooking`: a
        chat that can shows it as a card the user corrects and saves with a tap, so do
        not write the ingredients again. It is not a step you need before save_dish.
        """
        spec = mcp_recipe.DishSpec(
            name=name,
            ingredients=ingredients,
            servings=servings,
            fixed=fixed,
            source_url=source_url,
            import_attempt_id=import_attempt_id,
            notes=notes,
            cooking=cooking or [],
        )
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            return await mcp_recipe.preview_dish(session, user_id, spec)

    @server.tool(annotations=READS)
    async def get_dish(
        name: Annotated[
            str | None, Field(max_length=160, description="Its name, or words of it.")
        ] = None,
        dish_id: Annotated[int | None, Field(description="Its id, if you have it.")] = None,
    ) -> mcp_recipe.RecipeRead:
        """Read one of the user's recipes whole: ingredients, servings, steps and link.

        For cooking it ("¿cómo era la pizza?") or before changing it with save_dish.
        A name that fits several gives them in `candidates`: ask which one.
        """
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            return await mcp_recipe.get_dish(session, user_id, dish_id, name)

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        ),
        meta={"ui": {"resourceUri": RECIPE_CARD_URI}},
    )
    async def save_dish(
        request_id: RequestId,
        name: DishName | None = None,
        ingredients: Ingredients | None = None,
        servings: Servings | None = None,
        notes: Notes = None,
        cooking: CookingSteps = None,
        source_url: SourceUrl = None,
        dish_id: Annotated[
            int | None,
            Field(
                description="The saved recipe to correct. What you do not send stays as it "
                "was; `ingredients`, if sent, are all of them. Omit it for a new recipe."
            ),
        ] = None,
        fixed: Annotated[
            bool | None,
            Field(
                description="A dish the user cooks for pleasure and eats as it is: its grams "
                "are never scaled in the plan (same as plan_dish)."
            ),
        ] = None,
        import_attempt_id: AttemptId = None,
        user_confirmed: Annotated[
            bool,
            Field(
                description="True when the user said to save it («guárdala», «sí»). Without it "
                "nothing is saved."
            ),
        ] = False,
        replace: Annotated[
            bool,
            Field(
                description="Correct the recipe already saved from this same link. With its "
                "`dish_id` it is not needed."
            ),
        ] = False,
    ) -> mcp_recipe.DishSaved:
        """Save a recipe of the user, or correct one, without planning or logging it.

        Send everything in one call, steps and `cooking` too, and do not call again
        to add what the user did not ask for: each call shows them another card. A new
        one needs its name and ingredients. An ingredient
        Fitit does not recognise is saved without figures and comes back in
        `unresolved`; the recipe's total is unknown until you resolve it with this
        same tool and its `dish_id`. Correcting never changes what was already eaten.
        A recipe already saved from the same link is given back as it is.
        """
        said = {
            "name": name,
            "ingredients": ingredients and [i.model_dump(mode="json") for i in ingredients],
            "servings": servings,
            "notes": notes,
            "cooking": cooking and [c.model_dump(mode="json") for c in cooking],
            "source_url": source_url,
            "fixed": fixed,
            "import_attempt_id": import_attempt_id,
        }
        given = {k: v for k, v in said.items() if v is not None}
        async with sessionmaker() as session:
            user_id, client_id = await caller.writer(session)
            return await mcp_recipe.save_dish(
                session, user_id, client_id, request_id, given, user_confirmed, replace, dish_id
            )

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True))
    async def diagnose_import(
        attempt_id: Annotated[
            str | None, Field(max_length=32, description="One attempt: its trace, step by step.")
        ] = None,
        url: Annotated[
            str | None, Field(max_length=2048, description="The last attempts of this link.")
        ] = None,
        rerun: Annotated[
            bool,
            Field(
                description="With url: read it again now, verbose (headers, the first "
                "characters, the JSON-LD types found). It does not count as an import."
            ),
        ] = False,
        summary: Annotated[
            bool, Field(description="Aggregate of the last `days`: what fails and where.")
        ] = False,
        days: Annotated[int, Field(ge=1, le=90)] = 30,
        selftest: Annotated[
            bool,
            Field(description="Check the server's set-up: the YouTube key, quota and internet."),
        ] = False,
    ) -> mcp_recipe.Diagnosis:
        """Explain why a recipe import went wrong, or how imports are going. Ask one thing.

        `findings` says it in short sentences: tell the user the cause in plain words.
        Use it when import_recipe fails or brings something odd; `summary` every so
        often decides what to improve.
        """
        async with sessionmaker() as session:
            user_id, _ = await caller.reader(session)
            return await mcp_recipe.diagnose(
                session,
                user_id,
                attempt_id=attempt_id,
                url=url,
                rerun=rerun,
                summary=summary,
                days=days,
                selftest=selftest,
            )
