"""Pasos de `mcp_activity.feature`: actividad contada al chat (#429).

El arnés (el chat que habla con `/mcp` por la app de verdad) es el de
`test_mcp_food.py` y se importa de allí; los pasos son de aquí porque
pytest-bdd los registra por módulo.
"""

import json
import uuid
from datetime import datetime, timedelta

import time_machine
from pytest_bdd import given, scenarios, then, when
from sqlalchemy import func, select

from app.activity import activity_date
from app.auth import hash_password
from app.models import (
    ActivityBlock,
    ActivityChange,
    BodyWeight,
    DailyTarget,
    Day,
    ExternalIdentity,
    McpOperation,
    Plan,
    PlanEntry,
    User,
    Workout,
)
from test_mcp_food import (  # noqa: F401 — `chat` y `signing_key` son fixtures
    DIARY_TIMEZONE,
    ISSUER,
    SUBJECT,
    P,
    chat,
    signing_key,
)

scenarios("../features/mcp_activity.feature")


def today():
    return activity_date(datetime.now(DIARY_TIMEZONE))


def day_of(word):
    return {"yesterday": today() - timedelta(days=1), "today": today(), "tomorrow": today() + timedelta(days=1)}[word]


WALK_30 = [{"kind": "walk", "minutes": 30}]
MIXED = [
    {"kind": "strength", "label": "pierna", "minutes": 15},
    {"kind": "walk", "minutes": 15, "speed_kmh": [5, 5.5]},
    {"kind": "run", "minutes": 15, "speed_kmh": [6.5, 8.5]},
]


def log(chat, sessions, request_id=None):
    chat.first = chat.result
    return chat.call("log_activity", request_id=request_id or uuid.uuid4().hex, sessions=sessions)


def session_of(day, blocks, **extra):
    return {"day": day.isoformat(), "blocks": blocks, **extra}


def workouts_on(chat, day, user_id=None):
    async def read(session):
        return list(
            await session.scalars(
                select(Workout)
                .join(Day, Workout.day_id == Day.id)
                .where(Day.user_id == (user_id or chat.user_id), Day.date == day)
            )
        )

    return chat.db(read)


def counts(chat, workout_id):
    async def read(session):
        sets = await session.scalar(
            select(func.count()).select_from(Workout).join(Workout.sets).where(Workout.id == workout_id)
        )
        blocks = await session.scalar(
            select(func.count()).select_from(ActivityBlock).where(ActivityBlock.workout_id == workout_id)
        )
        return sets, blocks

    return chat.db(read)


def changes(chat, action):
    async def read(session):
        return list(
            await session.scalars(
                select(ActivityChange).where(ActivityChange.action == action).order_by(ActivityChange.id)
            )
        )

    return chat.db(read)


def logged_session(chat):
    return chat.content()["sessions"][0]


# --- Background -----------------------------------------------------------------


@given("my chat account is linked to my Fitit diary")
def given_linked(chat):
    async def add(session):
        session.add(ExternalIdentity(issuer=ISSUER, subject=SUBJECT, user_id=chat.user_id))

    chat.db(add)


@given(P('the chat calls as client "{client_id:Q}"'))
def given_client(chat, client_id):
    chat.client_id = client_id


@given(P('reading is granted to client "{client_id:Q}"'))
def given_read_grant(chat, client_id):
    chat.grant(client_id, access="read")


@given(P('writing is granted to client "{client_id:Q}"'))
def given_write_grant(chat, client_id):
    chat.grant(client_id)


# --- In the app -------------------------------------------------------------------


@given(P('yesterday I logged a workout "{name:Q}" with 3 sets in the app'))
def given_app_workout(chat, name):
    resp = chat.web.post(
        "/api/workouts", json={"name": name, "date": day_of("yesterday").isoformat()}
    )
    assert resp.status_code == 201, resp.text
    chat.workouts = getattr(chat, "workouts", {})
    chat.workouts[name] = resp.json()["id"]
    for _ in range(3):
        r = chat.web.post(
            f"/api/workouts/{resp.json()['id']}/sets",
            json={"exercise_name": "Sentadilla", "reps": 8, "weight": 60},
        )
        assert r.status_code == 201, r.text


@given("another user has a workout yesterday")
def given_other_user(chat):
    async def add(session):
        other = User(username="other", password_hash=hash_password("x"))
        session.add(other)
        await session.flush()
        day = Day(user_id=other.id, date=day_of("yesterday"))
        session.add(day)
        await session.flush()
        workout = Workout(day_id=day.id, name="Ajeno")
        session.add(workout)
        await session.flush()
        return other.id, workout.id

    chat.other_user_id, chat.other_workout_id = chat.db(add)


@given("today's lunch in the plan has no answer yet")
def given_plan_lunch(chat):
    async def add(session):
        monday = today() - timedelta(days=today().weekday())
        plan = Plan(user_id=chat.user_id, week_start=monday, seed=1)
        session.add(plan)
        await session.flush()
        session.add(PlanEntry(plan_id=plan.id, log_date=today(), slot="comida", dish_id=1))

    chat.db(add)


@given("the chat logged yesterday's session of 30 min walking")
def given_chat_logged(chat):
    log(chat, [session_of(day_of("yesterday"), WALK_30)])
    chat.workout_id = logged_session(chat)["workout_id"]


@given(P("the chat logged yesterday's session of 15 min of strength into \"{name:Q}\""))
def given_chat_logged_into(chat, name):
    when_log_into(chat, name)
    assert not chat.result["isError"], chat.result


# --- The chat ---------------------------------------------------------------------


@when(
    "the chat logs yesterday's session: 15 min of strength, 15 min walking at 5-5.5 km/h "
    "and 15 min running at 6.5-8.5 km/h"
)
def when_log_mixed(chat):
    log(chat, [session_of(day_of("yesterday"), MIXED)])


@when("the chat logs today's session: about 20-30 min of cardio")
def when_log_cardio(chat):
    log(chat, [session_of(today(), [{"kind": "cardio", "minutes": [20, 30]}])])


@when(P('the chat logs yesterday\'s session of {minutes:d} min walking with request id "{rid:Q}"'))
def when_log_with_id(chat, minutes, rid):
    log(chat, [session_of(day_of("yesterday"), [{"kind": "walk", "minutes": minutes}])], request_id=rid)


@when(P("the chat logs {word}'s session of 30 min walking"))
def when_log_walk(chat, word):
    log(chat, [session_of(day_of(word), WALK_30)])


@when("the chat logs a session of 30 min walking 31 days ago")
def when_log_old(chat):
    log(chat, [session_of(today() - timedelta(days=31), WALK_30)])


@when("the chat logs in one call a session yesterday and another tomorrow")
def when_log_two(chat):
    log(chat, [session_of(day_of("yesterday"), WALK_30), session_of(day_of("tomorrow"), WALK_30)])


@when("the chat logs yesterday's session with a strength block of 10 reps")
def when_log_reps(chat):
    log(chat, [session_of(day_of("yesterday"), [{"kind": "strength", "minutes": 15, "reps": 10}])])


@when("the chat logs yesterday's session of 30 min walking as a new session")
def when_log_new(chat):
    log(chat, [session_of(day_of("yesterday"), WALK_30, confirm_new_session=True)])


@when(P('the chat logs yesterday\'s session of 15 min of strength into "{name:Q}"'))
def when_log_into(chat, name):
    log(
        chat,
        [
            session_of(
                day_of("yesterday"),
                [{"kind": "strength", "minutes": 15}],
                workout_id=chat.workouts[name],
            )
        ],
    )


@when("the chat logs yesterday's session of 15 min of strength into the other user's workout")
def when_log_into_other(chat):
    log(
        chat,
        [
            session_of(
                day_of("yesterday"),
                [{"kind": "strength", "minutes": 15}],
                workout_id=chat.other_workout_id,
            )
        ],
    )


def correct(chat, workout_id, **arguments):
    return chat.call(
        "correct_activity", request_id=uuid.uuid4().hex, workout_id=workout_id, **arguments
    )


@when("the chat corrects that session to 20 min walking and 10 min running")
def when_correct(chat):
    correct(
        chat,
        chat.workout_id,
        blocks=[{"kind": "walk", "minutes": 20}, {"kind": "run", "minutes": 10}],
    )


@when("the chat takes that session back")
def when_retire(chat):
    correct(chat, chat.workout_id, retire=True)


@when(P('the chat takes "{name:Q}" back'))
def when_retire_named(chat, name):
    correct(chat, chat.workouts[name], retire=True)


@when("the chat takes the other user's workout back")
def when_retire_other(chat):
    correct(chat, chat.other_workout_id, retire=True)


@when("the chat lists the tools")
def when_list_tools(chat):
    chat.result = chat.rpc("tools/list", {})


# --- Then -------------------------------------------------------------------------


@then("the answer has one session for yesterday with 3 blocks, from the chat")
def then_one_session(chat):
    out = chat.content()
    assert out["contract"] == "activity/1"
    assert len(out["sessions"]) == 1
    s = out["sessions"][0]
    assert s["day"] == day_of("yesterday").isoformat()
    assert len(s["blocks"]) == 3
    assert s["source"] == "chat"
    assert s["status"] == "logged"
    assert s["sets"] == 0
    assert isinstance(s["workout_id"], int)
    assert all(isinstance(b["id"], int) for b in s["blocks"])


@then(
    "its blocks are strength 15 min, walk 15 min at 5-5.5 km/h and run 15 min at 6.5-8.5 km/h"
)
def then_mixed_blocks(chat):
    blocks = logged_session(chat)["blocks"]
    assert [(b["kind"], b["minutes"], b["speed_kmh"]) for b in blocks] == [
        ("strength", [15, 15], None),
        ("walk", [15, 15], [5.0, 5.5]),
        ("run", [15, 15], [6.5, 8.5]),
    ]
    assert all(b["duration_exact"] for b in blocks)


@then("the session lasts 45 min in total")
def then_total(chat):
    assert logged_session(chat)["total_minutes"] == [45, 45]


@then(P('yesterday has one workout in the app, with no sets, named "{name:Q}"'))
def then_in_app(chat, name):
    days = chat.web.get("/api/days").json()
    day = next(d for d in days if d["date"] == day_of("yesterday").isoformat())
    assert [(w["name"], len(w["sets"])) for w in day["workouts"]] == [(name, 0)]


@then("the log of changes has a creation for it")
def then_created_change(chat):
    created = changes(chat, "create")
    assert len(created) == 1
    assert created[0].workout_id == logged_session(chat)["workout_id"]
    assert created[0].channel == "chat"
    assert created[0].before is None
    assert len(json.loads(created[0].after)) == 3
    assert created[0].mcp_operation_id is not None


@then("its only block lasts 20-30 min, estimated")
def then_estimated(chat):
    (block,) = logged_session(chat)["blocks"]
    assert block["minutes"] == [20, 30]
    assert block["duration_exact"] is False


@then("its speed, distance, incline, intensity and step count are unknown")
def then_unknown(chat):
    (block,) = logged_session(chat)["blocks"]
    for field in ("speed_kmh", "distance_km", "incline_pct", "intensity", "in_step_count"):
        assert block[field] is None, field


@then("both answers are the same session")
def then_same(chat):
    assert chat.first["structuredContent"] == chat.result["structuredContent"]


@then(P("{word} has {n:d} workout"))
@then(P("{word} has {n:d} workouts"))
def then_n_workouts(chat, word, n):
    assert len(workouts_on(chat, day_of(word))) == n


@then("the chat is told the request id was already used")
def then_id_used(chat):
    assert "already used" in chat.error()


@then(P('the chat is told writing is not granted to client "{client_id:Q}"'))
def then_not_granted(chat, client_id):
    message = chat.error()
    assert "writing is not granted" in message and client_id in message


@then("the chat is told it can only log activity up to today")
def then_not_future(chat):
    assert "up to today" in chat.error()


@then("the chat is told it can only log activity from 30 days ago")
def then_not_old(chat):
    assert "30 days ago" in chat.error()


@then("the call is refused")
def then_refused(chat):
    assert chat.result["isError"], chat.result


@then(P('the chat is told yesterday already has "{name:Q}" with 3 sets, and how to go on'))
def then_duplicate(chat, name):
    message = chat.error()
    assert f'workout_id {chat.workouts[name]} "{name}" with 3 sets' in message
    assert "confirm_new_session" in message and "workout_id" in message


@then(P('"{name:Q}" has {sets:d} sets and {blocks:d} block'))
@then(P('"{name:Q}" has {sets:d} sets and {blocks:d} blocks'))
def then_sets_blocks(chat, name, sets, blocks):
    assert counts(chat, chat.workouts[name]) == (sets, blocks)


@then("the chat is told that workout was not found")
def then_not_found(chat):
    assert "was not found" in chat.error()


@then("the other user's workout has no blocks")
def then_other_untouched(chat):
    assert counts(chat, chat.other_workout_id)[1] == 0


@then("the other user's workout is still there")
def then_other_there(chat):
    assert [w.id for w in workouts_on(chat, day_of("yesterday"), chat.other_user_id)] == [
        chat.other_workout_id
    ]


@then("today's plan is as it was")
def then_plan_untouched(chat):
    assert not chat.result["isError"], chat.result

    async def read(session):
        return list(await session.scalars(select(PlanEntry.carbs_shift)))

    assert chat.db(read) == [None]


@then("the session has blocks walk 20 min and run 10 min")
def then_corrected(chat):
    s = chat.content()["session"]
    assert s["status"] == "corrected"
    assert [(b["kind"], b["minutes"]) for b in s["blocks"]] == [("walk", [20, 20]), ("run", [10, 10])]


@then("the log of changes has a correction with 1 block before and 2 after")
def then_correction_change(chat):
    (change,) = changes(chat, "correct")
    assert len(json.loads(change.before)) == 1
    assert len(json.loads(change.after)) == 2


@then("the log of changes has a retirement for it")
def then_retired_change(chat):
    assert chat.content()["session"]["status"] == "retired"
    (change,) = changes(chat, "retire")
    assert len(json.loads(change.before)) == 1
    assert change.after is None


@then("log_activity is marked as writing and correct_activity as destructive")
def then_annotations(chat):
    tools = {t["name"]: t["annotations"] for t in chat.result["tools"]}
    assert tools["log_activity"]["readOnlyHint"] is False
    assert tools["log_activity"]["destructiveHint"] is False
    assert tools["correct_activity"]["destructiveHint"] is True
    assert tools["correct_activity"]["idempotentHint"] is True


# --- Reading --------------------------------------------------------------------------


@given("the chat logged yesterday's mixed session")
def given_mixed(chat):
    log(chat, [session_of(day_of("yesterday"), MIXED)])
    assert not chat.result["isError"], chat.result


@given(P('yesterday I logged a workout "{name:Q}" with 3 sets 20 minutes apart in the app'))
def given_timed_workout(chat, name):
    day = day_of("yesterday")
    resp = chat.web.post("/api/workouts", json={"name": name, "date": day.isoformat()})
    assert resp.status_code == 201, resp.text
    chat.workouts = getattr(chat, "workouts", {})
    chat.workouts[name] = resp.json()["id"]
    for minute in (0, 20, 40):
        moment = datetime(day.year, day.month, day.day, 10, minute, tzinfo=DIARY_TIMEZONE)
        r = chat.web.post(
            f"/api/workouts/{resp.json()['id']}/sets",
            json={
                "exercise_name": "Sentadilla",
                "reps": 8,
                "weight": 60,
                "performed_at": moment.isoformat(),
            },
        )
        assert r.status_code == 201, r.text


@given(P("the phone synced {steps:d} steps for {word}"))
def given_steps(chat, steps, word):
    r = chat.web.put("/api/steps", json={"days": [{"date": day_of(word).isoformat(), "steps": steps}]})
    assert r.status_code == 200, r.text


@when(P("the chat reads {word}'s activity"))
def when_read_day(chat, word):
    chat.operations_before = operations(chat)
    chat.call("get_activity", from_day=day_of(word).isoformat())


@when(P("the chat reads the activity of the last {n:d} days"))
def when_read_range(chat, n):
    chat.call("get_activity", from_day=(today() - timedelta(days=n - 1)).isoformat())


def operations(chat):
    async def read(session):
        return await session.scalar(select(func.count()).select_from(McpOperation))

    return chat.db(read)


def read_day(chat, word):
    days = chat.content()["days"]
    return next(d for d in days if d["date"] == day_of(word).isoformat())


@then(P("yesterday has 1 session lasting {minutes:d} min, timed by its {source}"))
def then_session_timed(chat, minutes, source):
    (s,) = read_day(chat, "yesterday")["sessions"]
    assert s["minutes"] == [minutes, minutes]
    assert s["timed_by"] == source


@then("its blocks keep their speeds: walk 5-5.5 km/h and run 6.5-8.5 km/h")
def then_speeds(chat):
    (s,) = read_day(chat, "yesterday")["sessions"]
    assert [(b["kind"], b["speed_kmh"]) for b in s["blocks"]] == [
        ("strength", None),
        ("walk", [5.0, 5.5]),
        ("run", [6.5, 8.5]),
    ]


@then("that session has 3 sets")
def then_three_sets(chat):
    (s,) = read_day(chat, "yesterday")["sessions"]
    assert s["sets"] == 3


@then(P("yesterday's activity adds up to {minutes:d} min"))
def then_adds_up(chat, minutes):
    day = read_day(chat, "yesterday")
    assert day["minutes"] == [minutes, minutes]
    assert day["sessions_without_duration"] == 0


@then("yesterday's activity adds up to nothing known")
def then_adds_up_nothing(chat):
    assert read_day(chat, "yesterday")["minutes"] is None


@then(P("{word}'s steps are {steps:d}, {status}"))
def then_steps(chat, word, steps, status):
    day = read_day(chat, word)
    assert day["steps"] == steps
    assert day["steps_status"] == {"synced": "synced", "still counting": "counting"}[status]


@then("yesterday's steps are unknown")
def then_steps_unknown(chat):
    day = read_day(chat, "yesterday")
    assert day["steps"] is None
    assert day["steps_status"] == "missing"


@then("yesterday has no sessions recorded, which does not mean rest")
def then_no_sessions(chat):
    day = read_day(chat, "yesterday")
    assert day["sessions"] == []
    assert day["activity_status"] == "none_recorded"


@then("today is marked as not finished")
def then_not_finished(chat):
    assert read_day(chat, "today")["finished"] is False


@then("it gets 3 days, oldest first, ending today")
def then_three_days(chat):
    dates = [d["date"] for d in chat.content()["days"]]
    assert dates == [(today() - timedelta(days=n)).isoformat() for n in (2, 1, 0)]


@then("the chat is told it can read at most 31 days at once")
def then_range_limit(chat):
    assert "31 days" in chat.error()


@then("nothing was written for the chat")
def then_nothing_written(chat):
    assert not chat.result["isError"], chat.result
    assert operations(chat) == chat.operations_before


@then("get_activity is marked read-only")
def then_get_activity_read_only(chat):
    tools = {t["name"]: t["annotations"] for t in chat.result["tools"]}
    assert tools["get_activity"]["readOnlyHint"] is True


# --- Energy balance -------------------------------------------------------------------


@given(P("my kcal target is {kcal:d}"))
def given_target(chat, kcal):
    async def put(session):
        (await session.get(User, chat.user_id)).objetivo_kcal = kcal

    chat.db(put)


@given(P("my profile is male, {cm:d} cm, born in {year:d}"))
def given_profile(chat, cm, year):
    r = chat.web.patch("/api/targets", json={"sex": "male", "height_cm": cm, "birth_year": year})
    assert r.status_code == 200, r.text


@given(P("I weighed {kg:d} kg yesterday"))
def given_weight(chat, kg):
    async def add(session):
        session.add(BodyWeight(user_id=chat.user_id, measured_on=day_of("yesterday"), kg=kg))

    chat.db(add)


MEALS = {"breakfast": "desayuno", "lunch": "comida", "dinner": "cena"}


def eat(chat, total, meals):
    if "Pan" not in chat.foods:
        chat.create_food("Pan", 100)
    day = day_of("yesterday")
    hours = {"desayuno": 9, "comida": 14, "cena": 21}
    for n, slot in enumerate(meals):
        grams = total // len(meals) + (total % len(meals) if n == 0 else 0)
        moment = datetime(day.year, day.month, day.day, hours[slot], tzinfo=DIARY_TIMEZONE)
        chat.log_in_app("Pan", grams, slot=slot, logged_at=moment.isoformat())


@given(P("yesterday I ate {kcal:d} kcal over breakfast, lunch and dinner"))
def given_ate_three(chat, kcal):
    eat(chat, kcal, ["desayuno", "comida", "cena"])


@given(P("yesterday I ate {kcal:d} kcal over breakfast and lunch"))
def given_ate_two(chat, kcal):
    eat(chat, kcal, ["desayuno", "comida"])


@when(P("the chat reads {word}'s food day"))
def when_read_food_day(chat, word):
    chat.operations_before = operations(chat)
    chat.call("get_day", day=day_of(word).isoformat())
    chat.single = chat.content()


@when("the chat reads the food days from yesterday to today")
def when_read_food_days(chat):
    as_of = datetime.fromisoformat(chat.single["energy"]["projection"]["window"]["as_of"])
    with time_machine.travel(as_of, tick=False):
        chat.call("get_days", from_day=day_of("yesterday").isoformat())


def energy(chat):
    return chat.content()["energy"]


@then(P("the energy says {kcal:d} kcal over the target"))
def then_over_target(chat, kcal):
    e = chat.single["energy"]
    assert e["target_difference_kcal"] == kcal
    assert e["intake_kcal"] == 2500


@then("the balance is unknown, because the expenditure is unknown")
def then_unknown_expenditure(chat):
    e = energy(chat)
    assert e["balance_kcal"] is None and e["expenditure_kcal"] is None
    assert "expenditure_unknown" in e["warnings"]
    assert "weight_missing" in e["warnings"]


@then(P("my kcal target is still {kcal:d}"))
def then_target_still(chat, kcal):
    assert chat.content()["target_kcal"] == kcal
    assert operations(chat) == chat.operations_before

    async def read(session):
        return await session.scalar(select(func.count()).select_from(DailyTarget))

    assert chat.db(read) == 0


def basal():
    age = day_of("yesterday").year - 1990
    return (10 * 80 + 6.25 * 180 - 5 * age + 5) * 1.2


def r10(x):
    return int(round(x / 10.0)) * 10


@then(P("the expenditure is my sedentary basal plus {steps_kcal:d} kcal of steps, as a basal estimate"))
def then_expenditure(chat, steps_kcal):
    e = energy(chat)
    assert e["expenditure_method"] == "basal_plus_active"
    assert e["active_kcal"] == [steps_kcal, steps_kcal]
    assert e["active_coverage"] == "complete"
    assert e["sessions"] == 0 and e["steps"] == 8000
    expected = r10(basal() + steps_kcal)
    assert e["expenditure_kcal"] == [expected, expected]
    assert "no_comparable_baseline" in e["warnings"]


@then("the balance is what I ate minus that expenditure")
def then_balance(chat):
    e = energy(chat)
    assert e["balance_sign"] == "intake_minus_expenditure"
    low, high = e["expenditure_kcal"]
    assert e["balance_kcal"] == [r10(2500 - high), r10(2500 - low)]


@then("the balance is unknown, because the day is not over")
def then_not_over(chat):
    e = energy(chat)
    assert e["balance_kcal"] is None
    assert "food_day_not_finished" in e["warnings"]
    assert "day_not_finished" in e["warnings"]


@then("the balance is unknown, because the intake may be incomplete")
def then_intake_incomplete(chat):
    # Sin plan, dos comidas no dicen que fuera todo (política B, #449).
    e = energy(chat)
    assert e["balance_kcal"] is None
    assert e["expenditure_kcal"] is not None
    assert "too_few_meals" in e["warnings"]
    assert e["intake_completeness"] == "unknown"


@then("yesterday's energy is the same in both")
def then_same_energy(chat):
    many = {d["date"]: d for d in chat.content()["days"]}
    assert many[day_of("yesterday").isoformat()]["energy"] == chat.single["energy"]


@then("the app reads the same energy for yesterday")
def then_app_same(chat):
    yesterday = day_of("yesterday").isoformat()
    as_of = datetime.fromisoformat(chat.single["energy"]["projection"]["window"]["as_of"])
    with time_machine.travel(as_of, tick=False):
        resp = chat.web.get("/api/energy", params={"from": yesterday, "to": yesterday})
    assert resp.status_code == 200, resp.text
    (day,) = resp.json()
    assert day["date"] == yesterday
    assert day["energy"] == chat.single["energy"]


TREADMILL = [
    {"kind": "strength", "label": "pierna", "minutes": 15},
    {"kind": "walk", "minutes": 15, "speed_kmh": [5, 5.5], "in_step_count": True},
    {"kind": "run", "minutes": 15, "speed_kmh": [6.5, 8.5], "in_step_count": True},
]


@when(P('the chat logs yesterday\'s mixed session on the treadmill with request id "{rid:Q}"'))
def when_log_treadmill(chat, rid):
    log(chat, [session_of(day_of("yesterday"), TREADMILL)], request_id=rid)


@then("the activity is 380-500 kcal: steps, strength and only what running adds over its steps")
def then_treadmill_once(chat):
    # pasos 320 + fuerza 40–100 + andar 0 (ya en los pasos) + correr 22–80 (lo que
    # supera a 2.250–2.700 pasos), redondeado a 10.
    e = energy(chat)
    assert e["active_kcal"] == [380, 500]
    assert e["sessions"] == 1
