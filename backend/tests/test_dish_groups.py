"""El plato en el diario (#503): lo que los escenarios no pueden escribir.

Las tomas de antes del cambio no tienen grupo, y la API ya no sabe escribir una
así; y el grupo de otro usuario no existe para ti, como todo lo demás (404).
"""

import asyncio

import pytest
from sqlalchemy import update

from app.models import LogEntry


def _register(client, username: str) -> dict:
    resp = client.post("/auth/register", json={"username": username, "password": "s3cretpass"})
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _lentejas(client, headers, name="Lentejas simples"):
    food = client.post("/foods", json={"name": "Lenteja cocida", "kcal_100g": 116}, headers=headers)
    assert food.status_code == 201, food.text
    dish = client.post(
        "/dishes",
        json={"name": name, "servings": 4, "ingredients": [{"food_id": food.json()["id"], "grams": 400}]},
        headers=headers,
    ).json()
    logged = client.post(
        f"/dishes/{dish['id']}/log", json={"servings": 1, "meal_slot": "comida"}, headers=headers
    )
    assert logged.status_code == 201, logged.text
    return dish, logged.json()


@pytest.fixture()
def alice_and_bob(unauthed_client):
    return unauthed_client, _register(unauthed_client, "alice"), _register(unauthed_client, "bob")


def test_bob_cannot_rescale_or_delete_alices_dish(alice_and_bob):
    client, alice, bob = alice_and_bob
    _, (entry,) = _lentejas(client, alice)
    url = f"/food-log/groups/{entry['group_id']}"
    assert client.patch(url, json={"servings": 2}, headers=bob).status_code == 404
    assert client.delete(url, headers=bob).status_code == 404
    assert len(client.get("/food-log", headers=alice).json()["entries"]) == 1


def test_bob_cannot_restore_into_alices_dish(alice_and_bob):
    client, alice, bob = alice_and_bob
    dish, _ = _lentejas(client, alice)
    food = client.post("/foods", json={"name": "Arroz", "kcal_100g": 130}, headers=bob).json()
    resp = client.post(
        "/food-log/groups",
        json={"name": "Arroz", "dish_id": dish["id"], "meal_slot": "comida",
              "entries": [{"food_id": food["id"], "grams": 100}]},
        headers=bob,
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()[0]["dish_id"] is None


def test_a_dish_logged_before_groups_reads_with_its_name_of_today(unauthed_stack):
    client, sessionmaker = unauthed_stack
    alice = _register(client, "alice")
    dish, (entry,) = _lentejas(client, alice)

    async def _sin_grupo():
        async with sessionmaker() as session:
            await session.execute(
                update(LogEntry).values(group_id=None, group_name=None, group_servings=None)
            )
            await session.commit()

    asyncio.run(_sin_grupo())
    client.patch(f"/dishes/{dish['id']}", json={"name": "Lentejas del lunes"}, headers=alice)

    (read,) = client.get("/food-log", headers=alice).json()["entries"]
    assert read["group_id"] is None
    assert read["group_name"] == "Lentejas del lunes"
    assert read["group_servings"] is None
