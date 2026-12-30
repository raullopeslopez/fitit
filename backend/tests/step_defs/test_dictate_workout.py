import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from app.gemini import LabelUnreadable
from app.main import app
from app.routers.workouts import get_workout_listener

scenarios("../features/dictate_workout.feature")


@pytest.fixture()
def ctx():
    yield {}
    app.dependency_overrides.pop(get_workout_listener, None)


def _hears(text=None, error=None):
    async def listener(audio, mime_type):
        if error:
            raise error
        return text

    app.dependency_overrides[get_workout_listener] = lambda: listener


@given(parsers.parse('it hears "{text}"'))
def given_hears(ctx, text):
    _hears(text)


@given("it hears nothing")
def given_nothing(ctx):
    _hears("")


@given("the hearing service is down")
def given_down(ctx):
    _hears(error=LabelUnreadable("503", detail="503"))


@given("the hearing quota for the day is spent")
def given_quota(ctx):
    _hears(error=LabelUnreadable("429", quota="day", detail="429"))


@given("dictation is not set up")
def given_unset(ctx):
    app.dependency_overrides[get_workout_listener] = lambda: None


def _dictate(client, ctx, audio):
    ctx["resp"] = client.post("/workouts/voice", files={"audio": ("nota.webm", audio, "audio/webm")})


@when("I dictate")
def when_dictate(client, ctx):
    _dictate(client, ctx, b"audio")


@when(parsers.parse("I dictate a note of {mb:d} MB"))
def when_long(client, ctx, mb):
    _dictate(client, ctx, b"x" * mb * 1024 * 1024)


@then(parsers.parse('the text is "{text}"'))
def then_text(ctx, text):
    assert ctx["resp"].status_code == 200, ctx["resp"].text
    assert ctx["resp"].json() == {"transcript": text, "refusal": None, "quota_scope": None}


@then(parsers.parse('it says "{refusal}"'))
def then_refusal(ctx, refusal):
    assert ctx["resp"].status_code == 200, ctx["resp"].text
    assert ctx["resp"].json()["refusal"] == refusal


@then(parsers.parse("it answers {code:d}"))
def then_code(ctx, code):
    assert ctx["resp"].status_code == code
