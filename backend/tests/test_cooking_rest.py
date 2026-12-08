"""Cocina por REST (#414): `POST /food-log` con mililitros, reparto y crudo/cocinado,
por las mismas funciones que el MCP (`app/cooking.py`, `app/nutrition.py`). La
calibración del pulverizador es una medida tuya (`POST /foods/{id}/portions`).

El aceite es el sintético de #415 (`tests/sinteticos.py`): 0,91 g/ml.
"""

ACEITE = {
    "name": "Aceite de oliva virgen extra",
    "kcal_100g": 900,
    "protein_100g": 0,
    "fat_100g": 100,
    "carbs_100g": 0,
}


def _food(client, body):
    resp = client.post("/foods", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _log(client, **body):
    return client.post("/food-log", json=body)


def test_ten_ml_of_oil_are_logged_as_9_1_g_with_the_volume(client):
    oil = _food(client, ACEITE)
    resp = _log(client, food_id=oil["id"], ml=10)
    assert resp.status_code == 201, resp.text
    entry = resp.json()
    assert (entry["grams"], entry["volume_ml"], entry["kcal"]) == (9.1, 10, 81.9)
    assert (entry["quantity_source"], entry["quantity_estimated"]) == ("declared", False)


def test_millilitres_of_a_food_with_no_density_are_refused(client):
    milk = _food(client, {"name": "Leche entera", "kcal_100g": 64})
    resp = _log(client, food_id=milk["id"], ml=200)
    assert resp.status_code == 422
    assert "density" in resp.json()["detail"]


def test_oil_for_two_servings_logs_half(client):
    oil = _food(client, ACEITE)
    resp = _log(client, food_id=oil["id"], ml=10, split_servings=2)
    assert resp.status_code == 201, resp.text
    assert (resp.json()["grams"], resp.json()["volume_ml"]) == (4.55, 5)


def test_six_pulsaciones_with_my_calibration_are_1_5_g(client):
    oil = _food(client, ACEITE)
    resp = client.post(f"/foods/{oil['id']}/portions", json={"label": "pulsación", "grams": 0.25})
    assert resp.status_code == 201, resp.text
    resp = _log(client, food_id=oil["id"], portion_id=resp.json()["id"], quantity=6)
    assert resp.status_code == 201, resp.text
    assert (resp.json()["grams"], resp.json()["quantity_estimated"]) == (1.5, False)


def test_cooked_grams_of_a_raw_profile_are_refused(client):
    chicken = _food(client, {"name": "Pollo, pechuga, cruda", "kcal_100g": 112})
    resp = _log(client, food_id=chicken["id"], grams=150, weight_basis="cooked")
    assert resp.status_code == 422
    assert "cooking factors" in resp.json()["detail"]


def test_how_it_was_weighed_is_kept_on_the_entry(client):
    chicken = _food(client, {"name": "Pechuga de pollo troceada", "kcal_100g": 110})
    resp = _log(client, food_id=chicken["id"], grams=150, weight_basis="cooked")
    assert resp.status_code == 201, resp.text
    assert resp.json()["weight_basis"] == "cooked"
    day = client.get("/food-log", params={"date": resp.json()["log_date"]}).json()
    (entry,) = [e for e in day["entries"] if e["id"] == resp.json()["id"]]
    assert (entry["weight_basis"], entry["volume_ml"]) == ("cooked", None)


def test_ml_goes_alone(client):
    oil = _food(client, ACEITE)
    assert _log(client, food_id=oil["id"], ml=10, grams=9).status_code == 422


def test_reweighing_in_grams_forgets_the_millilitres(client):
    # Como «2 cdas»: repesada en gramos, lo que hiciste ahora es pesar.
    oil = _food(client, ACEITE)
    entry = _log(client, food_id=oil["id"], ml=10).json()
    resp = client.patch(f"/food-log/{entry['id']}", json={"grams": 12})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["grams"], resp.json()["volume_ml"]) == (12, None)
