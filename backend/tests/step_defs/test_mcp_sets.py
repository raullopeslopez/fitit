"""Pasos de `mcp_sets.feature`: series de fuerza contadas al chat (#441).

El arnés es el de `test_mcp_food.py`; los pasos que comparte con
`mcp_activity.feature` se registran otra vez aquí, porque pytest-bdd los ata
al módulo que los decora.
"""

import json
import uuid
from datetime import datetime, timedelta

from pytest_bdd import given, scenarios, then, when
from sqlalchemy import select

from app.models import ActivityChange, Exercise, SetEntry
from test_mcp_activity import (
    counts,
    day_of,
    given_app_workout,
    given_client,
    given_linked,
    given_other_user,
    given_read_grant,
    given_write_grant,
    then_duplicate,
    then_n_workouts,
    then_not_found,
    then_not_granted,
    then_refused,
    then_sets_blocks,
    when_list_tools,
    when_read_day,
    workouts_on,
)
from test_mcp_food import (  # noqa: F401 — `chat` y `signing_key` son fixtures
    DIARY_TIMEZONE,
    P,
    chat,
    signing_key,
)

scenarios("../features/mcp_sets.feature")

# Los compartidos, registrados para este módulo.
given("my chat account is linked to my Fitit diary")(given_linked)
given(P('the chat calls as client "{client_id:Q}"'))(given_client)
given(P('reading is granted to client "{client_id:Q}"'))(given_read_grant)
given(P('writing is granted to client "{client_id:Q}"'))(given_write_grant)
given(P('yesterday I logged a workout "{name:Q}" with 3 sets in the app'))(given_app_workout)
given("another user has a workout yesterday")(given_other_user)
when("the chat lists the tools")(when_list_tools)
when(P("the chat reads {word}'s activity"))(when_read_day)
then("the call is refused")(then_refused)
then("the chat is told that workout was not found")(then_not_found)
then(P('the chat is told writing is not granted to client "{client_id:Q}"'))(then_not_granted)
then(P('the chat is told yesterday already has "{name:Q}" with 3 sets, and how to go on'))(
    then_duplicate
)
then(P("{word} has {n:d} workout"))(then_n_workouts)
then(P("{word} has {n:d} workouts"))(then_n_workouts)
then(P('"{name:Q}" has {sets:d} sets and {blocks:d} blocks'))(then_sets_blocks)


def kg(load):
    return {"load": load, "unit": "kg"}


def add(chat, exercises, request_id=None, **where):
    chat.first = chat.result
    return chat.call(
        "log_sets", request_id=request_id or uuid.uuid4().hex, exercises=exercises, **where
    )


def yesterday():
    return {"day": day_of("yesterday").isoformat()}


def into(chat, name):
    return {"workout_id": chat.workouts[name]}


def sets_of(chat, workout_id):
    async def read(session):
        rows = await session.execute(
            select(SetEntry, Exercise.name)
            .join(Exercise, SetEntry.exercise_id == Exercise.id)
            .where(SetEntry.workout_id == workout_id)
            .order_by(SetEntry.set_index)
        )
        return list(rows.all())

    return chat.db(read)


def exercises(chat):
    async def read(session):
        return list(
            await session.scalars(select(Exercise.name).where(Exercise.user_id == chat.user_id))
        )

    return chat.db(read)


def yesterdays_session(chat):
    (workout,) = workouts_on(chat, day_of("yesterday"))
    return workout


# --- Given ---------------------------------------------------------------------------


@given(
    P('yesterday I logged a workout "{name:Q}" with 8 sets of "{exercise:Q}" 5 minutes apart in the app')
)
def given_eight_sets(chat, name, exercise):
    day = day_of("yesterday")
    resp = chat.web.post("/api/workouts", json={"name": name, "date": day.isoformat()})
    assert resp.status_code == 201, resp.text
    chat.workouts = getattr(chat, "workouts", {})
    chat.workouts[name] = resp.json()["id"]
    for n in range(8):
        moment = datetime(day.year, day.month, day.day, 10, 0, tzinfo=DIARY_TIMEZONE) + timedelta(
            minutes=5 * n
        )
        r = chat.web.post(
            f"/api/workouts/{resp.json()['id']}/sets",
            json={"exercise_name": exercise, "reps": 10, "weight": 50, "performed_at": moment.isoformat()},
        )
        assert r.status_code == 201, r.text


@given(P('I have the exercises "{a:Q}" and "{b:Q}"'))
def given_exercises(chat, a, b):
    async def put(session):
        for name in (a, b):
            session.add(Exercise(user_id=chat.user_id, name=name, kind="strength"))
        await session.flush()
        return {
            e.name: e.id
            for e in await session.scalars(select(Exercise).where(Exercise.user_id == chat.user_id))
        }

    chat.exercise_ids = chat.db(put)


@given(
    P('the chat added to "{name:Q}" 2 sets of "{exercise:Q}" at 50 and 55 kg for 10 and 8 reps')
)
def given_chat_added(chat, name, exercise):
    if name not in getattr(chat, "workouts", {}):
        given_eight_sets(chat, name, "Press banca")
    add(
        chat,
        [{"exercise": exercise, "sets": [{"reps": 10, **kg(50)}, {"reps": 8, **kg(55)}]}],
        **into(chat, name),
    )
    chat.added = [s["set_id"] for s in chat.content()["sets"]]
    chat.current = name


# --- When ----------------------------------------------------------------------------


@when(
    P(
        'the chat adds to "{name:Q}" 8 sets of "{exercise:Q}" at 60, 60, 65, 65, 70, 70, 75 '
        "and 80 kg for 10, 10, 8, 8, 6, 6, 4 and 3 reps"
    )
)
def when_add_eight(chat, name, exercise):
    loads = [60, 60, 65, 65, 70, 70, 75, 80]
    reps = [10, 10, 8, 8, 6, 6, 4, 3]
    chat.expected = list(zip(loads, reps))
    add(
        chat,
        [{"exercise": exercise, "sets": [{"reps": r, **kg(w)} for w, r in chat.expected]}],
        **into(chat, name),
    )


@when(P('the chat logs yesterday {n:d} sets of "{exercise:Q}" at {load:d} kg for {reps:d} reps'))
@when(P('the chat logs yesterday {n:d} set of "{exercise:Q}" at {load:d} kg for {reps:d} reps'))
def when_log_kg(chat, n, exercise, load, reps):
    add(chat, [{"exercise": exercise, "sets": [{"reps": reps, **kg(load)}] * n}], **yesterday())


@when(P('the chat logs yesterday 1 set of "{exercise:Q}" at {load:d} lb for {reps:d} reps'))
def when_log_lb(chat, exercise, load, reps):
    add(
        chat,
        [{"exercise": exercise, "sets": [{"reps": reps, "load": load, "unit": "lb"}]}],
        **yesterday(),
    )


@when(P('the chat logs yesterday 1 set of "{exercise:Q}" with no load for {reps:d} reps'))
def when_log_bodyweight(chat, exercise, reps):
    add(chat, [{"exercise": exercise, "sets": [{"reps": reps}]}], **yesterday())


@when(P('the chat logs yesterday 1 set of "{exercise:Q}" at {load:d} with no unit for {reps:d} reps'))
def when_log_no_unit(chat, exercise, load, reps):
    add(chat, [{"exercise": exercise, "sets": [{"reps": reps, "load": load}]}], **yesterday())


@when(P('the chat adds to "{name:Q}" 2 sets of "{exercise:Q}" with request id "{rid:Q}"'))
def when_add_with_id(chat, name, exercise, rid):
    add(
        chat,
        [{"exercise": exercise, "sets": [{"reps": 5, **kg(100)}] * 2}],
        request_id=rid,
        **into(chat, name),
    )


@when(P('the chat adds to "{name:Q}" sets of "{exercise:Q}" and of a cardio exercise "{cardio:Q}"'))
def when_add_with_cardio(chat, name, exercise, cardio):
    async def put(session):
        session.add(Exercise(user_id=chat.user_id, name=cardio, kind="cardio"))

    chat.db(put)
    add(
        chat,
        [
            {"exercise": exercise, "sets": [{"reps": 5, **kg(100)}]},
            {"exercise": cardio, "sets": [{"reps": 1}]},
        ],
        **into(chat, name),
    )


@when(P('the chat adds 1 set of "{exercise:Q}" to the other user\'s workout'))
def when_add_other(chat, exercise):
    add(
        chat,
        [{"exercise": exercise, "sets": [{"reps": 5, **kg(100)}]}],
        workout_id=chat.other_workout_id,
    )


@when(P('the chat logs yesterday 1 set of the exercise "{exercise:Q}" by its id'))
def when_log_by_id(chat, exercise):
    add(
        chat,
        [{"exercise_id": chat.exercise_ids[exercise], "sets": [{"reps": 10, **kg(40)}]}],
        **yesterday(),
    )


@when(P('the chat logs yesterday 1 set of the new exercise "{exercise:Q}"'))
def when_log_new(chat, exercise):
    add(
        chat,
        [{"exercise": exercise, "new_exercise": True, "sets": [{"reps": 10, **kg(40)}]}],
        **yesterday(),
    )


@when("the chat reads yesterday's activity with its sets")
def when_read_with_sets(chat):
    chat.call("get_activity", from_day=day_of("yesterday").isoformat(), with_sets=True)


def correct(chat, workout_id, corrections):
    return chat.call(
        "correct_sets",
        request_id=uuid.uuid4().hex,
        workout_id=workout_id,
        corrections=corrections,
    )


@when("the chat corrects the second added set to 60 kg for 6 reps")
def when_correct_added(chat):
    correct(
        chat,
        chat.workouts[chat.current],
        [{"set_id": chat.added[1], "set": {"reps": 6, **kg(60)}}],
    )


@when("the chat removes the second added set")
def when_remove_added(chat):
    correct(chat, chat.workouts[chat.current], [{"set_id": chat.added[1], "remove": True}])


@when(P('the chat corrects the first set of "{name:Q}" to 60 kg for 6 reps'))
def when_correct_app_set(chat, name):
    first, _ = sets_of(chat, chat.workouts[name])[0]
    chat.app_set = (first.id, first.reps, first.weight)
    correct(chat, chat.workouts[name], [{"set_id": first.id, "set": {"reps": 6, **kg(60)}}])


# --- Then ----------------------------------------------------------------------------


@then(P('the answer says 8 sets were added and "{name:Q}" has {total:d}'))
def then_added(chat, name, total):
    out = chat.content()
    assert out["status"] == "added"
    assert out["workout_id"] == chat.workouts[name]
    assert len(out["sets"]) == 8
    assert out["total_sets"] == total
    assert out["created_exercises"] == []


@then(
    P('"{name:Q}" has 16 sets of "{exercise:Q}", the last 8 from the chat with those loads and reps')
)
def then_sixteen(chat, name, exercise):
    rows = sets_of(chat, chat.workouts[name])
    assert len(rows) == 16
    assert {n for _, n in rows} == {exercise}
    assert [s.source for s, _ in rows] == [None] * 8 + ["chat"] * 8
    assert [(s.weight, s.reps) for s, _ in rows[8:]] == chat.expected
    assert [s.set_index for s, _ in rows] == list(range(16))


@then(P('there is still one exercise called "{exercise:Q}"'))
def then_one_exercise(chat, exercise):
    assert exercises(chat) == [exercise]


@then(P('"{name:Q}" still lasts {minutes:d} min, timed by its sets'))
def then_still_lasts(chat, name, minutes):
    chat.call("get_activity", from_day=day_of("yesterday").isoformat())
    (s,) = next(d for d in chat.content()["days"] if d["date"] == day_of("yesterday").isoformat())[
        "sessions"
    ]
    assert s["minutes"] == [minutes, minutes]
    assert s["timed_by"] == "sets"
    assert s["sets"] == 16
    # La app dice lo mismo que el chat: la serie del chat no estira la sesión.
    workout = chat.web.get(f"/api/workouts/{chat.workouts[name]}").json()
    assert workout["duration_seconds"] == minutes * 60


@then(P('the log of changes has the 8 added sets of "{name:Q}"'))
def then_change_added(chat, name):
    async def read(session):
        return list(await session.scalars(select(ActivityChange).where(ActivityChange.action == "add_sets")))

    (change,) = chat.db(read)
    assert change.workout_id == chat.workouts[name]
    assert change.before is None
    assert len(json.loads(change.after)) == 8


@then(P('yesterday has one workout from the chat named "{name:Q}" with {n:d} sets'))
def then_new_session(chat, name, n):
    out = chat.content()
    assert out["status"] == "logged"
    workout = yesterdays_session(chat)
    assert (workout.name, workout.source) == (name, "chat")
    assert counts(chat, workout.id) == (n, 0)
    assert out["created_exercises"] == [name]


@then("yesterday's session has no known duration")
def then_no_duration(chat):
    chat.call("get_activity", from_day=day_of("yesterday").isoformat())
    (s,) = chat.content()["days"][0]["sessions"]
    assert s["minutes"] is None and s["timed_by"] is None


@then(P("that set weighs {weight:g} kg"))
def then_weighs(chat, weight):
    ((entry, _),) = sets_of(chat, yesterdays_session(chat).id)
    assert entry.weight == weight


@then(P("that set has {reps:d} reps and no weight"))
def then_no_weight(chat, reps):
    ((entry, _),) = sets_of(chat, yesterdays_session(chat).id)
    assert (entry.reps, entry.weight) == (reps, None)


@then("both answers are the same")
def then_same(chat):
    assert chat.first["structuredContent"] == chat.result["structuredContent"]


@then(P('the chat is told "{name:Q}" is not a strength exercise'))
def then_not_strength(chat, name):
    message = chat.error()
    assert f'"{name}" is not a strength exercise' in message and "log_activity" in message


@then("the other user's workout has no sets")
def then_other_no_sets(chat):
    assert counts(chat, chat.other_workout_id)[0] == 0


@then(P('the chat is told "{said:Q}" is unclear between "{a:Q}" and "{b:Q}", with their ids'))
def then_unclear(chat, said, a, b):
    message = chat.error()
    assert f'"{said}" is unclear between' in message
    for name in (a, b):
        assert f'exercise_id {chat.exercise_ids[name]} "{name}"' in message
    assert "new_exercise" in message


@then(P("there are {n:d} exercises"))
def then_n_exercises(chat, n):
    assert len(exercises(chat)) == n


@then(P("yesterday's set is of \"{exercise:Q}\""))
def then_set_of(chat, exercise):
    rows = sets_of(chat, yesterdays_session(chat).id)
    assert {n for _, n in rows} == {exercise}


@then(
    P(
        'that session lists 10 sets, the last two of "{exercise:Q}" at 50 and 55 kg from the chat'
    )
)
def then_lists(chat, exercise):
    (s,) = next(d for d in chat.content()["days"] if d["date"] == day_of("yesterday").isoformat())[
        "sessions"
    ]
    listed = s["set_list"]
    assert len(listed) == 10
    assert [(x["exercise"], x["weight_kg"], x["reps"], x["source"]) for x in listed[8:]] == [
        (exercise, 50, 10, "chat"),
        (exercise, 55, 8, "chat"),
    ]
    assert [x["set_id"] for x in listed[8:]] == chat.added
    chat.listed = listed


@then("the first 8 sets are from the app")
def then_first_from_app(chat):
    assert [x["source"] for x in chat.listed[:8]] == [None] * 8


@then("that session has 3 sets and no set list")
def then_no_list(chat):
    (s,) = next(d for d in chat.content()["days"] if d["date"] == day_of("yesterday").isoformat())[
        "sessions"
    ]
    assert s["sets"] == 3 and s["set_list"] is None


@then(P("that set has {reps:d} reps and weighs {weight:g} kg"))
def then_corrected(chat, reps, weight):
    out = chat.content()
    assert out["status"] == "corrected"
    entry = next(s for s, _ in sets_of(chat, chat.workouts[chat.current]) if s.id == chat.added[1])
    assert (entry.reps, entry.weight) == (reps, weight)


@then("the log of changes has a set correction with its before and after")
def then_change_corrected(chat):
    async def read(session):
        return list(
            await session.scalars(select(ActivityChange).where(ActivityChange.action == "correct_sets"))
        )

    (change,) = chat.db(read)
    (before,) = json.loads(change.before)
    (after,) = json.loads(change.after)
    assert (before["weight_kg"], before["reps"]) == (55, 8)
    assert (after["weight_kg"], after["reps"]) == (60, 6)


@then("the chat is told that set was not logged by the chat")
def then_not_chat_set(chat):
    assert "were not logged by the chat" in chat.error()


@then(P('the first set of "{name:Q}" is as it was'))
def then_app_set_untouched(chat, name):
    first, _ = sets_of(chat, chat.workouts[name])[0]
    assert (first.id, first.reps, first.weight) == chat.app_set


@then("log_sets is marked as writing and correct_sets as destructive")
def then_annotations(chat):
    tools = {t["name"]: t["annotations"] for t in chat.result["tools"]}
    assert tools["log_sets"]["readOnlyHint"] is False
    assert tools["log_sets"]["destructiveHint"] is False
    assert tools["correct_sets"]["destructiveHint"] is True


@then("report_feedback accepts the activity tools")
def then_feedback_enum(chat):
    (tool,) = [t for t in chat.result["tools"] if t["name"] == "report_feedback"]
    schema = json.dumps(tool["inputSchema"])
    for name in ("get_activity", "log_activity", "correct_activity", "log_sets", "correct_sets"):
        assert f'"{name}"' in schema

