"""`scripts/link_identity.py`: la única puerta para vincular una cuenta de Neon."""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Base, ExternalIdentity, McpWriteGrant, User
from scripts.link_identity import LinkRefused, grant_write, link_identity, revoke_write

ISSUER = "https://issuer.test/auth"


@pytest.fixture()
async def session():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        yield s
    await engine.dispose()


async def _links(session):
    return (await session.execute(select(ExternalIdentity.subject, ExternalIdentity.user_id))).all()


async def test_it_links_an_existing_user_and_is_idempotent(session):
    session.add(User(username="Raul"))
    await session.commit()

    first = await link_identity(session, issuer=ISSUER, subject="neon-a", username="raul")
    again = await link_identity(session, issuer=ISSUER, subject="neon-a", username="raul")

    assert (first, again) == ("linked", "already linked")
    assert len(await _links(session)) == 1


async def test_it_creates_the_user_only_when_given_a_password(session):
    with pytest.raises(LinkRefused):
        await link_identity(session, issuer=ISSUER, subject="neon-a", username="qa-1")

    outcome = await link_identity(
        session, issuer=ISSUER, subject="neon-a", username="qa-1", password="pw-1"
    )

    assert outcome == "user created and linked"
    user = await session.scalar(select(User).where(User.username == "qa-1"))
    assert user.password_hash and user.password_hash != "pw-1"


@pytest.mark.parametrize(
    ("subject", "username"),
    [("neon-a", "otro"), ("neon-b", "raul")],
    ids=["account-already-taken", "user-already-linked"],
)
async def test_it_refuses_to_move_an_existing_link(session, subject, username):
    session.add_all([User(username="raul"), User(username="otro")])
    await session.commit()
    await link_identity(session, issuer=ISSUER, subject="neon-a", username="raul")

    with pytest.raises(LinkRefused):
        await link_identity(session, issuer=ISSUER, subject=subject, username=username)

    assert len(await _links(session)) == 1


# --- El permiso de escritura, por cliente ----------------------------------------


async def _grants(session):
    return (await session.execute(select(McpWriteGrant.subject, McpWriteGrant.client_id))).all()


async def test_writing_is_granted_to_one_client_of_a_link_and_is_idempotent(session):
    session.add(User(username="raul"))
    await session.commit()
    await link_identity(session, issuer=ISSUER, subject="neon-a", username="raul")

    first = await grant_write(session, issuer=ISSUER, subject="neon-a", client_id="claude")
    again = await grant_write(session, issuer=ISSUER, subject="neon-a", client_id="claude")

    assert (first, again) == ("write granted", "already granted")
    assert await _grants(session) == [("neon-a", "claude")]


async def test_writing_is_not_granted_to_an_account_without_a_link(session):
    with pytest.raises(LinkRefused):
        await grant_write(session, issuer=ISSUER, subject="neon-a", client_id="claude")
    assert await _grants(session) == []


async def test_revoking_removes_only_that_client(session):
    session.add(User(username="raul"))
    await session.commit()
    await link_identity(session, issuer=ISSUER, subject="neon-a", username="raul")
    for client_id in ("claude", "chatgpt"):
        await grant_write(session, issuer=ISSUER, subject="neon-a", client_id=client_id)

    first = await revoke_write(session, issuer=ISSUER, subject="neon-a", client_id="claude")
    again = await revoke_write(session, issuer=ISSUER, subject="neon-a", client_id="claude")

    assert (first, again) == ("write revoked", "was not granted")
    assert await _grants(session) == [("neon-a", "chatgpt")]
