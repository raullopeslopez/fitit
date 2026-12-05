import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import async_sessionmaker

from .config import settings
from .db import SessionMaker
from .main import app as api_app
from .mcp_server import build_mcp, route_mcp

# Production entrypoint: one service serving both halves.
#   /api/*  -> the FastAPI app (the frontend calls /api/...)
#   /mcp    -> the MCP server, only when NEON_AUTH_URL is set (app/mcp_server.py)
#   /*      -> the built React app (static files)
_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
_AUTH_PAGE = Path(__file__).resolve().parent / "mcp_auth.html"
_AUTH_PAGES = ("/login", "/consent")


class HideOAuthQuery(logging.Filter):
    """Quita la consulta de `/login` y `/consent` del log de acceso de uvicorn.

    Neon manda ahí la petición OAuth firmada (`state`, `code_challenge`, `sig`),
    y un log no es sitio para guardarla. El resto de rutas se registra igual.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            path, _, query = args[2].partition("?")
            if query and path in _AUTH_PAGES:
                record.args = (*args[:2], path, *args[3:])
        return True


def create_web(neon_auth_url: str, public_url: str, sessionmaker: async_sessionmaker):
    mcp = build_mcp(neon_auth_url, public_url, sessionmaker) if neon_auth_url else None

    @asynccontextmanager
    async def lifespan(_app):
        if mcp is None:
            yield
            return
        async with mcp.session_manager.run():
            yield

    site = FastAPI(title="Fitit", lifespan=lifespan)
    site.mount("/api", api_app)

    if mcp is not None:
        access_log = logging.getLogger("uvicorn.access")
        if not any(isinstance(f, HideOAuthQuery) for f in access_log.filters):
            access_log.addFilter(HideOAuthQuery())

        # Neon Auth exige que las páginas de login y consentimiento vivan en el
        # origen del recurso. La página habla con Neon desde el navegador.
        @site.get("/auth-config", include_in_schema=False)
        def auth_config():
            return {"issuer": neon_auth_url}

        @site.get("/login", include_in_schema=False)
        @site.get("/consent", include_in_schema=False)
        def auth_page():
            return FileResponse(
                _AUTH_PAGE,
                headers={
                    "Cache-Control": "no-store",
                    "Referrer-Policy": "no-referrer",
                    "X-Frame-Options": "DENY",
                    "Content-Security-Policy": "form-action 'none'; frame-ancestors 'none'",
                },
            )

    if _STATIC_DIR.is_dir():  # pragma: no cover - only present once the frontend is built
        site.mount("/", StaticFiles(directory=_STATIC_DIR, html=True), name="spa")

    return site if mcp is None else route_mcp(site, mcp.streamable_http_app())


web = create_web(settings.neon_auth_url, settings.public_url, SessionMaker)
