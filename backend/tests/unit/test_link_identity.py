"""`scripts/link_identity.py`: la única puerta para vincular una cuenta de Neon."""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Base, ExternalIdentity, McpGrant, User
from scripts.link_identity import LinkRefused, grant, link_identity, revoke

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


# --- El permiso, por cliente ---------------------------------------------------------


async def _grants(session):
    rows = await session.execute(select(McpGrant.subject, McpGrant.client_id, McpGrant.access))
    return sorted(rows.all())


async def _linked(session):
    session.add(User(username="raul"))
    await session.commit()
    await link_identity(session, issuer=ISSUER, subject="neon-a", username="raul")


async def test_a_grant_is_for_one_client_and_is_idempotent(session):
    await _linked(session)
    where = dict(issuer=ISSUER, subject="neon-a", client_id="claude")

    first = await grant(session, **where, access="write")
    again = await grant(session, **where, access="write")

    assert (first, again) == ("write granted", "write already granted")
    assert await _grants(session) == [("neon-a", "claude", "write")]


async def test_granting_read_to_a_writer_lowers_it(session):
    await _linked(session)
    where = dict(issuer=ISSUER, subject="neon-a", client_id="claude")
    await grant(session, **where, access="write")

    assert await grant(session, **where, access="read") == "read granted"
    assert await _grants(session) == [("neon-a", "claude", "read")]


@pytest.mark.parametrize(
    ("subject", "access"), [("neon-a", "admin"), ("neon-b", "read")], ids=["bad-access", "no-link"]
)
async def test_nothing_is_granted_without_a_link_or_with_an_unknown_access(
    session, subject, access
):
    await _linked(session)

    with pytest.raises(LinkRefused):
        await grant(session, issuer=ISSUER, subject=subject, client_id="claude", access=access)
    assert await _grants(session) == []


async def test_revoking_removes_only_that_client(session):
    await _linked(session)
    for client_id in ("claude", "chatgpt"):
        await grant(session, issuer=ISSUER, subject="neon-a", client_id=client_id, access="read")

    first = await revoke(session, issuer=ISSUER, subject="neon-a", client_id="claude")
    again = await revoke(session, issuer=ISSUER, subject="neon-a", client_id="claude")

    assert (first, again) == ("revoked", "was not granted")
    assert await _grants(session) == [("neon-a", "chatgpt", "read")]
