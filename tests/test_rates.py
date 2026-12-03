"""Rate and exact Poisson CI tests against hand-checked values."""

import numpy as np
import pytest

from heli import rates


@pytest.mark.parametrize(
    ("n", "lower", "upper"),
    [
        # Published exact Poisson 95% limits (e.g. Ulm 1990 / standard tables)
        (0, 0.0, 3.689),
        (1, 0.0253, 5.572),
        (5, 1.6235, 11.668),
        (10, 4.7954, 18.390),
        (24, 15.377, 35.710),
    ],
)
def test_garwood_matches_published_limits(n, lower, upper):
    lo, hi = rates.garwood_ci(n)
    assert lo == pytest.approx(lower, abs=1e-3)
    assert hi == pytest.approx(upper, abs=1e-3)


def test_rate_on_toy_data():
    # 12 accidents in 300,000 hours = 4.0 per 100k
    r, lo, hi = rates.rate_with_ci(12, 300_000)
    assert r == pytest.approx(4.0)
    assert lo < r < hi


def test_vectorised():
    r, lo, hi = rates.rate_with_ci([0, 10], [1e5, 2e5])
    assert np.allclose(r, [0.0, 5.0])
    assert lo[0] == 0.0


def test_monte_carlo_is_reproducible_with_fixed_seed():
    a = rates.mc_rate_interval(50, 1e6, 5e4, seed=123)
    b = rates.mc_rate_interval(50, 1e6, 5e4, seed=123)
    assert a == b


def test_monte_carlo_without_survey_error_equals_garwood():
    # SE = 0 -> only the count varies, so the simulation must reproduce the exact interval
    lo_mc, hi_mc = rates.mc_rate_interval(24, 500_000, 0.0, n_draws=200_000, seed=1)
    _, lo, hi = rates.rate_with_ci(24, 500_000)
    assert lo_mc == pytest.approx(lo, rel=0.01)
    assert hi_mc == pytest.approx(hi, rel=0.01)


def test_monte_carlo_widens_with_survey_error():
    _, lo, hi = rates.rate_with_ci(100, 1e6)
    lo_mc, hi_mc = rates.mc_rate_interval(100, 1e6, 1.5e5, seed=7)  # 15% SE
    assert lo_mc < lo and hi_mc > hi


def test_truncated_hours_are_positive():
    rng = np.random.default_rng(0)
    h = rates.draw_hours(1_000.0, 2_000.0, 5_000, rng)  # SE larger than the estimate
    assert (h > 0).all()
