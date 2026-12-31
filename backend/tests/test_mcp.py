"""El servidor MCP: quién puede llamar y qué diario ve.

Las claves de Neon se sustituyen por unas efímeras (no hay red en los tests);
todo lo demás atraviesa la app de verdad: `create_web`, las rutas del SDK de MCP
y el diario en SQLite.
"""

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app import mcp_recipe
from app.mcp_server import DIARY_TIMEZONE
from app.models import Base, ExternalIdentity, LogEntry, McpGrant, User
from app.nutrition import food_log_date
from app.web import HideOAuthQuery, create_web

ORIGIN = "https://fitit.test"
RESOURCE = ORIGIN + "/mcp"
ISSUER = "https://issuer.test/neondb/auth"


@pytest.fixture()
def signing_key():
    key = Ed25519PrivateKey.generate()
    jwk = jwt.algorithms.OKPAlgorithm.to_jwk(key.public_key(), as_dict=True)
    jwk.update(kid="test", use="sig", alg="EdDSA")
    with patch.object(jwt.PyJWKClient, "fetch_data", return_value={"keys": [jwk]}):
        yield key


@pytest.fixture()
def sessionmaker():
    engine = create_async_engine(
        "sqlite+aiosqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    async def create():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(create())
    yield async_sessionmaker(engine, expire_on_commit=False)
    asyncio.run(engine.dispose())


@pytest.fixture()
def client(signing_key, sessionmaker):
    with TestClient(create_web(ISSUER, ORIGIN, sessionmaker), base_url=ORIGIN) as test_client:
        yield test_client


def issue(key, **overrides):
    claims = dict(
        iss=ISSUER,
        aud=[RESOURCE, ISSUER + "/oauth2/userinfo"],
        sub="neon-a",
        exp=int(time.time()) + 600,
        client_id="claude-test",
        scope="openid",
    )
    return jwt.encode(claims | overrides, key, algorithm="EdDSA", headers={"kid": "test"})


def rpc(client, token=None, method="tools/call", tool="get_day"):
    headers = {"Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = "Bearer " + token
    params = {"name": tool, "arguments": {}} if method == "tools/call" else {}
    return client.post(
        "/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
    )


def link(sessionmaker, subject, entries_kcal, issuer=ISSUER):
    """Un usuario de Fitit con un diario de hoy, vinculado a `(issuer, subject)`."""

    async def run():
        today = food_log_date(datetime.now(UTC).astimezone(DIARY_TIMEZONE))
        async with sessionmaker() as session:
            user = User(username="u-" + subject)
            session.add(user)
            await session.flush()
            session.add(ExternalIdentity(issuer=issuer, subject=subject, user_id=user.id))
            # Leer pide además el permiso de ese cliente (ver `McpGrant`).
            session.add(
                McpGrant(issuer=issuer, subject=subject, client_id="claude-test", access="read")
            )
            for kcal in entries_kcal:
                session.add(
                    LogEntry(
                        user_id=user.id,
                        log_date=today,
                        logged_at=datetime.now(UTC),
                        food_name_snapshot="Leche",
                        grams=100,
                        kcal=kcal,
                    )
                )
            await session.commit()

    asyncio.run(run())


def calories(client, key, subject):
    return rpc(client, issue(key, sub=subject), tool="get_day").json()["result"]


def consumed(result):
    return result["structuredContent"]["totals"]["kcal"]


# --- descubrimiento y credenciales ------------------------------------------


def test_without_a_token_it_points_to_the_resource_metadata(client):
    challenge = rpc(client)
    assert challenge.status_code == 401
    metadata_url = ORIGIN + "/.well-known/oauth-protected-resource/mcp"
    assert metadata_url in challenge.headers["www-authenticate"]

    metadata = client.get(metadata_url).json()
    assert metadata["resource"] == RESOURCE
    assert metadata["authorization_servers"] == [ISSUER]
    assert metadata["scopes_supported"] == ["openid"]


def test_it_lists_the_food_tools_of_phase_1(client, signing_key):
    tools = rpc(client, issue(signing_key), "tools/list").json()["result"]["tools"]
    assert sorted(t["name"] for t in tools) == [
        "correct_activity",
        "correct_food",
        "correct_measure",
        "correct_sets",
        "create_food",
        "diagnose_import",
        "discover_foods",
        "edit_entry",
        "find_barcode",
        "get_activity",
        "get_day",
        "get_days",
        "get_dish",
        "get_profile",
        "get_shopping_list",
        "import_recipe",
        "log_activity",
        "log_food",
        "log_sets",
        "log_weight",
        "plan_dish",
        "preview_dish",
        "preview_food",
        "preview_plan",
        "report_feedback",
        "save_dish",
        "save_notes",
        "save_plan",
        "search_foods",
        "undo_entries",
    ]
    # Para cualquier cliente: cada herramienta se explica sola.
    assert all(t["description"] for t in tools)


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "https://another.test/mcp"},
        # La caducidad se calcula dentro del test, con su reloj (a mediodía,
        # ver conftest): calculada al recoger los tests, con la hora real, por la
        # tarde el token aún no habría caducado en el reloj del test.
        {"exp": lambda: int(time.time()) - 5},
        {"iss": ISSUER + "-other"},
        {"sub": ""},
    ],
    ids=["foreign-audience", "expired", "foreign-issuer", "empty-subject"],
)
def test_it_rejects_tokens_not_meant_for_it(client, signing_key, overrides):
    claims = {k: v() if callable(v) else v for k, v in overrides.items()}
    assert rpc(client, issue(signing_key, **claims)).status_code == 401


@pytest.mark.parametrize(
    ("tool", "calls", "images"),
    [
        ("log_food", ("edit_entry", "undo_entries", "get_day"), None),
        # La miniatura del vídeo: el chat sólo carga lo que se declara.
        ("save_dish", ("save_dish", "get_dish"), ["https://i.ytimg.com"]),
        ("preview_dish", ("preview_dish", "save_dish"), ["https://i.ytimg.com"]),
    ],
)
def test_a_tool_brings_a_card_the_chat_can_show(client, signing_key, tool, calls, images):
    """MCP Apps: la herramienta dice qué página pinta su resultado y el chat la lee."""
    tools = rpc(client, issue(signing_key), "tools/list").json()["result"]["tools"]
    cards = {t["name"]: t["_meta"]["ui"]["resourceUri"] for t in tools if "ui" in t.get("_meta", {})}
    assert sorted(cards) == ["log_food", "preview_dish", "save_dish"]

    read = client.post(
        "/mcp",
        headers={
            "Accept": "application/json, text/event-stream",
            "Authorization": "Bearer " + issue(signing_key),
        },
        json={"jsonrpc": "2.0", "id": 1, "method": "resources/read", "params": {"uri": cards[tool]}},
    )
    page = read.json()["result"]["contents"][0]
    assert page["mimeType"] == "text/html;profile=mcp-app"
    assert page["_meta"]["ui"]["prefersBorder"] is False
    assert page["_meta"]["ui"].get("csp", {}).get("resourceDomains") == images
    # Sólo llama a lo que el chat ya podía hacer, con el mismo permiso.
    for name in calls:
        assert f"'{name}'" in page["text"]


def test_a_recipe_in_english_is_written_in_spanish_and_grams(client, signing_key):
    tools = rpc(client, issue(signing_key), "tools/list").json()["result"]["tools"]
    (says,) = [t["description"] for t in tools if t["name"] == "import_recipe"]
    says = " ".join(says.split())
    assert "in Spanish" in says
    assert "cups" in says


def test_a_recipe_from_a_link_is_shown_on_its_card_and_saved_in_one_call(client, signing_key):
    tools = rpc(client, issue(signing_key), "tools/list").json()["result"]["tools"]
    says = {t["name"]: " ".join(t["description"].split()) for t in tools}
    assert "otherwise show it with preview_dish" in says["import_recipe"]
    assert "Send everything in one call" in says["save_dish"]


def test_the_card_understands_that_the_name_is_taken():
    """La tarjeta reconoce esa negativa por su texto: si cambia, que cambien los dos."""
    app = Path(mcp_recipe.__file__).parent
    said = "already has a recipe called"
    assert said in (app / "mcp_card.html").read_text("utf-8")
    assert said in (app / "mcp_recipe.py").read_text("utf-8")


def test_it_rejects_opaque_and_foreign_signed_tokens(client):
    assert rpc(client, "opaque").status_code == 401
    assert rpc(client, issue(Ed25519PrivateKey.generate())).status_code == 401


def test_a_token_without_the_required_scope_is_forbidden(client, signing_key):
    assert rpc(client, issue(signing_key, scope="profile")).status_code == 403


def test_concurrent_calls_keep_each_identity(client, signing_key, sessionmaker):
    link(sessionmaker, "neon-a", [100.0])
    link(sessionmaker, "neon-b", [200.0])
    subjects = ["neon-a", "neon-b"] * 3

    def identify(sub):
        result = rpc(client, issue(signing_key, sub=sub)).json()["result"]
        assert not result["isError"]
        return consumed(result)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(identify, subjects)) == [100.0, 200.0] * 3


# --- el diario --------------------------------------------------------------


def test_it_reads_todays_calories_from_the_linked_diary(client, signing_key, sessionmaker):
    link(sessionmaker, "neon-a", [98.0])

    result = calories(client, signing_key, "neon-a")

    assert not result["isError"]
    assert consumed(result) == 98.0
    assert result["structuredContent"]["status"] == "complete"


@pytest.mark.parametrize(
    ("kcal", "kcal_total", "status"),
    # Ni un día vacío ni uno con un alimento sin kcal suman 0: `NULL` no es `0`.
    [([], None, "empty"), ([250.0, None], None, "incomplete")],
    ids=["no-entries", "unknown-kcal"],
)
def test_the_status_says_how_much_of_the_day_is_known(
    client, signing_key, sessionmaker, kcal, kcal_total, status
):
    link(sessionmaker, "neon-a", kcal)

    result = calories(client, signing_key, "neon-a")

    assert consumed(result) == kcal_total
    assert result["structuredContent"]["status"] == status


def test_each_account_sees_only_its_own_diary(client, signing_key, sessionmaker):
    link(sessionmaker, "neon-a", [98.0])
    link(sessionmaker, "neon-b", [500.0, 20.0])

    assert consumed(calories(client, signing_key, "neon-a")) == 98.0
    assert consumed(calories(client, signing_key, "neon-b")) == 520.0


@pytest.mark.parametrize(
    "linked_issuer", [None, "https://other-issuer.test/auth"], ids=["unlinked", "other-issuer"]
)
def test_an_account_without_a_link_from_this_issuer_sees_no_diary(
    client, signing_key, sessionmaker, linked_issuer
):
    if linked_issuer:
        link(sessionmaker, "neon-a", [98.0], issuer=linked_issuer)

    result = calories(client, signing_key, "neon-a")

    assert result["isError"]
    assert "not linked" in result["content"][0]["text"]


# --- el resto de la app ------------------------------------------------------


def test_the_api_and_the_auth_pages_are_still_served(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/auth-config").json() == {"issuer": ISSUER}
    page = client.get("/consent")
    assert page.status_code == 200
    assert page.headers["x-frame-options"] == "DENY"


def test_the_consent_page_says_what_the_chat_may_do(client):
    # Neon no admite permisos propios: lo que se concede lo dice esta página, y lo
    # que el servidor comprueba es el permiso de cada cliente (`McpGrant`).
    page = client.get("/consent").text
    assert "podrá leer tu diario de comidas de Fitit cuando le des permiso en Fitit" in page
    assert "Sólo podrá apuntar comidas si le das permiso de escritura" in page


def test_the_consent_page_says_which_account_and_lets_you_switch(client):
    # Neon reutiliza la sesión abierta sin preguntar: si es de otra cuenta, la
    # pantalla tiene que decirlo y dejar cambiarla sin salir del flujo.
    page = client.get("/consent").text
    assert "Conectas como" in page
    assert "/get-session" in page
    assert "Usar otra cuenta" in page
    assert "/sign-out" in page


def test_without_neon_auth_there_is_no_mcp(sessionmaker):
    with TestClient(create_web("", "", sessionmaker), base_url=ORIGIN) as plain:
        assert plain.post("/mcp", json={}).status_code in (404, 405)
        assert plain.get("/auth-config").status_code in (404, 405)
        assert plain.get("/api/health").status_code == 200


@pytest.mark.parametrize(
    ("logged", "expected"),
    [
        ("/login?state=s&sig=x", "/login"),
        ("/consent?client_id=c&sig=x", "/consent"),
        ("/api/food-log/day?date=2026-12-03", "/api/food-log/day?date=2026-12-03"),
    ],
    ids=["login", "consent", "other-routes-untouched"],
)
def test_the_access_log_never_keeps_the_signed_oauth_request(logged, expected):
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("10.0.0.1:0", "GET", logged, "1.1", 200),
        None,
    )

    HideOAuthQuery().filter(record)

    assert record.args[2] == expected
