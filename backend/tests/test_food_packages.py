"""Formatos comerciales por REST (#413): `FoodOut` los cuenta, y se escriben por
las puertas de siempre (`POST`/`PATCH /foods`). Datos sintéticos.
"""

GARBANZOS_360 = {
    "name": "Garbanzos cocidos",
    "brand": "Súper Ficticio",
    "kcal_100g": 120,
    "protein_100g": 7,
    "fat_100g": 2,
    "carbs_100g": 16,
    "fiber_100g": None,
    "package_grams": 360,
}


def test_food_out_returns_the_package_grams_it_stores(client):
    """El hueco de #403: `package_grams` se guardaba y no volvía."""
    made = client.post("/foods", json=GARBANZOS_360).json()
    assert made["package_grams"] == 360
    assert client.get(f"/foods/{made['id']}").json()["package_grams"] == 360


def test_package_grams_alone_reads_as_one_net_format_of_unknown_source(client):
    made = client.post("/foods", json=GARBANZOS_360).json()
    (fmt,) = made["packages"]
    assert fmt["net_quantity"] == 360
    assert fmt["net_unit"] == "g"
    assert fmt["drained_grams"] is None
    assert fmt["source"] is None
    assert fmt["confirmed"] is None
    assert made["package_basis"] is None


def test_a_scanned_package_says_it_came_from_open_food_facts(client):
    made = client.post("/foods", json={**GARBANZOS_360, "source_kind": "off"}).json()
    assert made["packages"][0]["source"] == "off"


def test_formats_with_drained_weight_units_and_volume_round_trip(client):
    body = {
        **GARBANZOS_360,
        "package_grams": None,
        "package_basis": "drained",
        "packages": [
            {"label": "bote", "net_quantity": 400, "net_unit": "g", "drained_grams": 240,
             "source": "label", "confirmed": True},
            {"label": "pack", "net_quantity": 1200, "net_unit": "g", "drained_grams": 720,
             "units": 3, "source": "supermarket"},
        ],
    }
    made = client.post("/foods", json=body).json()
    assert made["package_basis"] == "drained"
    assert [(p["label"], p["drained_grams"], p["units"]) for p in made["packages"]] == [
        ("bote", 240, None),
        ("pack", 720, 3),
    ]
    assert all(p["id"] for p in made["packages"])
    # La lista de la compra sigue contando en envases: el primero en gramos.
    assert made["package_grams"] == 400


def test_a_volume_format_is_kept_in_millilitres(client):
    made = client.post(
        "/foods",
        json={"name": "Refresco", "kcal_100g": 40,
              "packages": [{"label": "lata", "net_quantity": 330, "net_unit": "ml"}]},
    ).json()
    assert made["packages"][0]["net_unit"] == "ml"
    # Un volumen no es gramos: la compra no lo cuenta como tal.
    assert made["package_grams"] is None


def test_a_net_quantity_needs_its_unit(client):
    resp = client.post(
        "/foods", json={"name": "Refresco", "packages": [{"net_quantity": 330}]}
    )
    assert resp.status_code == 422


def test_a_drained_weight_above_the_net_weight_is_refused(client):
    resp = client.post(
        "/foods",
        json={"name": "Garbanzos",
              "packages": [{"net_quantity": 240, "net_unit": "g", "drained_grams": 400}]},
    )
    assert resp.status_code == 422


def test_an_empty_format_is_refused(client):
    resp = client.post("/foods", json={"name": "Garbanzos", "packages": [{"label": "bote"}]})
    assert resp.status_code == 422


def test_a_source_outside_the_vocabulary_is_refused(client):
    resp = client.post(
        "/foods",
        json={"name": "Garbanzos",
              "packages": [{"net_quantity": 360, "net_unit": "g", "source": "fatsecret"}]},
    )
    assert resp.status_code == 422


def test_correcting_the_formats_replaces_them_and_the_basis(client):
    made = client.post("/foods", json=GARBANZOS_360).json()
    fixed = client.patch(
        f"/foods/{made['id']}",
        json={"package_basis": "net",
              "packages": [{"net_quantity": 570, "net_unit": "g", "drained_grams": 350,
                            "source": "label", "confirmed": True}]},
    ).json()
    assert fixed["package_basis"] == "net"
    assert [(p["net_quantity"], p["drained_grams"]) for p in fixed["packages"]] == [(570, 350)]
    assert fixed["package_grams"] == 570


def test_correcting_without_formats_leaves_them_alone(client):
    made = client.post(
        "/foods",
        json={**GARBANZOS_360, "packages": [{"net_quantity": 360, "net_unit": "g", "source": "label"}]},
    ).json()
    fixed = client.patch(f"/foods/{made['id']}", json={"name": "Garbanzos"}).json()
    assert [p["source"] for p in fixed["packages"]] == ["label"]
    assert fixed["package_grams"] == 360


def test_removing_every_format_forgets_the_package(client):
    made = client.post("/foods", json=GARBANZOS_360).json()
    fixed = client.patch(f"/foods/{made['id']}", json={"packages": []}).json()
    assert fixed["packages"] == []
    assert fixed["package_grams"] is None


def test_the_search_returns_the_formats(client):
    client.post("/foods", json=GARBANZOS_360)
    (found,) = client.get("/foods", params={"q": "garbanzos cocidos"}).json()
    assert found["package_grams"] == 360
    assert found["packages"][0]["net_quantity"] == 360


# --- #417: peso declarado de una unidad y referencia ---------------------------------


def test_a_declared_unit_weight_and_its_reference_round_trip(client):
    made = client.post(
        "/foods",
        json={**GARBANZOS_360, "packages": [
            {"net_quantity": 360, "net_unit": "g", "units": 12, "unit_grams": 28,
             "source": "label", "reference": "etiqueta de la bolsa"}
        ]},
    ).json()
    (fmt,) = made["packages"]
    assert (fmt["unit_grams"], fmt["reference"]) == (28, "etiqueta de la bolsa")
    # El medio se calcula y se dice aparte: no es el declarado.
    assert fmt["avg_unit_grams"] == 30


def test_units_that_do_not_fit_in_the_package_are_refused(client):
    resp = client.post(
        "/foods",
        json={**GARBANZOS_360, "packages": [
            {"net_quantity": 360, "net_unit": "g", "units": 12, "unit_grams": 40}
        ]},
    )
    assert resp.status_code == 422


def test_a_format_only_patch_does_not_review_the_food_nor_change_its_figures(client):
    made = client.post("/foods", json=GARBANZOS_360).json()
    fixed = client.patch(
        f"/foods/{made['id']}",
        json={"packages": [{"net_quantity": 360, "net_unit": "g", "units": 12,
                            "source": "label"}]},
    ).json()
    for key in ("kcal_100g", "protein_100g", "fat_100g", "carbs_100g", "source_kind"):
        assert fixed[key] == made[key], key
    assert fixed["recomputed"] is None
    history = client.get(f"/foods/{made['id']}/changes").json()
    (before, after) = history[-1]["changes"]["packages"]
    assert after[0]["units"] == 12
