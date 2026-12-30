"""Traer el texto de una receta desde un enlace (docs/importar-recetas.md).

Aquí sólo se **trae texto** —la descripción de un vídeo de YouTube, la receta
JSON-LD de un blog— y se apunta qué pasó en cada paso. Interpretarlo y estimar
lo que falta es del chat; casar y guardar, de `mcp_recipe.py`.

El modelo es el último recurso: si ni la descripción ni sus enlaces traen receta,
`watch` (lo pone quien llama) transcribe la del vídeo. También trae texto: ni
interpreta ni completa.

YouTube se lee por la Data API v3 con clave, nunca la página: desde una IP de
nube la página no se sirve de forma fiable y la API sí. Las webs, por su JSON-LD
y con `fetch_page`, que comprueba adónde lleva de verdad cada enlace (SSRF): las
URLs llegan del chat o de una descripción que escribió cualquiera.

Lo que sale a la red pasa por `YOUTUBE_TRANSPORT` y `fetch_page`, que los tests
sustituyen.
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from .recipe_page import (
    PageUnreachable,
    RecipeDetails,
    fetch_page,
    jsonld_summary,
    read_recipe_details,
)
from .recipe_video import VideoRecipe

# --- Límites ------------------------------------------------------------------

API_TIMEOUT = 5.0
WEB_TIMEOUT = 8.0
TOTAL_BUDGET = 20.0
MAX_LINKS = 3
# Hasta cuánto dura un vídeo que se le da a leer al modelo: lo que un Short.
VIDEO_MAX_SECONDS = 180
DETAIL_MAX = 300
VERBOSE_BODY = 500
YOUTUBE_API = "https://www.googleapis.com/youtube/v3/videos"
YOUTUBE_OEMBED = "https://www.youtube.com/oembed"
# Para el autodiagnóstico: «Me at the zoo», el primer vídeo de YouTube. Público
# desde 2005; si un día no está, la prueba lo dice como VIDEO_NOT_FOUND y se
# distingue de un problema de clave.
SELFTEST_VIDEO_ID = "jNQXAC9IVRw"

# Los tests lo sustituyen por un `httpx.MockTransport`.
YOUTUBE_TRANSPORT: httpx.AsyncBaseTransport | None = None

# Enlaces de una descripción que no son recetas: redes, tiendas y acortadores
# de afiliados. Se compara por sufijo de dominio. `RECIPE_IMPORT_SKIP_DOMAINS`
# (separados por comas) añade más sin tocar código.
SKIP_DOMAINS = (
    "instagram.com", "tiktok.com", "facebook.com", "fb.com", "fb.me", "twitter.com", "x.com",
    "threads.net", "youtube.com", "youtu.be", "pinterest.com", "pinterest.es", "pin.it",
    "linktr.ee", "beacons.ai", "patreon.com", "twitch.tv", "discord.gg", "discord.com",
    "spotify.com", "snapchat.com", "whatsapp.com", "wa.me", "t.me", "telegram.me",
    "amazon.com", "amazon.es", "amazon.co.uk", "amazon.de", "amazon.fr", "amazon.it",
    "amzn.to", "amzn.eu", "a.co", "geni.us", "shrsl.com", "rstyle.me", "howl.me",
    "liketk.it", "shopstyle.it", "go.magik.ly", "aliexpress.com", "s.click.aliexpress.com",
    "ebay.com", "ebay.es", "etsy.com", "shopmy.us", "kit.co", "teespring.com",
)


def skip_domains() -> tuple[str, ...]:
    extra = os.environ.get("RECIPE_IMPORT_SKIP_DOMAINS", "")
    return SKIP_DOMAINS + tuple(d.strip().lower() for d in extra.split(",") if d.strip())


# --- Códigos ------------------------------------------------------------------

# Lo que se le dice al chat con cada código: qué hacer, no qué pasó por dentro.
HINTS = {
    "INVALID_URL": "That is not a link Fitit can read: ask the user for the recipe's link "
    "(a YouTube video or a web page).",
    "VIDEO_NOT_FOUND": "YouTube does not have that video: check the link with the user. If it "
    "is private, ask them for the ingredients or a screenshot of them.",
    "VIDEO_PRIVATE": "The video is private and cannot be read: ask the user for a public link, "
    "the ingredients or a screenshot of them.",
    "API_KEY_MISSING": "YOUTUBE_API_KEY is not set on the server, so YouTube cannot be read. "
    "Tell the user; meanwhile ask them for the ingredients or a screenshot.",
    "API_KEY_INVALID": "YouTube rejects the server's YOUTUBE_API_KEY. Tell the user it needs "
    "fixing (diagnose_import with selftest says more); meanwhile ask for the ingredients.",
    "QUOTA_EXCEEDED": "Fitit's YouTube quota for today is spent; it resets tomorrow. Ask the "
    "user for the ingredients or a screenshot meanwhile.",
    "UPSTREAM_TIMEOUT": "The source took too long to answer. Try once more; if it fails again, "
    "ask the user for the ingredients.",
    "UPSTREAM_UNREACHABLE": "The page could not be opened. Ask the user for the ingredients or "
    "a screenshot of them.",
    "NO_JSONLD": "The page does not publish its recipe in a form Fitit reads. Ask the user to "
    "paste the ingredients or send a screenshot of them (captura).",
    "NO_RECIPE_TEXT": "There is no recipe to read: neither the description nor a linked "
    "page lists ingredients, and it could not be read from the video (`warnings` says why). Ask the user for a screenshot (captura) of the ingredients or to "
    "say them.",
}


def hint_for(code: str) -> str:
    if code.startswith("UPSTREAM_HTTP_"):
        return (
            f"The source answered HTTP {code.rsplit('_', 1)[-1]}. Ask the user for the "
            "ingredients or a screenshot of them."
        )
    return HINTS[code]


class ImportFailed(Exception):
    def __init__(self, code: str, http_status: int | None = None, detail: str | None = None):
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.detail = detail


# --- Traza --------------------------------------------------------------------


@dataclass
class Step:
    name: str
    status: str  # 'ok' | 'warn' | 'error'
    code: str | None = None
    http_status: int | None = None
    duration_ms: int = 0
    detail: str | None = None
    domain: str | None = None
    # Sólo con `verbose`: cabeceras, primeros caracteres y tipos JSON-LD.
    verbose: dict | None = None

    def as_dict(self) -> dict:
        out = asdict(self)
        if out["verbose"] is None:
            del out["verbose"]
        return out


class Trace:
    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self.steps: list[Step] = []
        self.started = time.monotonic()

    def remaining(self) -> float:
        return TOTAL_BUDGET - (time.monotonic() - self.started)

    def add(self, step: Step, started: float) -> Step:
        step.duration_ms = int((time.monotonic() - started) * 1000)
        if step.detail is not None:
            step.detail = step.detail[:DETAIL_MAX]
        if not self.verbose:
            step.verbose = None
        self.steps.append(step)
        return step


# --- Normalizar ---------------------------------------------------------------

_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_HOSTS = ("youtube.com", "youtube-nocookie.com")
_TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|igsh|igshid|si|is|mc_cid|mc_eid|ref|ref_src)$")


@dataclass
class Source:
    kind: str  # 'youtube' | 'web'
    url: str
    canonical_url: str
    video_id: str | None = None


def normalize(raw: str) -> Source:
    """El enlace como lo guarda Fitit, o `ImportFailed('INVALID_URL')`.

    Un vídeo es el mismo por cualquiera de sus enlaces (`/shorts/ID`,
    `watch?v=ID`, `youtu.be/ID`, con `?si=`, `&t=`…): su URL canónica es
    `https://www.youtube.com/watch?v=<id>`. Una web pierde el fragmento y los
    parámetros de seguimiento."""
    text = (raw or "").strip()
    if text and "://" not in text and re.match(r"^[\w.-]+\.[a-z]{2,}(/|$)", text, re.I):
        text = "https://" + text
    try:
        parts = urlsplit(text)
    except ValueError as exc:
        raise ImportFailed("INVALID_URL") from exc
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or "." not in host:
        raise ImportFailed("INVALID_URL")
    video_id = _video_id(host, parts)
    if video_id is not None:
        return Source(
            kind="youtube",
            url=text,
            canonical_url=f"https://www.youtube.com/watch?v={video_id}",
            video_id=video_id,
        )
    if host == "youtu.be" or any(host == h or host.endswith("." + h) for h in _YOUTUBE_HOSTS):
        # Un enlace de YouTube que no es un vídeo (un canal, una lista).
        raise ImportFailed("INVALID_URL", detail="youtube link without a video id")
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING.match(k)]
    canonical = urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path or "/", urlencode(query), "")
    )
    fetchable = urlunsplit((parts.scheme, parts.netloc, parts.path or "/", parts.query, ""))
    return Source(kind="web", url=fetchable, canonical_url=canonical)


def canonical_or_none(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        return normalize(raw).canonical_url
    except ImportFailed:
        return None


def _video_id(host: str, parts) -> str | None:
    candidate = None
    if host == "youtu.be":
        candidate = parts.path.strip("/").split("/")[0]
    elif any(host == h or host.endswith("." + h) for h in _YOUTUBE_HOSTS):
        segments = [s for s in parts.path.split("/") if s]
        if segments[:1] == ["watch"]:
            candidate = dict(parse_qsl(parts.query)).get("v")
        elif len(segments) >= 2 and segments[0] in ("shorts", "embed", "live", "v", "e"):
            candidate = segments[1]
    if candidate and _VIDEO_ID.match(candidate):
        return candidate
    return None


def domain_of(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host.removeprefix("www.")


# --- Leer la descripción -------------------------------------------------------

_URL = re.compile(r"https?://[^\s<>\"'()\[\]{}]+", re.IGNORECASE)
_INGREDIENTS_WORD = re.compile(r"\bingredient(?:e|es|s)?\b", re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:[-•*·▪●◦–—✅✔️☑️🔸🔹]|\d+[.)]\s)\s*\S", re.MULTILINE)
_NOISE = re.compile(r"(#\w+|@\w+|https?://\S+)", re.UNICODE)
# Palabras que, sin sección de ingredientes, hacen falta para que una
# descripción cuente como texto de receta y no como un saludo con hashtags.
MIN_WORDS = 25


def links_in(description: str) -> list[str]:
    """Los enlaces de la descripción que pueden ser una receta, en orden y sin
    repetir: fuera redes, tiendas y acortadores de afiliados."""
    skip = skip_domains()
    out: list[str] = []
    for match in _URL.finditer(description or ""):
        url = match.group().rstrip(".,;:!?»”’)")
        host = domain_of(url)
        if not host or any(host == d or host.endswith("." + d) for d in skip):
            continue
        if url not in out:
            out.append(url)
    return out


def all_links(description: str) -> list[str]:
    return list(dict.fromkeys(m.group() for m in _URL.finditer(description or "")))


def has_ingredient_section(description: str | None) -> bool:
    """Heurística barata e informativa: dice «ingredientes» o trae una lista."""
    if not description:
        return False
    return bool(_INGREDIENTS_WORD.search(description)) or len(_BULLET.findall(description)) >= 3


def is_recipe_text(description: str | None) -> bool:
    """Si la descripción da algo que leer como receta. Sólo hashtags, menciones
    y enlaces no es receta."""
    if not description:
        return False
    if has_ingredient_section(description):
        return True
    words = _NOISE.sub(" ", description).split()
    return len(words) >= MIN_WORDS


# --- Resultado ----------------------------------------------------------------


@dataclass
class Linked:
    url: str
    name: str | None
    yield_text: str | None
    ingredients: list[str]
    instructions_summary: str | None


@dataclass
class Imported:
    """Lo que trajo un intento. `error` es el código si no hay nada que leer."""

    input_url: str
    source: Source | None = None
    title: str | None = None
    channel: str | None = None
    language: str | None = None
    description: str | None = None
    has_ingredient_section: bool | None = None
    linked: list[Linked] = field(default_factory=list)
    # La receta leída del vídeo; `None` si no hizo falta o no se pudo.
    video: VideoRecipe | None = None
    warnings: list[dict] = field(default_factory=list)
    error: str | None = None
    error_detail: str | None = None
    links_found: int = 0
    links_tried: int = 0
    jsonld_found: int = 0
    steps: list[Step] = field(default_factory=list)

    @property
    def result(self) -> str:
        if self.error:
            return "error"
        return "partial" if self.warnings else "ok"


# --- YouTube ------------------------------------------------------------------

_KEY_REASONS = {
    "keyinvalid", "api_key_invalid", "keyexpired", "api_key_expired", "accessnotconfigured",
    "service_disabled", "api_key_service_blocked", "api_key_http_referrer_blocked",
    "api_key_ip_address_blocked", "ipreferblocked", "iprefererblocked",
}
_QUOTA_REASONS = {"quotaexceeded", "dailylimitexceeded", "ratelimitexceeded", "rate_limit_exceeded"}


def _youtube_error(response: httpx.Response) -> ImportFailed:
    """El código estable de una respuesta de error de la Data API."""
    try:
        error = response.json().get("error", {})
    except ValueError:
        error = {}
    reasons = {
        str(item.get("reason", "")).lower()
        for key in ("errors", "details")
        for item in error.get(key, []) or []
        if isinstance(item, dict)
    }
    message = str(error.get("message", ""))
    detail = f"HTTP {response.status_code}: {message}"[:DETAIL_MAX]
    if reasons & _QUOTA_REASONS:
        return ImportFailed("QUOTA_EXCEEDED", response.status_code, detail)
    if reasons & _KEY_REASONS or "api key" in message.lower():
        return ImportFailed("API_KEY_INVALID", response.status_code, detail)
    return ImportFailed(f"UPSTREAM_HTTP_{response.status_code}", response.status_code, detail)


_DURATION = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


def seconds_of(duration: str | None) -> int | None:
    """Los segundos de una duración de YouTube («PT2M53S»). `None` si no se
    entiende o es cero, que es lo que da un directo: no se sabe cuánto dura."""
    match = _DURATION.match(duration or "")
    if match is None:
        return None
    days, hours, minutes, seconds = (int(g or 0) for g in match.groups())
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds or None


async def youtube_video(video_id: str, key: str, trace: Trace) -> tuple[dict, int | None]:
    """El `snippet` del vídeo por la Data API y lo que dura en segundos, con su
    paso en la traza."""
    started = time.monotonic()
    step = Step(name="yt_api", status="ok", domain="googleapis.com")
    try:
        if not key:
            raise ImportFailed("API_KEY_MISSING", detail="YOUTUBE_API_KEY is empty")
        try:
            async with httpx.AsyncClient(
                transport=YOUTUBE_TRANSPORT, timeout=min(API_TIMEOUT, max(trace.remaining(), 1))
            ) as client:
                response = await client.get(
                    YOUTUBE_API,
                    params={"part": "snippet,status,contentDetails", "id": video_id},
                    # En cabecera y no en la query: httpx apunta la dirección
                    # entera en el log, y con ella iba la clave.
                    headers={"x-goog-api-key": key},
                )
        except httpx.TimeoutException as exc:
            raise ImportFailed("UPSTREAM_TIMEOUT", detail="YouTube Data API") from exc
        except httpx.HTTPError as exc:
            raise ImportFailed("UPSTREAM_UNREACHABLE", detail=str(exc) or type(exc).__name__) from exc
        step.http_status = response.status_code
        if trace.verbose:
            step.verbose = {"headers": _headers(response), "body": response.text[:VERBOSE_BODY]}
        if response.status_code != 200:
            raise _youtube_error(response)
        items = response.json().get("items") or []
        if not items:
            raise await _missing_video(video_id, trace)
        item = items[0]
        if (item.get("status") or {}).get("privacyStatus") == "private":
            raise ImportFailed("VIDEO_PRIVATE", detail="privacyStatus: private")
        snippet = item.get("snippet") or {}
        description = snippet.get("description") or ""
        step.detail = f"description {len(description)} chars"
        if trace.verbose:
            step.verbose["description"] = description[:VERBOSE_BODY]
        return snippet, seconds_of((item.get("contentDetails") or {}).get("duration"))
    except ImportFailed as failed:
        step.status, step.code = "error", failed.code
        step.http_status = failed.http_status or step.http_status
        step.detail = failed.detail
        raise
    finally:
        trace.add(step, started)


async def _missing_video(video_id: str, trace: Trace) -> ImportFailed:
    """La API no devuelve los vídeos privados con una clave: es lo mismo que uno
    que no existe. oEmbed sí los distingue (401/403 privado, 404 no existe).
    Si oEmbed no contesta, se dice que no se encuentra, y la pista menciona que
    puede ser privado."""
    started = time.monotonic()
    step = Step(name="yt_oembed", status="ok", domain="youtube.com")
    try:
        async with httpx.AsyncClient(
            transport=YOUTUBE_TRANSPORT, timeout=min(API_TIMEOUT, max(trace.remaining(), 1))
        ) as client:
            response = await client.get(
                YOUTUBE_OEMBED,
                params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"},
            )
        step.http_status = response.status_code
        if response.status_code in (401, 403):
            step.detail = "oEmbed refuses: private"
            return ImportFailed("VIDEO_PRIVATE", response.status_code, "oEmbed refuses: private")
        step.detail = f"oEmbed HTTP {response.status_code}"
        return ImportFailed("VIDEO_NOT_FOUND", detail="videos.list returned no items")
    except httpx.HTTPError as exc:
        step.status, step.detail = "warn", f"oEmbed unreachable: {type(exc).__name__}"
        return ImportFailed("VIDEO_NOT_FOUND", detail="videos.list returned no items")
    finally:
        trace.add(step, started)


def _headers(response: httpx.Response) -> dict:
    keep = ("content-type", "server", "date", "x-goog-api-client", "cf-mitigated", "retry-after")
    return {k: response.headers[k] for k in keep if k in response.headers}


# --- Webs ---------------------------------------------------------------------

PageFetcher = Callable[..., Awaitable[str]]


async def read_page(url: str, trace: Trace) -> RecipeDetails | None:
    """La receta JSON-LD de `url` (`None` si la página no publica ninguna), con
    los pasos `link_fetch` y `jsonld_parse` en la traza. Un fallo de red o de
    estado sube como `ImportFailed`."""
    started = time.monotonic()
    domain = domain_of(url)
    step = Step(name="link_fetch", status="ok", domain=domain, detail=domain)
    meta: dict = {}
    try:
        budget = min(WEB_TIMEOUT, trace.remaining())
        if budget <= 0.5:
            raise ImportFailed("UPSTREAM_TIMEOUT", detail=f"{domain}: no time left")
        try:
            html = await fetch_page(url, timeout=budget, meta=meta)
        except PageUnreachable as exc:
            status = meta.get("status")
            reason = str(exc)
            if isinstance(exc.__cause__, httpx.TimeoutException):
                raise ImportFailed("UPSTREAM_TIMEOUT", detail=f"{domain}: timeout") from exc
            if reason.startswith("HTTP ") and status:
                raise ImportFailed(f"UPSTREAM_HTTP_{status}", status, f"{domain}: {reason}") from exc
            raise ImportFailed("UPSTREAM_UNREACHABLE", status, f"{domain}: {reason}") from exc
        step.http_status = meta.get("status", 200)
        step.detail = f"{domain}: {len(html)} chars"
        if trace.verbose:
            step.verbose = {"headers": meta.get("headers", {}), "body": html[:VERBOSE_BODY]}
    except ImportFailed as failed:
        step.status, step.code = "error", failed.code
        step.http_status = failed.http_status or meta.get("status")
        step.detail = failed.detail
        if trace.verbose:
            step.verbose = {"headers": meta.get("headers", {})}
        raise
    finally:
        trace.add(step, started)

    started = time.monotonic()
    blocks, types = jsonld_summary(html)
    recipe = read_recipe_details(html)
    parse = Step(
        name="jsonld_parse",
        status="ok" if recipe else "warn",
        code=None if recipe else "NO_JSONLD",
        domain=domain,
        detail=f"{domain}: {blocks} JSON-LD blocks, "
        + (f"recipe with {len(recipe.ingredients)} ingredients" if recipe else "no Recipe"),
    )
    if trace.verbose:
        parse.verbose = {"types": types}
    trace.add(parse, started)
    return recipe


# --- El vídeo ------------------------------------------------------------------

# Lee la receta de un vídeo, por su URL canónica. Si no puede, `ImportFailed` con
# `VIDEO_READ_OFF`, `VIDEO_READ_QUOTA`, `VIDEO_READ_FAILED` o `VIDEO_NO_RECIPE`.
VideoWatcher = Callable[[str], Awaitable[VideoRecipe]]


async def read_video(
    url: str, seconds: int | None, watch: VideoWatcher, trace: Trace
) -> VideoRecipe:
    """La receta que se dice o se ve en el vídeo, con el paso `video_read` en la
    traza: cuántos ingredientes, nunca cuáles."""
    started = time.monotonic()
    step = Step(name="video_read", status="ok", domain="youtube.com")
    lasts = f"{seconds} s" if seconds else "unknown duration"
    try:
        if seconds is None or seconds > VIDEO_MAX_SECONDS:
            raise ImportFailed("VIDEO_TOO_LONG", detail=f"{lasts}, the limit is {VIDEO_MAX_SECONDS} s")
        recipe = await watch(url)
        step.detail = f"{lasts}, {len(recipe.ingredients)} ingredients"
        return recipe
    except ImportFailed as failed:
        # Un aviso y no un error: el que falla es el último recurso, y lo que se
        # le cuenta al chat es que no hay receta que leer.
        step.status, step.code, step.detail = "warn", failed.code, failed.detail
        raise
    finally:
        trace.add(step, started)


# --- El intento ---------------------------------------------------------------


async def run(url: str, key: str, watch: VideoWatcher, *, verbose: bool = False) -> Imported:
    """Un intento de importar `url`: lo que se trajo y la traza, nunca una
    excepción. Resultados parciales antes que fallo total: si la descripción
    llega y un enlace falla, se devuelve la descripción con un aviso."""
    trace = Trace(verbose=verbose)
    out = Imported(input_url=url)
    try:
        started = time.monotonic()
        try:
            out.source = normalize(url)
        except ImportFailed as failed:
            trace.add(Step("normalize", "error", failed.code, detail=failed.detail), started)
            raise
        trace.add(
            Step("normalize", "ok", detail=f"{out.source.kind}: {out.source.canonical_url}"),
            started,
        )
        if out.source.kind == "youtube":
            await _from_youtube(out, key, watch, trace)
        else:
            await _from_web(out, trace)
    except ImportFailed as failed:
        out.error = failed.code
        out.error_detail = failed.detail
    out.steps = trace.steps
    return out


async def _from_youtube(out: Imported, key: str, watch: VideoWatcher, trace: Trace) -> None:
    snippet, seconds = await youtube_video(out.source.video_id, key, trace)
    out.title = snippet.get("title")
    out.channel = snippet.get("channelTitle")
    out.language = snippet.get("defaultAudioLanguage") or snippet.get("defaultLanguage")
    out.description = snippet.get("description") or None
    out.has_ingredient_section = has_ingredient_section(out.description)
    links = links_in(out.description or "")
    out.links_found = len(links)
    for link in links[:MAX_LINKS]:
        out.links_tried += 1
        try:
            recipe = await read_page(link, trace)
        except ImportFailed as failed:
            out.warnings.append({"code": failed.code, "url": link, "detail": failed.detail})
            continue
        if recipe is None:
            out.warnings.append({"code": "NO_JSONLD", "url": link, "detail": None})
            continue
        out.jsonld_found += 1
        out.linked.append(_linked(link, recipe))
    if out.linked or is_recipe_text(out.description):
        return
    try:
        out.video = await read_video(out.source.canonical_url, seconds, watch, trace)
    except ImportFailed as failed:
        out.warnings.append({"code": failed.code, "url": None, "detail": failed.detail})
        raise ImportFailed(
            "NO_RECIPE_TEXT",
            detail=f"description {len(out.description or '')} chars, {out.links_found} links",
        ) from failed


async def _from_web(out: Imported, trace: Trace) -> None:
    out.links_found = out.links_tried = 1
    recipe = await read_page(out.source.url, trace)
    if recipe is None:
        raise ImportFailed("NO_JSONLD", detail=domain_of(out.source.url))
    out.jsonld_found = 1
    out.linked.append(_linked(out.source.url, recipe))


def _linked(url: str, recipe: RecipeDetails) -> Linked:
    return Linked(
        url=url,
        name=recipe.name,
        yield_text=recipe.yield_text,
        ingredients=recipe.ingredients,
        instructions_summary=recipe.instructions_summary,
    )
