"""Intervals, kappa and pass^k, against hand sums and scikit-learn."""
import numpy as np
import pytest

from p19_evals.stats import by_scenario, kappa, pass_all, wilson


def test_wilson_known_values():
    assert wilson(17, 20) == pytest.approx((0.640, 0.948), abs=0.001)
    assert wilson(0, 0) == (0.0, 1.0)
    assert wilson(20, 20)[1] == pytest.approx(1.0) and wilson(20, 20)[0] < 0.85


def test_kappa_by_hand():
    # 20 calls: both yes 12, only a 2, only b 2, both no 4. Same 0.80, luck 0.7*0.7 + 0.3*0.3 = 0.58
    a = [True] * 12 + [True] * 2 + [False] * 2 + [False] * 4
    b = [True] * 12 + [False] * 2 + [True] * 2 + [False] * 4
    assert kappa(a, b) == pytest.approx((0.80 - 0.58) / 0.42)


def test_kappa_matches_sklearn():
    metrics = pytest.importorskip("sklearn.metrics")
    random = np.random.default_rng(19)
    for _ in range(50):
        a, b = (random.random(20) < 0.7).tolist(), (random.random(20) < 0.6).tolist()
        assert kappa(a, b) == pytest.approx(metrics.cohen_kappa_score(a, b))


def test_a_judge_that_always_passes_has_no_kappa_worth():
    assert kappa([True] * 20, [True] * 20) is None
    assert kappa([True] * 17 + [False] * 3, [True] * 20) == pytest.approx(0.0)


def test_kappa_needs_the_same_calls():
    with pytest.raises(ValueError):
        kappa([True], [True, False])


def test_pass_all_counts_scenarios_not_calls():
    tries = [("a", True), ("a", True), ("b", True), ("b", False), ("c", True)]
    assert pass_all(tries) == (1, 2)


def test_scenario_interval_is_wider_when_tries_move_together():
    together = [(f"s{i}", i % 5 > 0) for i in range(50) for _ in range(2)]
    apart = [(f"s{i}", i % 5 > 0) for i in range(100)]
    width = lambda r: r[1] - r[0]
    assert width(by_scenario(together)) > width(by_scenario(apart))
    assert by_scenario(together) == by_scenario(together)
