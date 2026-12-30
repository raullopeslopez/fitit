from datetime import datetime, timedelta, timezone

import jwt
import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from app.config import settings

scenarios("../features/auth.feature")


@pytest.fixture()
def ctx():
    return {}


@given(parsers.parse('an account "{username}" with password "{password}"'))
def given_account(unauthed_client, username, password):
    resp = unauthed_client.post(
        "/auth/register", json={"username": username, "password": password}
    )
    assert resp.status_code == 201, resp.text


@given(parsers.parse('a session opened {days:d} days ago as "{username}"'))
def given_old_session(unauthed_client, ctx, days, username):
    """El token de entonces: el de hoy, con su caducidad corrida hacia atrás."""
    login = unauthed_client.post("/auth/login", json={"username": username, "password": "s3cretpass"})
    claims = jwt.decode(
        login.json()["access_token"], settings.jwt_secret, algorithms=[settings.jwt_algorithm]
    )
    claims["exp"] -= days * 24 * 60 * 60
    ctx["token"] = jwt.encode(claims, settings.jwt_secret, algorithm=settings.jwt_algorithm)


@when("I create a workout without logging in")
def when_create_no_login(unauthed_client, ctx):
    ctx["response"] = unauthed_client.post("/workouts", json={})


@when(parsers.parse('I log in as "{username}" with password "{password}"'))
def when_login(unauthed_client, ctx, username, password):
    ctx["response"] = unauthed_client.post(
        "/auth/login", json={"username": username, "password": password}
    )


@when("I renew my session")
def when_renew(unauthed_client, ctx):
    ctx["response"] = unauthed_client.post(
        "/auth/renew", headers={"Authorization": f"Bearer {ctx['token']}"}
    )


@then(parsers.parse("I am refused with {code:d}"))
def then_refused(ctx, code):
    assert ctx["response"].status_code == code, ctx["response"].text


@then("I receive an access token")
def then_receive_token(ctx):
    assert ctx["response"].status_code == 200, ctx["response"].text
    body = ctx["response"].json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    ctx["token"] = body["access_token"]


@then(parsers.parse("that session is still open in {days:d} days"))
def then_still_open(ctx, days):
    claims = jwt.decode(ctx["token"], settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    expires = datetime.fromtimestamp(claims["exp"], tz=timezone.utc)
    assert expires > datetime.now(timezone.utc) + timedelta(days=days)


@then("I can create a workout with that token")
def then_create_with_token(unauthed_client, ctx):
    resp = unauthed_client.post(
        "/workouts", json={}, headers={"Authorization": f"Bearer {ctx['token']}"}
    )
    assert resp.status_code == 201, resp.text
