"""Vincula una cuenta de Neon Auth a un usuario de Fitit. Es la única puerta.

    uv run python -m scripts.link_identity --subject <sub de Neon> --username <usuario>
    uv run python -m scripts.link_identity --subject <sub> --username qa-1 --create

Sin vínculo, Claude se autentica pero no ve ningún diario (`app/mcp_server.py`).
El vínculo no se crea solo al primer acceso: decidir qué cuenta de Neon lee qué
diario es justo lo que hay que hacer a mano.

El emisor es `NEON_AUTH_URL`, el mismo con el que el servidor valida los tokens;
`--issuer` sólo hace falta para otro. Con `--create`, si el usuario no existe se
crea y la contraseña se pide por teclado (o `LINK_IDENTITY_PASSWORD`), nunca por
argumento, para que no quede en el historial. En producción el registro está
cerrado, así que es la forma de dar de alta las cuentas de prueba.

Es idempotente: repetirlo con los mismos datos no cambia nada. Si la cuenta de
Neon ya está vinculada a otro usuario, o el usuario a otra cuenta de ese emisor,
se niega en vez de mover el vínculo.

Escribir en el diario es aparte y por cliente: un vínculo empieza en sólo
lectura, y cada chat que deba apuntar comidas recibe su permiso con su
`client_id` (el que dice el error del MCP cuando lo intenta sin él):

    uv run python -m scripts.link_identity --subject <sub> --allow-write <client_id>
    uv run python -m scripts.link_identity --subject <sub> --revoke-write <client_id>
"""

import argparse
import asyncio
import getpass
import os
import sys

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth import hash_password
from app.config import Settings, settings
from app.models import ExternalIdentity, McpWriteGrant, User


class LinkRefused(Exception):
    pass


async def link_identity(
    session: AsyncSession, *, issuer: str, subject: str, username: str, password: str | None = None
) -> str:
    """Crea el vínculo (y el usuario, si se da `password`). Devuelve qué ha hecho."""
    user = await session.scalar(select(User).where(func.lower(User.username) == username.lower()))
    created = False
    if user is None:
        if password is None:
            raise LinkRefused(f"no user named {username!r}; pass --create to create it")
        user = User(username=username, password_hash=hash_password(password))
        session.add(user)
        await session.flush()
        created = True

    existing = await session.get(ExternalIdentity, (issuer, subject))
    if existing is not None:
        if existing.user_id != user.id:
            raise LinkRefused("that Neon account is already linked to another user")
        return "already linked"
    other = await session.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.issuer == issuer, ExternalIdentity.user_id == user.id
        )
    )
    if other is not None:
        raise LinkRefused(f"{username!r} is already linked to another account of this issuer")

    session.add(ExternalIdentity(issuer=issuer, subject=subject, user_id=user.id))
    await session.commit()
    return "user created and linked" if created else "linked"


async def grant_write(session: AsyncSession, *, issuer: str, subject: str, client_id: str) -> str:
    """Deja escribir a `client_id` en el diario de ese vínculo."""
    if await session.get(ExternalIdentity, (issuer, subject)) is None:
        raise LinkRefused("that Neon account is not linked; link it first")
    if await session.get(McpWriteGrant, (issuer, subject, client_id)) is not None:
        return "already granted"
    session.add(McpWriteGrant(issuer=issuer, subject=subject, client_id=client_id))
    await session.commit()
    return "write granted"


async def revoke_write(session: AsyncSession, *, issuer: str, subject: str, client_id: str) -> str:
    """Quita el permiso: la siguiente llamada de ese cliente que escriba se rechaza."""
    grant = await session.get(McpWriteGrant, (issuer, subject, client_id))
    if grant is None:
        return "was not granted"
    await session.delete(grant)
    await session.commit()
    return "write revoked"


async def _main(args) -> int:
    issuer = args.issuer or settings.neon_auth_url
    if not issuer:
        print("Falta el emisor: NEON_AUTH_URL o --issuer", file=sys.stderr)
        return 2
    if not (args.username or args.allow_write or args.revoke_write):
        print("Falta --username, --allow-write o --revoke-write", file=sys.stderr)
        return 2
    password = None
    if args.create:
        password = os.environ.get("LINK_IDENTITY_PASSWORD") or getpass.getpass("Contraseña nueva: ")
    url = (
        Settings(database_url=args.database_url).database_url
        if args.database_url
        else settings.database_url
    )
    engine = create_async_engine(url)
    outcomes = []
    try:
        async with async_sessionmaker(engine)() as session:
            if args.username:
                linked = await link_identity(
                    session,
                    issuer=issuer,
                    subject=args.subject,
                    username=args.username,
                    password=password,
                )
                outcomes.append(f"{args.username} ↔ {issuer} {args.subject}: {linked}")
            for client_id, change in ((args.allow_write, grant_write), (args.revoke_write, revoke_write)):
                if client_id:
                    done = await change(session, issuer=issuer, subject=args.subject, client_id=client_id)
                    outcomes.append(f"{args.subject} · {client_id}: {done}")
    except LinkRefused as refusal:
        print(f"No se vincula: {refusal}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()
    print("\n".join(outcomes))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--subject", required=True, help="el sub de la cuenta en Neon Auth")
    parser.add_argument("--username", help="el usuario de Fitit (para crear el vínculo)")
    parser.add_argument("--create", action="store_true", help="crea el usuario si no existe")
    parser.add_argument("--allow-write", metavar="CLIENT_ID", help="deja escribir a ese chat")
    parser.add_argument("--revoke-write", metavar="CLIENT_ID", help="le quita el permiso")
    parser.add_argument("--issuer", help="por defecto, NEON_AUTH_URL")
    parser.add_argument("--database-url", help="por defecto, DATABASE_URL")
    return asyncio.run(_main(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
