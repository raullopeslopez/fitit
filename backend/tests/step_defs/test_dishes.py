from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../features/dishes.feature")


# --- alimentos ---------------------------------------------------------------
@given(parsers.parse('a food "{name}" with {kcal:g} kcal and {protein:g} g of protein per 100 g'))
def given_food(client, name, kcal, protein):
    resp = client.post("/foods", json={"name": name, "kcal_100g": kcal, "protein_100g": protein})
    assert resp.status_code == 201, resp.text


@given(parsers.parse('a food "{name}" with {kcal:g} kcal per 100 g'))
def given_food_kcal(client, name, kcal):
    resp = client.post("/foods", json={"name": name, "kcal_100g": kcal})
    assert resp.status_code == 201, resp.text


@given(parsers.parse('a food "{name}" with {kcal:g} kcal per 100 g and no fibre on record'))
def given_food_no_fibre(client, name, kcal):
    # `fiber_100g` omitido a propósito: desconocido, que no es 0.
    resp = client.post("/foods", json={"name": name, "kcal_100g": kcal})
    assert resp.status_code == 201, resp.text


def _food_id(client, name):
    match = next(f for f in client.get(f"/foods?q={name}").json() if f["name"] == name)
    return match["id"]


# --- platos ------------------------------------------------------------------
def _save(client, name, servings, pairs, **extra):
    body = {
        "name": name,
        "servings": servings,
        "ingredients": [{"food_id": _food_id(client, food), "grams": grams} for grams, food in pairs],
        **extra,
    }
    resp = client.post("/dishes", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


@given(
    parsers.parse(
        'a dish "{name}" for {servings:d} servings with {g1:g} g of "{f1}" and {g2:g} g of "{f2}"'
    )
)
@when(
    parsers.parse(
        'I save a dish "{name}" for {servings:d} servings with {g1:g} g of "{f1}" and {g2:g} g of "{f2}"'
    )
)
def save_two(client, name, servings, g1, f1, g2, f2):
    _save(client, name, servings, [(g1, f1), (g2, f2)])


@given(parsers.parse('a dish "{name}" for {servings:d} servings with {g1:g} g of "{f1}"'))
@when(parsers.parse('I save a dish "{name}" for {servings:d} servings with {g1:g} g of "{f1}"'))
def save_one(client, name, servings, g1, f1):
    _save(client, name, servings, [(g1, f1)])


@when(
    parsers.parse(
        'I save a dish "{name}" weighed {basis:w}, cooked in the {method}, '
        'for {servings:d} serving with {g1:g} g of "{f1}"'
    )
)
def save_with_method(client, name, basis, method, servings, g1, f1):
    _save(client, name, servings, [(g1, f1)], basis=basis, method=method.replace(" ", "_"))


def _dish(client, name):
    match = next((d for d in client.get("/dishes").json() if d["name"] == name), None)
    assert match is not None, f"{name} no está entre los platos"
    return client.get(f"/dishes/{match['id']}").json()


@when(parsers.parse('I correct "{name}" to {servings:d} servings'))
def correct_servings(client, name, servings):
    dish = _dish(client, name)
    resp = client.patch(f"/dishes/{dish['id']}", json={"servings": servings})
    assert resp.status_code == 200, resp.text


# --- registrar ---------------------------------------------------------------
def _log(client, name, servings, slot):
    dish = _dish(client, name)
    resp = client.post(
        f"/dishes/{dish['id']}/log", json={"servings": servings, "meal_slot": slot}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@given(parsers.parse('I log {servings:d} serving of "{name}" at {slot:w}'))
@when(parsers.parse('I log {servings:d} serving of "{name}" at {slot:w}'))
@when(parsers.parse('I log {servings:d} servings of "{name}" at {slot:w}'))
def log_dish(client, servings, name, slot):
    _log(client, name, servings, slot)


# --- comprobaciones ----------------------------------------------------------
@then(parsers.parse('"{name}" has {kcal:g} kcal per serving'))
def then_kcal_per_serving(client, name, kcal):
    assert _dish(client, name)["per_serving"]["kcal"] == kcal


@then(parsers.parse('"{name}" has {protein:g} g of protein per serving'))
def then_protein_per_serving(client, name, protein):
    assert _dish(client, name)["per_serving"]["protein"] == protein


@then(parsers.parse('"{name}" has unknown fibre per serving, not zero'))
def then_fibre_unknown(client, name):
    assert _dish(client, name)["per_serving"]["fiber"] is None


@then(parsers.parse('"{name}" is weighed {basis:w}'))
def then_basis(client, name, basis):
    assert _dish(client, name)["basis"] == basis


@then(parsers.parse('"{name}" was cooked in the {method}'))
def then_method(client, name, method):
    assert _dish(client, name)["method"] == method.replace(" ", "_")


def _day(client):
    return client.get("/food-log").json()


@then(parsers.parse("the diary holds {count:d} entries"))
@then(parsers.parse("the diary holds {count:d} entry"))
def then_entry_count(client, count):
    assert len(_day(client)["entries"]) == count


@then(parsers.parse("that entry records {grams:g} g"))
def then_entry_grams(client, grams):
    (entry,) = _day(client)["entries"]
    assert entry["grams"] == grams


def _slot_kcal(client, slot):
    row = next(s for s in _day(client)["by_slot"] if s["slot"] == slot)
    return row["totals"]["kcal"]


@then(parsers.parse("{slot:w} totals {kcal:g} kcal"))
@then(parsers.parse("{slot:w} still totals {kcal:g} kcal"))
def then_slot_totals(client, slot, kcal):
    assert _slot_kcal(client, slot) == kcal


@when(parsers.parse('I search the food catalogue for "{name}"'), target_fixture="catalogue_hits")
def when_search_catalogue(client, name):
    return client.get(f"/foods?q={name}").json()


@then("the food catalogue has nothing by that name")
def then_catalogue_empty(catalogue_hits):
    assert catalogue_hits == []


@then(parsers.parse('there is no way to delete "{name}"'))
def then_no_delete(client, name):
    dish = _dish(client, name)
    resp = client.delete(f"/dishes/{dish['id']}")
    assert resp.status_code in (404, 405), resp.text


# --- el plato en el diario (#503) --------------------------------------------
def _entry(client, food_name):
    return next(e for e in _day(client)["entries"] if e["food_name"] == food_name)


def _group_id(client, name):
    ids = {e["group_id"] for e in _day(client)["entries"] if e["group_name"] == name}
    assert len(ids) == 1, f"{name}: {ids}"
    return ids.pop()


@given(parsers.parse('I correct the food "{name}" to {kcal:g} kcal per 100 g'))
def correct_food_kcal(client, name, kcal):
    resp = client.patch(f"/foods/{_food_id(client, name)}", json={"kcal_100g": kcal})
    assert resp.status_code == 200, resp.text


@given(parsers.parse('I correct "{food_name}" in the diary to {grams:g} g'))
def correct_entry_grams(client, food_name, grams):
    resp = client.patch(f"/food-log/{_entry(client, food_name)['id']}", json={"grams": grams})
    assert resp.status_code == 200, resp.text


@when(parsers.parse('I change "{name}" in the diary to {servings:g} servings'))
def change_group_servings(client, name, servings):
    resp = client.patch(f"/food-log/groups/{_group_id(client, name)}", json={"servings": servings})
    assert resp.status_code == 200, resp.text


@when(parsers.parse('I move "{food_name}" in the diary to {slot:w}'))
def move_entry(client, food_name, slot):
    resp = client.patch(f"/food-log/{_entry(client, food_name)['id']}", json={"meal_slot": slot})
    assert resp.status_code == 200, resp.text


@when(parsers.parse('I rename the dish "{name}" to "{new_name}"'))
def rename_dish(client, name, new_name):
    resp = client.patch(f"/dishes/{_dish(client, name)['id']}", json={"name": new_name})
    assert resp.status_code == 200, resp.text


def _delete_group(client, name):
    entries = [e for e in _day(client)["entries"] if e["group_name"] == name]
    resp = client.delete(f"/food-log/groups/{_group_id(client, name)}")
    assert resp.status_code == 204, resp.text
    return entries


@when(parsers.parse('I delete "{name}" from the diary'))
def delete_from_diary(client, name):
    if any(e["group_name"] == name for e in _day(client)["entries"]):
        _delete_group(client, name)
        return
    resp = client.delete(f"/food-log/{_entry(client, name)['id']}")
    assert resp.status_code == 204, resp.text


@when(parsers.parse('I delete "{name}" from the diary and undo it'))
def delete_and_undo(client, name):
    entries = _delete_group(client, name)
    first = entries[0]
    resp = client.post(
        "/food-log/groups",
        json={
            "name": first["group_name"],
            "servings": first["group_servings"],
            "dish_id": first["dish_id"],
            "meal_slot": first["meal_slot"],
            "logged_at": first["logged_at"],
            "entries": [
                {
                    "food_id": e["food_id"],
                    "grams": e["grams"],
                    "measure": e["measure"],
                    "measure_count": e["measure_count"],
                    "measure_size": e["measure_size"],
                    "estimated": e["quantity_estimated"] is True,
                }
                for e in entries
            ],
        },
    )
    assert resp.status_code == 201, resp.text


@then(parsers.parse('every entry at {slot:w} is the dish "{name}" with {servings:g} serving'))
@then(parsers.parse('every entry at {slot:w} is the dish "{name}" with {servings:g} servings'))
def then_group(client, slot, name, servings):
    entries = [e for e in _day(client)["entries"] if e["meal_slot"] == slot]
    assert entries
    assert {e["group_name"] for e in entries} == {name}
    assert {e["group_servings"] for e in entries} == {servings}
    assert len({e["group_id"] for e in entries}) == 1
    assert entries[0]["group_id"]


@then(parsers.parse('"{food_name}" weighs {grams:g} g in the diary'))
def then_entry_weighs(client, food_name, grams):
    assert _entry(client, food_name)["grams"] == grams


@then(parsers.parse('"{food_name}" is not in any dish in the diary'))
def then_not_grouped(client, food_name):
    entry = _entry(client, food_name)
    assert entry["group_id"] is None
    assert entry["group_name"] is None
    assert entry["group_servings"] is None


_renamed = {}


@when(parsers.parse('I rename "{name}" in the diary to "{new_name}"'))
def rename_group(client, name, new_name):
    resp = client.patch(f"/food-log/groups/{_group_id(client, name)}", json={"name": new_name})
    _renamed["status"] = resp.status_code
    if new_name.strip():
        assert resp.status_code == 200, resp.text


@then("the rename is refused")
def rename_refused():
    assert _renamed["status"] == 422


@then(parsers.parse('the dish "{name}" is still called "{same}"'))
def dish_still_called(client, name, same):
    assert _dish(client, name)["name"] == same
