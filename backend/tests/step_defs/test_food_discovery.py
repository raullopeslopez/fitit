"""Pasos de food_discovery.feature: el motor de candidatos por REST (#421)."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import func, select

from app.models import Food, LogEntry, PantryItem, User
from app.naming import fold_exercise_name as fold
from app.nutrition import food_log_date

scenarios("../features/food_discovery.feature")

FAMILY_CODE = {"dairy": "0502", "meat": "0402"}
FAMILY_NAME = {"dairy": "lacteo", "meat": "carne"}


def _register(client, username):
    resp = client.post("/auth/register", json={"username": username, "password": "s3cretpass"})
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture()
def world(unauthed_stack):
    client, sm = unauthed_stack
    me = _register(client, "yo")

    async def uid():
        async with sm() as s:
            return (await s.execute(select(User.id).where(User.username == "yo"))).scalar_one()

    return {"client": client, "sm": sm, "me": me, "uid": asyncio.run(uid())}


def _run(world, fn):
    async def go():
        async with world["sm"]() as s:
            out = await fn(s)
            await s.commit()
            return out

    return asyncio.run(go())


def _catalogue(
    world, name, *, brand=None, family=None, kcal=None, protein=None, fiber=5.0, variant=None
):
    async def add(s):
        s.add(
            Food(
                user_id=None,
                name=name,
                name_folded=fold(name),
                brand=brand,
                brand_folded=fold(brand) if brand else None,
                source="off" if brand else "ciqual",
                variant=variant,
                kcal_100g=kcal,
                protein_100g=protein,
                fat_100g=1.0,
                carbs_100g=5.0,
                fiber_100g=fiber,
                subgroup_code=FAMILY_CODE.get(family),
                group_code=FAMILY_CODE[family][:2] if family else None,
            )
        )

    _run(world, add)


def _food_id(world, name, mine=False):
    async def get(s):
        stmt = select(Food.id).where(Food.name == name, Food.user_id.is_(None) != mine)
        return (await s.execute(stmt.order_by(Food.id))).scalars().first()

    return _run(world, get)


def _eat(world, name, days_ago):
    food_id = _food_id(world, name)
    today = food_log_date(datetime.now(UTC))

    async def add(s):
        for d in days_ago:
            s.add(
                LogEntry(
                    user_id=world["uid"],
                    logged_at=datetime.now(UTC) - timedelta(days=d),
                    log_date=today - timedelta(days=d),
                    food_id=food_id,
                    food_name_snapshot=name,
                    grams=100,
                )
            )

    _run(world, add)


# --- Given ---------------------------------------------------------------------------


@given(
    parsers.re(
        r'the shared catalogue has "(?P<name>[^"]+)"(?: from "(?P<brand>[^"]+)")?'
        r"(?: in the (?P<family>dairy|meat) family)? with (?P<kcal>[\d.]+) kcal and "
        r"(?P<protein>[\d.]+) g of protein per 100 g$"
    )
)
def given_catalogue(world, name, brand, family, kcal, protein):
    _catalogue(world, name, brand=brand, family=family, kcal=float(kcal), protein=float(protein))


@given(
    parsers.parse(
        'the shared catalogue has "{name}" in the culinary ingredients group with {kcal:g} kcal '
        "and {protein:g} g of protein per 100 g"
    )
)
def given_ingredient(world, name, kcal, protein):
    _catalogue(world, name, kcal=kcal, protein=protein)

    async def classify(s):
        food = (await s.execute(select(Food).where(Food.name == name))).scalar_one()
        food.group_code, food.subgroup_code = "10", "1004"

    _run(world, classify)


@given(
    parsers.parse(
        'the shared catalogue has "{name}" from "{brand}" with variant "{variant}" '
        "with {kcal:g} kcal and {protein:g} g of protein per 100 g"
    )
)
def given_variant(world, name, brand, variant, kcal, protein):
    _catalogue(world, name, brand=brand, variant=variant, kcal=kcal, protein=protein)


@given(
    parsers.parse(
        'the shared catalogue has "{name}" with {kcal:g} kcal and unknown protein per 100 g'
    )
)
def given_unknown_protein(world, name, kcal):
    _catalogue(world, name, kcal=kcal, protein=None)


@given(
    parsers.parse(
        'the shared catalogue has "{name}" with {kcal:g} kcal, {protein:g} g of protein '
        "and unknown fiber per 100 g"
    )
)
def given_unknown_fiber(world, name, kcal, protein):
    _catalogue(world, name, kcal=kcal, protein=protein, fiber=None)


@given(
    parsers.parse(
        "the shared catalogue has {n:d} more foods with {protein:g} g of protein per 100 g"
    )
)
def given_many(world, n, protein):
    for i in range(n):
        _catalogue(world, f"Proteico {i:02d}", kcal=150, protein=protein)


@given(parsers.parse('the shared catalogue\'s "{name}" has barcode "{code}"'))
def given_barcode(world, name, code):
    food_id = _food_id(world, name)

    async def set_code(s):
        (await s.get(Food, food_id)).barcode = code

    _run(world, set_code)


@given(parsers.parse('I have created "{name}" from "{brand}" with barcode "{code}"'))
def given_mine(world, name, brand, code):
    resp = world["client"].post(
        "/foods",
        json={"name": name, "brand": brand, "barcode": code, "kcal_100g": 63, "protein_100g": 11},
        headers=world["me"],
    )
    assert resp.status_code == 201, resp.text


@given(
    parsers.parse(
        'another user has created "{name}" with {kcal:g} kcal and {protein:g} g of protein per 100 g'
    )
)
def given_other_user(world, name, kcal, protein):
    other = _register(world["client"], "otro")
    resp = world["client"].post(
        "/foods", json={"name": name, "kcal_100g": kcal, "protein_100g": protein}, headers=other
    )
    assert resp.status_code == 201, resp.text


@given(parsers.parse('I have eaten "{name}" twice in the last four weeks'))
def given_eaten_twice(world, name):
    _eat(world, name, [3, 20])


@given(parsers.parse('I ate "{name}" forty days ago'))
def given_eaten_long_ago(world, name):
    _eat(world, name, [40])


@given(parsers.parse('I have eaten "{name}" this week and last week'))
def given_weekly(world, name):
    _eat(world, name, [1, 9])


# --- When ----------------------------------------------------------------------------


def _ask(world, body, *, expect=200):
    world["before"] = _counts(world)
    resp = world["client"].post("/foods/discover", json=body, headers=world["me"])
    assert resp.status_code == expect, resp.text
    return resp.json()


def _exclude(text):
    return [text] if text else []


@when(
    parsers.re(
        r"I ask for foods with at least (?P<protein>[\d.]+) g of protein per 100 g"
        r'(?: excluding "(?P<excl>[^"]+)")?$'
    ),
    target_fixture="answer",
)
def when_protein(world, protein, excl):
    return _ask(
        world, {"per_100g": {"protein": {"min": float(protein)}}, "exclude": _exclude(excl)}
    )


@when(
    parsers.parse("I ask for foods with at least {ratio:g} g of protein per 100 kcal"),
    target_fixture="answer",
)
def when_protein_ratio(world, ratio):
    return _ask(world, {"protein_per_100kcal_min": ratio})


@then(parsers.parse('"{name}" is a candidate'))
def then_candidate(answer, name):
    assert name in [c["name"] for c in answer["candidates"]]


@when(
    parsers.parse(
        "I ask for foods with at least {protein:g} g of protein and at most {kcal:g} kcal per 100 g"
    ),
    target_fixture="answer",
)
def when_combined(world, protein, kcal):
    return _ask(world, {"per_100g": {"protein": {"min": protein}, "kcal": {"max": kcal}}})


@when(
    parsers.re(
        r'I ask for foods in the (?P<family>dairy|meat) family(?: excluding "(?P<excl>[^"]+)")?$'
    ),
    target_fixture="answer",
)
def when_family(world, family, excl):
    return _ask(world, {"family": FAMILY_NAME[family], "exclude": _exclude(excl)})


@when(parsers.parse('I ask for foods like "{like}"'), target_fixture="answer")
def when_like(world, like):
    return _ask(world, {"like": like})


@when(parsers.parse('I ask for foods from "{brand}"'), target_fixture="answer")
def when_brand(world, brand):
    return _ask(world, {"brand": brand})


@when("I ask for habitual foods", target_fixture="answer")
def when_habitual(world):
    return _ask(world, {"mode": "habitual"})


@when(
    parsers.parse("I ask for foods to discover with at least {protein:g} g of protein per 100 g"),
    target_fixture="answer",
)
def when_discover(world, protein):
    return _ask(world, {"mode": "descubrimiento", "per_100g": {"protein": {"min": protein}}})


@when(parsers.parse('I ask for foods excluding "{excl}"'), target_fixture="answer")
def when_excluding(world, excl):
    return _ask(world, {"exclude": [excl]})


@when(parsers.parse("I ask for {k:d} candidates"), target_fixture="answer")
def when_k(world, k):
    return _ask(world, {"k": k}, expect=422)


@when(
    parsers.parse("I ask in one batch for {a:d} dairy foods and {b:d} meat foods"),
    target_fixture="answer",
)
def when_batch(world, a, b):
    body = {"queries": [{"family": "lacteo", "k": a}, {"family": "carne", "k": b}]}
    resp = world["client"].post("/foods/discover/batch", json=body, headers=world["me"])
    return {"status": resp.status_code, "body": resp.json()}


@when(
    parsers.parse("I ask for foods with at least {protein:g} g of protein per 100 g twice"),
    target_fixture="answers",
)
def when_twice(world, protein):
    body = {"per_100g": {"protein": {"min": protein}}}
    return [_ask(world, body), _ask(world, body)]


def _counts(world):
    async def count(s):
        return [
            (await s.execute(select(func.count()).select_from(t))).scalar_one()
            for t in (LogEntry, Food, PantryItem)
        ]

    return _run(world, count)


# --- Then ----------------------------------------------------------------------------


def _names(answer):
    return [c["name"] for c in answer["candidates"]]


def _one(answer, name):
    rows = [c for c in answer["candidates"] if c["name"] == name]
    assert rows, f"{name} is not in {_names(answer)}"
    return rows[0]


@then(parsers.re(r"the candidates are (?P<names>.+)$"))
def then_candidates(answer, names):
    expected = {n.strip().strip('"') for n in names.replace(" and ", ", ").split(", ")}
    assert set(_names(answer)) == expected


@then(parsers.parse('"{name}" matched by its family'))
def then_by_family(answer, name):
    assert _one(answer, name)["matched_by"] == "family"


@then(parsers.parse('"{name}" matched by its name, with its family unknown'))
def then_by_name(answer, name):
    row = _one(answer, name)
    assert row["matched_by"] == "name"
    assert row["family"] is None
    assert "family_unknown" in row["uncertainty"]


@then(parsers.parse('"{name}" is known to me, eaten {n:d} times'))
def then_known(answer, name, n):
    row = _one(answer, name)
    assert (row["novelty"], row["times_eaten"]) == ("known", n)


@then(parsers.parse('"{name}" is new to me'))
def then_new(answer, name):
    assert _one(answer, name)["novelty"] == "new_to_you"


@then("there are no candidates")
def then_none(answer):
    assert answer["candidates"] == []


@then("the answer says there is no history in the window")
def then_no_history(answer):
    assert "no_history_in_window" in answer["reasons"]


@then("the answer says nothing passed the filters")
def then_nothing(answer):
    assert "nothing_passed_filters" in answer["reasons"]


@then("every candidate's availability is unknown")
def then_unknown_availability(answer):
    assert {c["availability"] for c in answer["candidates"]} == {"unknown"}


@then(parsers.parse('"{name}" is probably available'))
def then_probable(answer, name):
    assert _one(answer, name)["availability"] == "probable"


@then(parsers.parse('"{name}" passed the restriction'))
def then_passed(answer, name):
    assert _one(answer, name)["restriction_check"] == "passed"


@then(parsers.parse('"{name}" could only be checked by name'))
def then_name_only(answer, name):
    assert _one(answer, name)["restriction_check"] == "name_only"


@then(parsers.parse('"{name}" is not a candidate'))
def then_absent(answer, name):
    assert name not in _names(answer)


@then(parsers.parse("the answer says {n:d} food was left out for an unknown {nutrient}"))
def then_excluded_unknown(answer, n, nutrient):
    assert answer["excluded_unknown"] == {nutrient: n}


@then(parsers.parse('"{name}" is a candidate with {nutrient} unknown'))
def then_nutrient_unknown(answer, name, nutrient):
    row = _one(answer, name)
    assert row["per_100g"][nutrient] is None
    assert f"{nutrient}_unknown" in row["uncertainty"]


@then(parsers.parse('"{name}" is a candidate once, and it is mine'))
def then_once_mine(answer, name):
    rows = [c for c in answer["candidates"] if c["name"] == name]
    assert len(rows) == 1 and rows[0]["mine"] is True


@then(parsers.parse('"{name}" is a candidate twice'))
def then_twice(answer, name):
    assert _names(answer).count(name) == 2


@then(parsers.parse('"{name}" is a product from "{source}"'))
def then_product(answer, name, source):
    row = _one(answer, name)
    assert (row["kind"], row["provenance"]) == ("product", source)


@then(parsers.parse('"{name}" is a generic food from "{source}"'))
def then_generic(answer, name, source):
    row = _one(answer, name)
    assert (row["kind"], row["provenance"]) == ("generic", source)


@then(parsers.parse("I get {n:d} candidates"))
def then_count(answer, n):
    assert len(answer["candidates"]) == n


@then(parsers.parse("the answer says {n:d} foods passed the filters"))
def then_passed_count(answer, n):
    assert answer["passed_filters"] == n


@then("the request is refused as invalid")
def then_refused(answer):
    # `_ask(expect=422)` ya lo comprobó; el lote trae su propio estado.
    if "status" in answer:
        assert answer["status"] == 422


@then("the first answer is the dairy foods and the second the meat foods")
def then_batch(answer):
    assert answer["status"] == 200, answer
    dairy, meat = answer["body"]["results"]
    assert set(_names(dairy)) == {"Yogur griego", "Queso fresco batido", "Skyr natural"}
    assert set(_names(meat)) == {"Pechuga de pavo"}


@then("both answers list the same foods in the same order")
def then_same_order(answers):
    assert [c["food_id"] for c in answers[0]["candidates"]] == [
        c["food_id"] for c in answers[1]["candidates"]
    ]
    assert answers[0]["candidates"]


@then("my diary, the foods and my pantry are unchanged")
def then_unchanged(world, answer):
    assert answer["candidates"]
    assert _counts(world) == world["before"]


# --- Ranking (#422) ------------------------------------------------------------------


@given(parsers.re(r'I have eaten "(?P<name>[^"]+)" on (?P<n>\d+) days? in the last four weeks'))
def given_eaten_on_days(world, name, n):
    # Desde hace cuatro días: lo de los tres últimos es «reciente» y baja.
    _eat(world, name, [4 + 3 * i for i in range(int(n))])


@given(parsers.parse('I ate "{name}" sixty days ago'))
def given_eaten_sixty_days_ago(world, name):
    _eat(world, name, [60])


@given(parsers.parse('I have eaten "{name}" yesterday and ten days ago'))
def given_eaten_yesterday(world, name):
    _eat(world, name, [1, 10])


@given(
    parsers.parse(
        'the shared catalogue has "{name}" with {kcal:g} kcal and {protein:g} g of protein '
        "and nothing else known per 100 g"
    )
)
def given_sparse(world, name, kcal, protein):
    async def add(s):
        s.add(
            Food(
                name=name,
                name_folded=fold(name),
                source="ciqual",
                kcal_100g=kcal,
                protein_100g=protein,
            )
        )

    _run(world, add)


@given(
    parsers.parse(
        "the shared catalogue has {n:d} dairy foods with {kcal:g} kcal and {protein:g} g of protein per 100 g"
    )
)
def given_dairy_many(world, n, kcal, protein):
    for i in range(n):
        _catalogue(world, f"Requesón {i}", family="dairy", kcal=kcal, protein=protein)


def _buy(world, name, days_ago):
    food_id = _food_id(world, name)
    today = food_log_date(datetime.now(UTC))

    async def add(s):
        s.add(
            PantryItem(
                user_id=world["uid"],
                food_id=food_id,
                grams=500,
                bought_on=today - timedelta(days=days_ago),
            )
        )

    _run(world, add)


@given(parsers.parse('I bought "{name}" two days ago'))
def given_bought_recently(world, name):
    _buy(world, name, 2)


@given(parsers.parse('I bought "{name}" twenty days ago'))
def given_bought_long_ago(world, name):
    _buy(world, name, 20)


@then(parsers.re(r"the order is (?P<names>.+)$"))
def then_order(answer, names):
    expected = [n.strip().strip('"') for n in names.split(", ")]
    got = [n for n in _names(answer) if n in expected]
    assert got == expected, _names(answer)


@then(parsers.parse('"{name}" says "{reason}"'))
def then_says(answer, name, reason):
    assert reason in _one(answer, name)["reasons"]


@then("the first three include one I know and one that is new to me")
def then_mixed(answer):
    top = {c["novelty"] for c in answer["candidates"][:3]}
    assert {"known", "new_to_you"} <= top, answer["candidates"][:3]


@then(parsers.parse('"{name}" is not eaten lately'))
def then_not_lately(answer, name):
    assert _one(answer, name)["novelty"] == "not_recently"


@then(parsers.parse('"{first}" comes before "{second}"'))
def then_before(answer, first, second):
    names = _names(answer)
    assert names.index(first) < names.index(second), names


@then("the first two candidates are of different families")
def then_varied(answer):
    a, b = answer["candidates"][:2]
    assert a["family"] != b["family"], (a["name"], b["name"])


@then(parsers.parse('"{name}" is known to be at home'))
def then_at_home(answer, name):
    assert _one(answer, name)["availability"] == "known"


@then(parsers.parse('"{name}" availability is unknown'))
def then_availability_unknown(answer, name):
    assert _one(answer, name)["availability"] == "unknown"


@then(parsers.parse('the answer was ordered by "{version}"'))
def then_version(answer, version):
    assert answer["ranking"] == version


@then("every candidate has at least one reason")
def then_reasons(answer):
    assert all(c["reasons"] for c in answer["candidates"])
