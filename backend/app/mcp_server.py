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
"""

import asyncio
from datetime import UTC, date, datetime
from typing import Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import jwt
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .food_day import read_food_day
from .models import ExternalIdentity
from .nutrition import food_log_date

REQUIRED_SCOPES = ["openid"]

# Claude no manda el reloj del usuario, y el día alimentario se decide por el
# reloj local (`food_log_date`). Hasta que haga falta otro, es el de Madrid.
DIARY_TIMEZONE = ZoneInfo("Europe/Madrid")


def is_mcp_path(path: str) -> bool:
    """Las rutas que atiende el servidor MCP. Todo lo demás es la app."""
    return path == "/mcp" or path.startswith(("/mcp/", "/.well-known/oauth-protected-resource"))


class DailyCalories(BaseModel):
    food_date: date
    consumed_kcal: float | None
    status: Literal["complete", "empty", "incomplete"]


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

    def _subject() -> str:
        token = get_access_token()
        if token is None or not token.subject:
            raise ValueError("missing authenticated identity")
        return token.subject

    async def _user_id(session: AsyncSession) -> int:
        identity = await session.get(ExternalIdentity, (issuer, _subject()))
        if identity is None:
            raise ValueError("this account is not linked to a Fitit diary")
        return identity.user_id

    @server.tool()
    def get_current_user() -> dict[str, str]:
        """Devuelve el identificador de la cuenta autenticada en Neon Auth."""
        return {"sub": _subject()}

    @server.tool()
    async def get_daily_calories() -> DailyCalories:
        """Las kcal registradas hoy en tu diario de Fitit (día de Madrid, corta a las 04:00)."""
        day = food_log_date(datetime.now(UTC).astimezone(DIARY_TIMEZONE))
        async with sessionmaker() as session:
            entries, totals, unknown = await read_food_day(session, await _user_id(session), day)
        status = "empty" if not entries else "incomplete" if unknown["kcal"] else "complete"
        return DailyCalories(food_date=day, consumed_kcal=totals["kcal"], status=status)

    return server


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
