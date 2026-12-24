"""El ranking de candidatos, sin base de datos (#422)."""

import random
from datetime import date, timedelta

import pytest

from app import discovery_ranking as r

TODAY = date(2026, 12, 15)
GOALS = r.Goals(per_100g={"protein": (5.0, None)})


def _c(
    food_id,
    protein,
    *,
    times=0,
    last=None,
    novelty="new_to_you",
    group=None,
    availability="unknown",
):
    return r.Scored(
        food_id=food_id,
        group=group or f"g{food_id}",
        per_100g={"kcal": 100.0, "protein": protein, "fat": 1.0, "carbs": 5.0, "fiber": 1.0},
        times_eaten=times,
        last_eaten=last,
        novelty=novelty,
        availability=availability,
    )


def _fixture():
    """Dos que comes (poco proteicos), uno que comiste hace tiempo y dos nuevos
    muy proteicos: cada modo debería poner arriba algo distinto."""
    week = TODAY - timedelta(days=5)
    return [
        _c(1, 6, times=6, last=week, novelty="known"),
        _c(2, 7, times=3, last=week, novelty="known"),
        _c(3, 15, novelty="not_recently"),
        _c(4, 25),
        _c(5, 22),
    ]


def _order(mode, candidates=None, goals=GOALS):
    return [
        c.food_id for c in r.rank(candidates or _fixture(), mode=mode, goals=goals, today=TODAY)
    ]


def test_modes_differ_on_the_same_candidates():
    habitual, hibrido, descubrimiento = (
        _order(m) for m in ("habitual", "hibrido", "descubrimiento")
    )
    assert habitual[0] == 1  # lo que más comes
    assert descubrimiento[:2] == [4, 5]  # lo nuevo que mejor encaja
    assert {1, 4} <= set(hibrido[:3])  # uno conocido y uno nuevo en los tres primeros
    assert len({tuple(habitual), tuple(hibrido), tuple(descubrimiento)}) == 3


def test_order_does_not_depend_on_input_order():
    expected = _order("hibrido")
    for seed in range(5):
        shuffled = _fixture()
        random.Random(seed).shuffle(shuffled)
        assert _order("hibrido", shuffled) == expected


def test_ties_break_by_food_id():
    assert _order("descubrimiento", [_c(9, 10), _c(3, 10), _c(5, 10)]) == [3, 5, 9]


def test_no_history_is_no_penalty():
    # Sin historial, el orden es el del encaje, igual en híbrido que en descubrimiento.
    fresh = [_c(1, 6), _c(2, 25), _c(3, 15)]
    assert _order("hibrido", fresh) == _order("descubrimiento", fresh) == [2, 3, 1]


def test_without_goals_fit_is_neutral():
    assert r.fit({"protein": 30.0}, r.Goals(per_100g={})) == r.fit(
        {"protein": 1.0}, r.Goals(per_100g={})
    )


def test_fit_does_not_saturate():
    assert (
        r.fit({"protein": 21.0}, GOALS)
        > r.fit({"protein": 11.0}, GOALS)
        > r.fit({"protein": 8.0}, GOALS)
    )


def test_recent_goes_down_not_out():
    yesterday = TODAY - timedelta(days=1)
    ranked = r.rank(
        [
            _c(1, 10, times=2, last=yesterday, novelty="known"),
            _c(2, 10, times=1, last=TODAY - timedelta(days=5), novelty="known"),
        ],
        mode="habitual",
        goals=GOALS,
        today=TODAY,
    )
    assert [c.food_id for c in ranked] == [2, 1]
    assert "eaten_recently" in ranked[1].reasons


def test_variety_spreads_families():
    same = [_c(i, 25 - i, group="lacteo") for i in range(1, 4)] + [_c(9, 20, group="carne")]
    assert _order("descubrimiento", same)[:2] == [1, 9]


def test_unknown_figures_lower_quality():
    full = _c(1, 21)
    sparse = _c(2, 21)
    sparse.per_100g.update(fat=None, carbs=None, fiber=None)
    assert _order("descubrimiento", [sparse, full]) == [1, 2]
    assert r.quality(sparse.per_100g, needs_review=False, kcal_estimated=False) < 1


def test_needs_review_lowers_quality():
    per = {"kcal": 1.0, "protein": 1.0}
    assert r.quality(per, needs_review=True, kcal_estimated=False) < r.quality(
        per, needs_review=False, kcal_estimated=False
    )


@pytest.mark.parametrize("mode", list(r.WEIGHTS))
def test_weights_sum_to_one(mode):
    assert sum(r.WEIGHTS[mode].values()) == pytest.approx(1.0)


def test_every_candidate_has_a_reason():
    assert all(c.reasons for c in r.rank(_fixture(), mode="hibrido", goals=GOALS, today=TODAY))


def test_version_is_stated():
    assert r.VERSION == "ranking/1"


def _slow(candidates, mode):
    """El orden definido tal cual: en cada plaza, la mejor de todas las que quedan."""
    pending = sorted(candidates, key=lambda c: (-c.score, c.food_id))
    chosen, groups, kinds = [], {}, set()
    while pending:

        def key(c):
            s = c.score - r.SAME_FAMILY_PENALTY * groups.get(c.group, 0)
            if mode == "hibrido" and kinds and (c.novelty == "known") not in kinds:
                s += r.MIX_BONUS
            return (-round(s, 6), c.food_id)

        best = min(pending, key=key)
        pending.remove(best)
        chosen.append(best)
        groups[best.group] = groups.get(best.group, 0) + 1
        kinds.add(best.novelty == "known")
    return r.mix_top(chosen, lambda c: c.novelty == "known") if mode == "hibrido" else chosen


def _random(rng, n):
    return [
        _c(
            i,
            rng.choice([0, 3, 5, 8, 8.5, 20]),
            times=(t := rng.choice([0, 0, 0, 1, 4])),
            last=TODAY - timedelta(days=rng.randrange(20)) if t else None,
            novelty="known" if t else rng.choice(["new_to_you", "not_recently"]),
            group=f"g{rng.randrange(max(1, n // rng.choice([1, 4, 20])))}",
        )
        for i in range(n)
    ]


@pytest.mark.parametrize("mode", ["habitual", "hibrido", "descubrimiento"])
def test_the_order_is_the_best_of_what_is_left_at_every_place(mode):
    rng = random.Random(426)
    for _ in range(150):
        candidates = _random(rng, rng.randrange(1, 45))
        got = r.rank(candidates, mode=mode, goals=GOALS, today=TODAY)
        assert [c.food_id for c in got] == [c.food_id for c in _slow(candidates, mode)]


def test_ranking_a_full_scan_does_not_look_at_every_pair():
    """300 candidatas eran ~45.000 comparaciones por pregunta (#426)."""

    class Counted(r.Scored):
        reads = 0

        def __getattribute__(self, name):
            if name == "score":
                Counted.reads += 1
            return super().__getattribute__(name)

    candidates = [Counted(**vars(c)) for c in _random(random.Random(1), 300)]
    Counted.reads = 0
    r.rank(candidates, mode="hibrido", goals=GOALS, today=TODAY)
    assert Counted.reads < 300 * 20
