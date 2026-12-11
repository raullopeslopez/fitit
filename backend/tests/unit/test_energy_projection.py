"""Composición de projection/1 con entradas del contrato, sin DB."""

import json
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.energy_projection import project_day
from app.energy_projection_contract import DayWindow, Projection, ScenarioIntake

CASES = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "energy_projection_v1.json").read_text()
)


@pytest.fixture
def inputs():
    reference = Projection.model_validate(CASES["open"]["projection"])
    return {
        "window": reference.window,
        "basal": reference.basal,
        "activity": reference.activity,
        "intake": ScenarioIntake(
            registered_kcal=reference.intake_kcal, has_entries=True, unknown_kcal=0,
            kind="registered", extra_kcal=0,
        ),
        "closed_expenditure_kcal": None,
        "closure_reasons": [],
    }


def test_registered_and_dinner_match_the_public_scenarios(inputs):
    assert project_day(**inputs).model_dump(mode="json") == CASES["open"]["projection"]

    dinner = CASES["preview"]
    inputs["intake"] = inputs["intake"].model_copy(
        update={"kind": "preview", "extra_kcal": dinner["extra_kcal"]}
    )
    assert project_day(**inputs).model_dump(mode="json") == dinner["projection"]


def test_more_activity_raises_both_expenditure_bounds_at_same_bmr(inputs):
    baseline = project_day(**inputs)
    example = CASES["zero_steps"]
    inputs["activity"] = inputs["activity"].model_copy(
        update={"steps": example["steps"], "net_kcal": tuple(example["net_kcal"]), "steps_kcal": 0}
    )
    zero = project_day(**inputs)
    assert zero.basal == baseline.basal
    assert zero.projected_expenditure_kcal == tuple(example["projected_expenditure_kcal"])
    assert baseline.projected_expenditure_kcal == (2230, 2350)
    assert zero.projected_balance_kcal == (-920, -810)
    assert baseline.projected_balance_kcal == (-1170, -1050)


@pytest.mark.parametrize("gaps, steps, net_kcal", [
    (CASES["missing_steps"]["gaps"], None, None),
    (["steps_missing", "day_not_finished"], None, (75, 110)),
    (["session_without_duration", "day_not_finished"], 4844, (242, 242)),
])
def test_blocking_activity_gap_preserves_known_components(inputs, gaps, steps, net_kcal):
    inputs["activity"] = inputs["activity"].model_copy(update={
        "gaps": gaps, "steps": steps, "steps_kcal": None if steps is None else 242,
        "net_kcal": net_kcal,
    })
    result = project_day(**inputs)
    assert result.activity == inputs["activity"]
    assert result.basal == inputs["basal"]
    assert result.tef_kcal == (60, 180)
    assert result.projected_expenditure_kcal is None
    assert result.projected_balance_kcal is None
    assert set(gaps) <= set(result.reasons)


def test_missing_basal_and_activity_report_both_without_duplicates(inputs):
    inputs["basal"] = inputs["basal"].model_copy(update={
        "kcal_per_24h": None, "rest_to_cut_kcal": None, "rest_full_day_kcal": None,
        "weight_kg": None, "reasons": ["weight_missing", "height_missing"],
    })
    inputs["activity"] = inputs["activity"].model_copy(update={
        "steps_kcal": None, "net_kcal": None, "coverage": "none", "gaps": ["weight_missing"],
    })
    result = project_day(**inputs)
    assert result.projected_expenditure_kcal is None
    assert result.projected_balance_kcal is None
    assert result.reasons == ["weight_missing", "height_missing"]


@pytest.mark.parametrize("registered, entries, unknown, kind, extra, expected, reasons", [
    (0, False, 0, "registered", 0, None, ["no_entries"]),
    (None, False, 0, "preview", 973, 973, ["no_entries"]),
    (None, False, 0, "preview", 0, 0, ["no_entries"]),
    (0, True, 0, "registered", 0, 0, []),
    (None, True, 1, "registered", 0, None, ["intake_has_unknown_kcal"]),
    (1183, True, 1, "preview", 973, None, ["intake_has_unknown_kcal"]),
    (1183, True, 0, "preview", None, None, ["preview_kcal_unknown"]),
    (None, False, 0, "preview", None, None, ["no_entries", "preview_kcal_unknown"]),
])
def test_intake_known_only_when_all_kcal_for_the_scenario_are_known(
    inputs, registered, entries, unknown, kind, extra, expected, reasons
):
    inputs["intake"] = ScenarioIntake(
        registered_kcal=registered, has_entries=entries, unknown_kcal=unknown,
        kind=kind, extra_kcal=extra,
    )
    result = project_day(**inputs)
    assert result.intake_kcal == expected
    assert result.reasons == reasons
    assert all((part is None) == (expected is None) for part in (
        result.tef_kcal, result.projected_expenditure_kcal, result.projected_balance_kcal,
    ))


@pytest.mark.parametrize("seconds_to_close", [1, 0, -1])
def test_accumulated_expenditure_switches_at_food_cutoff_and_excludes_preview(inputs, seconds_to_close):
    closed = CASES["closed"]
    end = datetime.fromisoformat(closed["as_of"]).astimezone(UTC)
    inputs["window"] = inputs["window"].model_copy(
        update={"as_of": end - timedelta(seconds=seconds_to_close)}
    )
    inputs["activity"] = inputs["activity"].model_copy(update={"coverage": "complete", "gaps": []})
    inputs["intake"] = inputs["intake"].model_copy(update={"kind": "preview", "extra_kcal": 973})
    inputs["closed_expenditure_kcal"] = tuple(closed["closed_expenditure_kcal"])

    result = project_day(**inputs)
    if seconds_to_close > 0:
        assert result.day_status == "open"
        assert result.accumulated_kcal is None
        assert result.accumulated_reasons == ["intraday_coverage_unknown"]
    else:
        assert result.day_status == "closed"
        assert result.accumulated_kcal == tuple(closed["accumulated_kcal"])
        assert result.accumulated_reasons == []


def test_closed_without_legacy_expenditure_keeps_its_causes(inputs):
    window = inputs["window"]
    inputs["window"] = window.model_copy(update={"as_of": window.food_end})
    inputs["closure_reasons"] = ["day_incomplete"]
    result = project_day(**inputs)
    assert result.day_status == "closed"
    assert result.accumulated_kcal is None
    assert result.accumulated_reasons == ["day_incomplete"]
    assert "day_incomplete" not in result.reasons


@pytest.mark.parametrize("case, expected", list(zip(CASES["dst"], [(2150, 2270), (2310, 2430)])))
def test_projection_uses_full_civil_rest_from_basal_on_dst_days(inputs, case, expected):
    day = date.fromisoformat(case["day"])
    madrid = ZoneInfo("Europe/Madrid")
    start = datetime.combine(day, time.min, madrid)
    end = datetime.combine(day + timedelta(days=1), time.min, madrid)
    inputs["window"] = DayWindow(
        day=day, as_of=end + timedelta(hours=3), civil_start=start, civil_end=end,
        food_start=start.replace(hour=4), food_end=end.replace(hour=4),
    )
    basal = inputs["basal"]
    rest = basal.kcal_per_24h * case["civil_hours"] / 24
    inputs["basal"] = basal.model_copy(update={"rest_to_cut_kcal": rest, "rest_full_day_kcal": rest})
    result = project_day(**inputs)
    assert result.day_status == "open"
    assert result.accumulated_kcal is None
    assert result.projected_expenditure_kcal == expected


def test_balance_inverts_interval_and_rounds_once_independently_of_display(inputs):
    inputs["basal"] = inputs["basal"].model_copy(update={"rest_full_day_kcal": 1929.4})
    inputs["activity"] = inputs["activity"].model_copy(update={"net_kcal": (241, 249)})
    inputs["intake"] = inputs["intake"].model_copy(update={"registered_kcal": 1183.6})
    result = project_day(**inputs)
    assert result.intake_kcal == 1184
    assert result.projected_expenditure_kcal == (2230, 2360)
    assert result.projected_balance_kcal == (-1170, -1050)
