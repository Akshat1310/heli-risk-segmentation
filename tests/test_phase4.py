"""Phase 4 tests: severity statistics, trend/power, credibility - on known values and
simulated data with a known answer - and (when the database is reachable) consistency of
the Phase 4 views with the mart."""

import numpy as np
import pandas as pd
import pytest

from heli import credibility as cred
from heli import severity as sv
from heli import trend as tr

# --------------------------------------------------------------------------- severity


@pytest.mark.parametrize(
    ("k", "n", "lower", "upper"),
    [
        # Clopper-Pearson limits from standard tables
        (0, 10, 0.0, 0.3085),
        (5, 10, 0.1871, 0.8129),
        (10, 10, 0.6915, 1.0),
    ],
)
def test_exact_prop_ci_known_values(k, n, lower, upper):
    lo, hi = sv.exact_prop_ci(k, n)
    assert lo == pytest.approx(lower, abs=1e-4)
    assert hi == pytest.approx(upper, abs=1e-4)


def _simulated_severity(seed: int = 7, n: int = 20_000) -> pd.DataFrame:
    """Logistic data with known effects: night OR 3, hours-in-type OR 0.8 per doubling."""
    rng = np.random.default_rng(seed)
    night = rng.integers(0, 2, n)
    hours = rng.lognormal(6, 1.2, n)
    log_h = np.log1p(hours)
    lin = -1.5 + np.log(3) * night + (np.log(0.8) / np.log(2)) * (log_h - log_h.mean())
    fatal = rng.binomial(1, 1 / (1 + np.exp(-lin)))
    return pd.DataFrame({"fatal": fatal, "night": night, "log_pic_in_type": log_h})


def test_logit_recovers_known_odds_ratios():
    df = _simulated_severity()
    fit = sv.fit_logit("sim", "fatal ~ night + log_pic_in_type", df)
    t = sv.odds_ratio_table(fit).set_index("factor")
    assert t.at["night", "odds_ratio"] == pytest.approx(3.0, rel=0.08)
    # log(1+h) vs log(h) differ slightly for small h, so allow a little more
    assert t.at["log_pic_in_type", "odds_ratio"] == pytest.approx(0.8, rel=0.05)
    assert t.at["log_pic_in_type", "level"] == "per doubling of hours"
    assert fit.epv == fit.events / 2


def test_prepare_missing_indicator():
    df = pd.DataFrame(
        {
            "log_pic_total": [1.0, np.nan, 3.0],
            "log_pic_in_type": [np.nan, 2.0, 4.0],
            "post_crash_fire": [True, False, None],
        }
    )
    out = sv.prepare(df)
    assert out["pic_total_missing"].tolist() == [0, 1, 0]
    assert out["log_pic_total_f"].tolist() == [1.0, 2.0, 3.0]  # filled with the known mean
    assert out["log_pic_in_type_f"].iloc[0] == 3.0
    assert out["post_crash_fire_i"].iloc[:2].tolist() == [1, 0]
    assert np.isnan(out["post_crash_fire_i"].iloc[2])


def test_adjusted_residuals_2x2_match_chi_square():
    # in a 2x2 table every adjusted residual squared equals the Pearson chi-square
    tab = pd.DataFrame([[30, 70], [50, 50]], index=["a", "b"], columns=["x", "y"])
    r = sv.chi_square_with_residuals(tab)
    assert (r["adj_resid"].to_numpy() ** 2) == pytest.approx(np.full((2, 2), r["chi2"]))
    assert r["min_expected"] == pytest.approx(40.0)


def test_hosmer_lemeshow_on_calibrated_model():
    fit = sv.fit_logit("sim", "fatal ~ night + log_pic_in_type", _simulated_severity())
    stat, df, p = sv.hosmer_lemeshow(sv.calibration_table(fit))
    assert df == 8
    assert p > 0.01  # the model is the true model, so it should look calibrated


# --------------------------------------------------------------------------- trend


def _years(rate_per_year: float, seed: int = 1, scale: float = 1.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    years = np.arange(2005, 2025)
    hours = np.full(len(years), 3e6) * scale
    t = years - 2016
    mu = 4e-5 * hours * rate_per_year**t
    return pd.DataFrame(
        {
            "year": years,
            "year_centred_2016": t,
            "post_2016": (years >= 2017).astype(int),
            "years_after_2016": np.maximum(t, 0),
            "hours": hours,
            "accidents": rng.poisson(mu),
        }
    )


def test_trend_recovers_known_rate_ratio():
    fit = tr.fit_trend(_years(0.95, scale=20), "accidents")
    row = fit["table"].iloc[0]
    assert row["rate_ratio"] == pytest.approx(0.95, abs=0.005)
    assert row["rr_lower"] < 0.95 < row["rr_upper"]


def test_quasi_poisson_only_when_overdispersed():
    d = _years(1.0)
    assert tr.fit_trend(d, "accidents")["chosen"] in {"Poisson", "quasi-Poisson"}
    d2 = d.copy()
    d2["accidents"] = d2["accidents"] * np.where(np.arange(len(d2)) % 2, 2, 0.3)  # noisy
    d2["accidents"] = d2["accidents"].round().astype(int)
    f2 = tr.fit_trend(d2, "accidents")
    assert f2["dispersion"] > 1 and f2["chosen"] == "quasi-Poisson"


def test_its_has_joint_test():
    f = tr.fit_trend(_years(1.0), "accidents", its=True)
    assert set(f["table"]["term"]) == set(tr.TERMS.values())
    assert 0 <= f["joint_test"][2] <= 1


def test_mde_shrinks_with_more_events():
    small = tr.mde(_years(1.0), "accidents").iloc[0]
    big = tr.mde(_years(1.0, scale=10), "accidents").iloc[0]
    assert big["mde_decrease_rr"] > small["mde_decrease_rr"]  # closer to 1 = finer
    # dispersion inflates the MDE by sqrt(dispersion)
    infl = tr.mde(_years(1.0), "accidents", dispersion=4.0).iloc[0]
    assert infl["se_log"] == pytest.approx(2 * small["se_log"])


def test_simulated_power_matches_analytic_mde():
    d = _years(1.0)
    rr = tr.mde(d, "accidents").iloc[0]["mde_decrease_rr"]
    power = tr.simulate_power(d, "accidents", rr, n_sims=600, seed=3)
    assert power == pytest.approx(0.80, abs=0.06)
    size = tr.simulate_power(d, "accidents", 1.0, n_sims=600, seed=4)
    assert size == pytest.approx(0.05, abs=0.03)


# --------------------------------------------------------------------------- credibility


def test_n_full_classical_standard():
    assert cred.n_full(0.90, 0.05) == pytest.approx(1082.2, abs=0.1)
    assert cred.n_full(0.90, 0.10) == pytest.approx(270.6, abs=0.1)


def test_credibility_z():
    nf = 1000.0
    assert cred.credibility_z(250, nf) == pytest.approx(0.5)
    assert cred.credibility_z(5000, nf) == 1.0
    assert cred.credibility_z(0, nf) == 0.0


def test_credibility_interval_reduces_to_garwood_when_fully_credible():
    from heli import rates

    lo, hi = cred.mc_credibility_interval(
        25, 1e6, 0.0, 500, 1e7, 0.0, z=1.0, n_draws=200_000, seed=11
    )
    _, g_lo, g_hi = rates.rate_with_ci(25, 1e6)
    assert lo == pytest.approx(float(g_lo), rel=0.02)
    assert hi == pytest.approx(float(g_hi), rel=0.02)


def test_credibility_interval_reproducible():
    args = (40, 2e6, 5e4, 900, 4e7, 4e5, 0.4, 10_000, 99)
    assert cred.mc_credibility_interval(*args) == cred.mc_credibility_interval(*args)


def test_freq_x_severity_point_and_seed():
    a = cred.mc_freq_x_severity(200, 40, 5e6, 1e5, 10_000, 5)
    assert a[0] == pytest.approx(40 / 5e6 * 1e5)
    assert a[1] < a[0] < a[2]
    assert a == cred.mc_freq_x_severity(200, 40, 5e6, 1e5, 10_000, 5)


# --------------------------------------------------------------------------- database


@pytest.fixture(scope="module")
def engine():
    try:
        from heli.db import get_engine

        eng = get_engine()
        with eng.connect() as c:
            c.exec_driver_sql("SELECT 1 FROM mart.v_trend_annual LIMIT 1")
        return eng
    except Exception as exc:  # no .env, server down, or pipeline not built yet
        pytest.skip(f"database not available: {exc}")


def test_severity_view_has_one_row_per_accident(engine):
    n = pd.read_sql(
        "SELECT (SELECT COUNT(*) FROM mart.v_severity_model) AS v, "
        "(SELECT COUNT(*) FROM mart.fact_accident) AS f",
        engine,
    ).iloc[0]
    assert n.v == n.f


def test_cause_mix_meets_expected_count_rule(engine):
    cm = pd.read_sql("SELECT * FROM mart.v_cause_mix", engine)
    tab = cm.pivot_table(
        index="mission_key", columns="cause_group", values="accidents", aggfunc="sum", fill_value=0
    )
    assert sv.chi_square_with_residuals(tab)["min_expected"] >= 5
    assert tab.to_numpy().sum() == len(pd.read_sql("SELECT ev_id FROM mart.fact_accident", engine))


def test_trend_view_matches_fact_accident(engine):
    d = pd.read_sql(
        "SELECT t.year, t.accidents, COUNT(f.ev_id) AS fact "
        "FROM mart.v_trend_annual AS t "
        "LEFT JOIN mart.fact_accident AS f ON f.year = t.year AND f.in_rate_scope "
        "WHERE t.year >= 2008 GROUP BY t.year, t.accidents",
        engine,
    )
    assert (d["accidents"] == d["fact"]).all()
    years = pd.read_sql("SELECT year, is_survey_year FROM mart.v_trend_annual", engine)
    assert len(years) == 20
    assert years.loc[~years["is_survey_year"], "year"].tolist() == [2011]


def test_2011_forecast_hours_are_flagged(engine):
    r = pd.read_sql(
        "SELECT rotorcraft_hours, rotorcraft_se_hours, is_survey_year "
        "FROM mart.fact_exposure_annual WHERE year = 2011",
        engine,
    ).iloc[0]
    assert r.rotorcraft_hours == 3_331_000
    assert pd.isna(r.rotorcraft_se_hours)  # a forecast has no survey standard error
    assert not r.is_survey_year
