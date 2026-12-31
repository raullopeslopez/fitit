"""Las tiendas que hay cerca, según OpenStreetMap (docs/super-cercanos.md).

Se pregunta a Overpass desde el servidor, y **dónde estás no se guarda**: llega en
el cuerpo de la petición, sale redondeado a unos kilómetros cuadrados y no se
escribe ni en la base ni en los registros.

Se elige cadena, no tienda: de cada una queda la más próxima. Qué es una cadena lo
dicen los datos (`brand:wikidata`, `brand`), no una lista nuestra, para que valga en
cualquier país.
"""

from __future__ import annotations

import asyncio
import math
import re
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

import httpx

from .naming import fold_exercise_name as fold
from .openfoodfacts import USER_AGENT
from .product_identity import CHAINS

OVERPASS = "https://overpass-api.de/api/interpreter"
# Los tests lo sustituyen por un `httpx.MockTransport`.
TRANSPORT: httpx.AsyncBaseTransport | None = None
TIMEOUT = 12.0

# Hasta dónde se mira, en metros. Con menos de `ENOUGH` cadenas se amplía solo: en
# un pueblo, la tienda de siempre puede estar en el de al lado. Los dos últimos
# salen de una misma consulta, que incluye las tiendas de barrio: allí, el
# supermercado suele estar apuntado como una de ellas.
NEAR = 1_500
FAR = (5_000, 15_000)
ENOUGH = 3
MAX_NEARBY = 12
# En el centro de una ciudad hay más sitios que filas. Las cadenas van primero, y
# quedan huecos para el mercado o la tienda sin cadena.
MAX_CHAINS = 9

# Dos decimales son ~1,1 km: bastan para preguntar por una zona sin decir la calle.
# El redondeo aparta el centro hasta ~800 m, y eso se suma al radio que se pide.
DECIMALS = 2
MARGIN = 800

# Las tiendas no se mudan en un día, y Overpass es un servicio público y gratuito.
CACHE: OrderedDict[tuple[float, float, int], tuple[float, list[dict]]] = OrderedDict()
CACHE_SECONDS = 24 * 3600
CACHE_MAX = 256
RETRY_SECONDS = 2.0
# Overpass da dos turnos a la vez por dirección, y aquí todos salimos por la misma.
_TURNS = asyncio.Semaphore(2)

Finder = Callable[[float, float, int], Awaitable[list[dict]]]


class Unreachable(Exception):
    """No se pudo preguntar, o contestó a medias. No es «aquí no hay tiendas»."""


@dataclass(frozen=True)
class Nearby:
    name: str
    metres: int
    lat: float
    lon: float
    chain: bool = False


async def find_shops(lat: float, lon: float, metres: int) -> list[dict]:
    """Los supermercados y mercados de una zona, tal como están en el mapa."""
    around = f"(around:{metres},{lat},{lon})"
    kinds = "[shop=supermarket]" if metres <= NEAR + MARGIN else '[shop~"^(supermarket|convenience)$"]'
    query = (
        f"[out:json][timeout:10];(nwr{kinds}{around};"
        f"nwr[amenity=marketplace]{around};);out tags center 800;"
    )
    try:
        async with _TURNS, httpx.AsyncClient(timeout=TIMEOUT, transport=TRANSPORT) as client:
            for last in (False, True):
                response = await client.post(OVERPASS, data={"data": query}, headers={"User-Agent": USER_AGENT})
                # Ocupado: lo pide así, y a los dos segundos suele haber turno.
                if last or response.status_code not in (429, 504):
                    break
                await asyncio.sleep(RETRY_SECONDS)
            response.raise_for_status()
            body = response.json()
            elements = body["elements"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise Unreachable(type(exc).__name__) from exc
    if body.get("remark"):
        raise Unreachable("a medias")
    found = []
    for element in elements:
        place = element.get("center") or element
        if "lat" in place and "lon" in place:
            found.append({"lat": place["lat"], "lon": place["lon"], "tags": element.get("tags", {})})
    return found


async def nearby(lat: float, lon: float, finder: Finder, mine: Sequence[str] = ()) -> list[Nearby]:
    """Las cadenas de alrededor, la más cercana delante. Las que ya son tuyas
    (`mine`) salen siempre que estén."""
    shops = by_chain(await _area(lat, lon, NEAR + MARGIN, finder), lat, lon, NEAR)
    if len(shops) < ENOUGH:
        area = await _area(lat, lon, FAR[-1] + MARGIN, finder)
        for radius in FAR:
            shops = by_chain(area, lat, lon, radius)
            if len(shops) >= ENOUGH:
                break
    return _fit(shops, {_plain(name) for name in mine})


def _fit(shops: list[Nearby], mine: set[str]) -> list[Nearby]:
    if len(shops) <= MAX_NEARBY:
        return shops
    own = [s for s in shops if _plain(s.name) in mine]
    chains = own + [s for s in shops if s.chain and s not in own]
    others = [s for s in shops if not s.chain and s not in own]
    kept = chains[: max(MAX_CHAINS, MAX_NEARBY - len(others))]
    kept += others[: MAX_NEARBY - len(kept)]
    return sorted(kept, key=lambda s: s.metres)


async def _area(lat: float, lon: float, metres: int, finder: Finder) -> list[dict]:
    key = (round(lat, DECIMALS), round(lon, DECIMALS), metres)
    kept = CACHE.get(key)
    if kept and time.monotonic() - kept[0] < CACHE_SECONDS:
        return kept[1]
    found = await finder(*key)
    CACHE[key] = (time.monotonic(), found)
    CACHE.move_to_end(key)
    while len(CACHE) > CACHE_MAX:
        CACHE.popitem(last=False)
    return found


def by_chain(elements: list[dict], lat: float, lon: float, radius: int) -> list[Nearby]:
    """De cada cadena, su tienda más próxima dentro del radio."""
    placed = []
    for element in elements:
        tags = element["tags"]
        label = " ".join((tags.get("brand") or tags.get("name") or "").split())
        metres = distance(lat, lon, element["lat"], element["lon"])
        if label and metres <= radius:
            placed.append((metres, label, tags.get("brand:wikidata"), bool(tags.get("brand")), element))

    # Los nombres de cadena que hay en la zona, el más corto delante: «Migros»
    # recoge a «Migros Partner». Sólo entre cadenas: «Mercado» no es «Mercado Central».
    brands = sorted({_plain(label) for _, label, _, chain, _ in placed if chain}, key=lambda b: (len(b), b))
    names: dict[str, str] = {}
    for _, label, _, _, _ in sorted(placed, key=lambda p: len(p[1])):
        names.setdefault(_plain(label), label)

    def chain_name(label: str, is_chain: bool) -> str:
        folded = _plain(label)
        for known, name in CHAINS.items():
            if _starts(folded, known):
                return name
        if is_chain:
            return next(names[b] for b in brands if _starts(folded, b))
        return names[folded] if folded in brands else label

    # Un mismo identificador es una misma cadena aunque esté escrita de dos formas.
    by_id: dict[str, str] = {}
    nearest: dict[str, Nearby] = {}
    for metres, label, wikidata, is_chain, element in sorted(placed, key=lambda p: p[0]):
        name = chain_name(label, is_chain)
        if wikidata:
            name = by_id.setdefault(wikidata, name)
        nearest.setdefault(_plain(name), Nearby(name[:60], round(metres), element["lat"], element["lon"], is_chain))
    return list(nearest.values())


def _plain(name: str) -> str:
    """Plegado y sin signos: «Dia%» es Dia."""
    return " ".join(re.sub(r"[^\w\s]", " ", fold(name)).split())


def _starts(folded: str, chain: str) -> bool:
    return folded == chain or folded.startswith(f"{chain} ")


def distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Metros en línea recta (haversine)."""
    a, b = math.radians(lat1), math.radians(lat2)
    h = (
        math.sin((b - a) / 2) ** 2
        + math.cos(a) * math.cos(b) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * 6_371_000 * math.asin(math.sqrt(h))
