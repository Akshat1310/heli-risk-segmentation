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
