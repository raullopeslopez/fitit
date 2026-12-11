"""Contrato común para los productores y consumidores de projection/1 (#460)."""
import json
from pathlib import Path

from app.energy_projection_contract import Projection

FIXTURES = Path(__file__).parents[1] / "fixtures" / "energy_projection_v1.json"


def test_public_examples_match_the_wire_contract():
    cases = json.loads(FIXTURES.read_text())
    opened = Projection.model_validate(cases["open"]["projection"])
    preview = Projection.model_validate(cases["preview"]["projection"])
    assert opened.method == preview.method == "projection/1"
    assert opened.activity.steps == 4844
    assert opened.basal.weight_kg == 99.9
    assert opened.accumulated_kcal is None
    assert opened.projected_expenditure_kcal == (2230, 2350)
    assert opened.projected_balance_kcal == (-1170, -1050)
    assert preview.intake_kcal == 1183 + 973
    assert preview.projected_expenditure_kcal == (2280, 2490)
    assert preview.projected_balance_kcal == (-340, -120)
    assert cases["open"]["energy_v2"]["balance_kcal"] is None
    assert cases["open"]["energy_v2"]["target_remaining_kcal"] == 2569 - 1183


def test_distinct_coverage_and_historical_weight_fixtures():
    cases = json.loads(FIXTURES.read_text())
    assert cases["zero_steps"]["steps"] == 0
    assert cases["missing_steps"]["steps"] is None
    assert cases["closed"]["food_closed_for_balance"] is True
    assert cases["weight_history"]["future_kg"] != cases["weight_history"]["expected_kg"]
    assert {row["in_step_count"] for row in cases["treadmill"]} == {True, False, None}
