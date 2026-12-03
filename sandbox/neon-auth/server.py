"""Recurso protegido de la PoC. No importa módulos ni configuración de Fitit."""
import asyncio
import json
from datetime import UTC, date, datetime

from demo_diary import DailyCalories, DemoDiary
import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import jwt
from fastapi import FastAPI
from fastapi.responses import FileResponse
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings


class NeonVerifier:
    def __init__(self, issuer, resource):
        self.issuer = issuer
        self.resource = resource
        self.keys = jwt.PyJWKClient(issuer + "/.well-known/jwks.json", timeout=5)

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            key = await asyncio.to_thread(self.keys.get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token, key.key, algorithms=["EdDSA"], issuer=self.issuer,
                audience=self.resource, options={"require": ["iss", "aud", "exp", "sub", "client_id"]},
            )
            scope = claims.get("scope", "")
            if not isinstance(scope, str) or not all(
                isinstance(claims[k], str) and claims[k] for k in ("sub", "client_id")
            ):
                return None
            return AccessToken(token=token, subject=claims["sub"], client_id=claims["client_id"],
                               scopes=scope.split(), expires_at=claims["exp"], resource=self.resource)
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError):
            return None


def build(issuer, resource, diary=None):
    for url in (issuer, resource):
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError("Se requiere una URL HTTPS pública sin credenciales ni parámetros")
    if urlsplit(resource).path != "/mcp":
        raise ValueError("El recurso debe terminar en /mcp")
    verifier = NeonVerifier(issuer, resource)
    origin = resource.removesuffix("/mcp")
    server = FastMCP(
        "Fitit · identidad de prueba", token_verifier=verifier, stateless_http=True, json_response=True,
        auth=AuthSettings(issuer_url=issuer, resource_server_url=resource, required_scopes=["openid"]),
        transport_security=TransportSecuritySettings(
            allowed_hosts=[urlsplit(resource).netloc], allowed_origins=[origin],
        ),
    )

    @server.tool()
    def get_current_user() -> dict[str, str]:
        """Devuelve el identificador de la cuenta autenticada en el proyecto de prueba."""
        token = get_access_token()
        if token is None or not token.subject:
            raise ValueError("Falta la identidad autenticada")
        return {"sub": token.subject}

    if diary is not None:
        @server.tool()
        async def get_daily_calories() -> DailyCalories:
            """Consulta las kcal ficticias registradas en tu día alimentario de Madrid (04:00)."""
            token = get_access_token()
            if token is None or not token.subject:
                raise ValueError("Falta la identidad autenticada")
            return await diary.calories(issuer, token.subject, datetime.now(UTC))

    http_app = server.streamable_http_app()

    @asynccontextmanager
    async def lifespan(app):
        try:
            if diary is not None:
                await diary.seed()
            async with server.session_manager.run():
                yield
        finally:
            if diary is not None:
                await diary.engine.dispose()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/auth-config")
    def auth_config():
        return {"issuer": issuer}

    @app.get("/login")
    @app.get("/consent")
    def page():
        return FileResponse(Path(__file__).with_name("auth.html"), headers={
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY", "Content-Security-Policy": "form-action 'none'; frame-ancestors 'none'",
        })

    if diary is not None and hasattr(diary, "web_api"):
        app.mount("/api", diary.web_api())
    app.mount("/", http_app)
    return app


def create_app():
    issuer = os.environ.get("NEON_AUTH_BASE_URL") or os.environ["SANDBOX_NEON_ISSUER"]
    fixture = os.environ.get("SANDBOX_DIARY_FIXTURE")
    diary = None
    if fixture:
        config = json.loads(fixture)
        if config["issuer"] != issuer:
            raise ValueError("El emisor de los vínculos debe coincidir con el emisor OAuth")
        if os.environ.get("SANDBOX_POSTGRES_DIARY") == "1":
            from postgres_diary import PostgresDiary
            diary = PostgresDiary(issuer, config["subjects"], date.fromisoformat(config["first_day"]))
        else:
            diary = DemoDiary(issuer, config["subjects"], date.fromisoformat(config["first_day"]))
    return build(issuer, os.environ["RENDER_EXTERNAL_URL"] + "/mcp", diary)
