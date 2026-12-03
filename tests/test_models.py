"""Rate GLM tests on simulated cells with a known true rate ratio (no database needed)."""

import numpy as np
import pandas as pd
import pytest

from heli import models


def _toy_cells(seed: int = 0, overdispersed: bool = False) -> pd.DataFrame:
    """10 missions x 2 engines x 16 years. True rates: reference mission 1 per 100k hours,
    PERSONAL 10x, every other mission 3x; piston 2x; no trend."""
    rng = np.random.default_rng(seed)
    missions = [models.MISSION_REF, "PERSONAL", *[f"M{i}" for i in range(8)]]
    rows = []
    for m in missions:
        for e in ("PISTON", "TURBINE"):
            for y in range(2008, 2024):
                hours = rng.uniform(5e4, 5e5)
                rate = 1e-5 * {models.MISSION_REF: 1, "PERSONAL": 10}.get(m, 3)
                rate *= 2 if e == "PISTON" else 1
                mu = rate * hours
                if overdispersed:  # Gamma-Poisson mixture = negative binomial, alpha = 0.3
                    mu *= rng.gamma(1 / 0.3, 0.3)
                rows.append(
                    {
                        "mission_key": m,
                        "engine_type_key": e,
                        "year_centred_2016": y - 2016,
                        "hours": hours,
                        "accidents": rng.poisson(mu),
                    }
                )
    return pd.DataFrame(rows)


def test_poisson_recovers_true_rate_ratios():
    fits = models.fit_rate_models(_toy_cells())
    rr = models.rate_ratio_table(fits["poisson_full"].result, "poisson").set_index("level")
    assert rr.at["PERSONAL", "rate_ratio"] == pytest.approx(10, rel=0.15)
    assert rr.at["PISTON", "rate_ratio"] == pytest.approx(2, rel=0.1)
    assert rr.at["PERSONAL", "rr_lower"] < 10 < rr.at["PERSONAL", "rr_upper"]


def test_offset_makes_hours_scale_irrelevant():
    # Doubling every cell's hours halves every rate but must not change any rate ratio
    cells = _toy_cells()
    a = models.rate_ratio_table(models.fit_rate_models(cells)["poisson_full"].result, "p")
    cells2 = cells.assign(hours=cells["hours"] * 2)
    b = models.rate_ratio_table(models.fit_rate_models(cells2)["poisson_full"].result, "p")
    assert np.allclose(a["rate_ratio"], b["rate_ratio"])


def test_poisson_data_shows_no_overdispersion():
    fits = models.fit_rate_models(_toy_cells(seed=1))
    assert models.pearson_dispersion(fits["poisson_full"].result) == pytest.approx(1, abs=0.3)


def test_overdispersed_data_favours_negative_binomial():
    fits = models.fit_rate_models(_toy_cells(seed=2, overdispersed=True))
    assert models.pearson_dispersion(fits["poisson_full"].result) > 1.5
    _, p = models.lr_test_overdispersion(fits["nb_full"], fits["poisson_full"])
    assert p < 0.01
    assert fits["nb_full"].aic < fits["poisson_full"].aic


def test_lr_test_detects_mission_effect():
    fits = models.fit_rate_models(_toy_cells())
    stat, df, p = models.lr_test(fits["poisson_full"], fits["poisson_no_mission"])
    assert df == 9
    assert p < 1e-6
