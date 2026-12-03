"""Static charts for the docs (matplotlib, PNG in docs/img/).

Style rules used everywhere: the title states the finding, axes carry units, every rate
is drawn with its 95% interval, one hue per meaning (blue = exact Poisson interval,
orange = interval with survey error), light grid, no chart junk.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")  # no window: write files only
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from heli.config import REPO_ROOT  # noqa: E402

IMG = REPO_ROOT / "docs" / "img"
BLUE, ORANGE = "#257de0", "#f47230"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e7e7e7"

plt.rcParams.update(
    {
        "font.size": 10,
        "text.color": TEXT,
        "axes.labelcolor": TEXT,
        "axes.edgecolor": TEXT2,
        "xtick.color": TEXT2,
        "ytick.color": TEXT,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.grid.axis": "x",
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "figure.dpi": 150,
    }
)


def _label(key: str) -> str:
    return key.replace("_", " ").title()


def rates_by_mission(table: pd.DataFrame, period: str) -> None:
    t = table[(table["scope"] == "mission") & (table["period"] == period)]
    acc = t[t["measure"] == "accidents"].sort_values("rate_per_100k")
    order = list(acc["mission_key"])
    fat = t[t["measure"] == "fatal_accidents"].set_index("mission_key").loc[order].reset_index()
    top, bottom = acc.iloc[-1], acc.iloc[0]

    fig, axes = plt.subplots(1, 2, figsize=(11, 5.2), sharey=True)
    for ax, df, xlabel in (
        (axes[0], acc, "Accidents per 100,000 flight hours"),
        (axes[1], fat, "Fatal accidents per 100,000 flight hours"),
    ):
        y = range(len(df))
        ax.hlines(
            [v - 0.18 for v in y],
            df["garwood_lower"],
            df["garwood_upper"],
            color=BLUE,
            lw=2.2,
            label="95% CI, Poisson only (Garwood)",
        )
        ax.hlines(
            [v + 0.18 for v in y],
            df["mc_lower"],
            df["mc_upper"],
            color=ORANGE,
            lw=2.2,
            label="95% CI incl. FAA survey error (Monte Carlo)",
        )
        ax.plot(df["rate_per_100k"], y, "o", color=TEXT, ms=5, zorder=3, label="Rate")
        for yi, r in zip(y, df.itertuples(), strict=True):
            ax.annotate(
                f"{r.rate_per_100k:.2f}",
                (r.mc_upper, yi),
                xytext=(4, -3),
                textcoords="offset points",
                fontsize=8,
                color=TEXT2,
            )
        ax.set_xlabel(xlabel)
        ax.set_xlim(left=0)
        ax.set_yticks(list(y), [_label(k) for k in order])
    axes[0].legend(loc="lower right", frameon=False, fontsize=8)
    fig.suptitle(
        f"{_label(top.mission_key)} flying has the highest accident rate: "
        f"{top.rate_per_100k:.1f} per 100k hours, "
        f"{top.rate_per_100k / bottom.rate_per_100k:.1f}x {_label(bottom.mission_key)}",
        x=0.01,
        ha="left",
        fontsize=12,
        fontweight="bold",
    )
    fig.text(
        0.01,
        0.92,
        f"U.S. civil helicopters, {period}. NTSB accidents / FAA survey hours.",
        fontsize=9,
        color=TEXT2,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    fig.savefig(IMG / "p3_rates_by_mission.png")
    plt.close(fig)


def rate_ratios(rr: pd.DataFrame) -> None:
    nb = rr[(rr["model"] == "negative binomial") & (rr["factor"] == "mission_key")]
    nb = nb.sort_values("rate_ratio")
    ref = nb["reference"].iloc[0]
    eng = rr[(rr["model"] == "negative binomial") & (rr["factor"] == "engine_type_key")].iloc[0]
    fig, ax = plt.subplots(figsize=(8, 4.8))
    y = range(len(nb))
    ax.hlines(list(y), nb["rr_lower"], nb["rr_upper"], color=BLUE, lw=2.2)
    ax.plot(nb["rate_ratio"], list(y), "o", color=BLUE, ms=6)
    ax.axvline(1, color=TEXT2, lw=1, ls="--")
    ax.set_xscale("log")
    ticks = [1, 2, 5, 10, 20]
    ax.set_xticks(ticks, [str(t) for t in ticks])
    ax.set_yticks(list(y), [_label(k) for k in nb["level"]])
    ax.set_xlabel(f"Accident rate ratio vs {_label(ref)} (log scale, 95% CI)")
    top = nb.iloc[-1]
    ax.set_title(
        f"Adjusted for engine and year, {_label(top.level)} is {top.rate_ratio:.1f}x the "
        f"{_label(ref)} rate",
        loc="left",
        fontsize=12,
        fontweight="bold",
    )
    fig.text(
        0.01,
        0.01,
        f"Negative-binomial GLM, offset log(hours). Piston vs turbine: "
        f"{eng.rate_ratio:.2f} ({eng.rr_lower:.2f}-{eng.rr_upper:.2f}).",
        fontsize=8,
        color=TEXT2,
    )
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(IMG / "p3_rate_ratios.png")
    plt.close(fig)


def phase3(table: pd.DataFrame, rr: pd.DataFrame, period: str) -> None:
    IMG.mkdir(parents=True, exist_ok=True)
    rates_by_mission(table, period)
    rate_ratios(rr)


# ================================================================================ Phase 4


def _title(fig, title: str, subtitle: str) -> None:
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, fontweight="bold")
    fig.text(0.01, 0.925, subtitle, fontsize=9, color=TEXT2)


def frequency_vs_severity(fs: pd.DataFrame) -> None:
    """Scatter: accident rate (x, log) vs P(fatal | accident) (y), both with 95% CIs."""
    d = fs[fs["mission_key"] != "ALL"]
    port = fs[fs["mission_key"] == "ALL"].iloc[0]
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.grid(axis="both")
    ax.errorbar(
        d["accident_rate_per_100k"],
        d["pct_fatal"],
        xerr=[
            d["accident_rate_per_100k"] - d["accident_rate_lower"],
            d["accident_rate_upper"] - d["accident_rate_per_100k"],
        ],
        yerr=[d["pct_fatal"] - d["pct_fatal_lower"], d["pct_fatal_upper"] - d["pct_fatal"]],
        fmt="o",
        color=BLUE,
        ecolor=BLUE,
        elinewidth=1.2,
        alpha=0.9,
        ms=8,
        mec="white",
        mew=1.5,
    )
    ax.axvline(port.accident_rate_per_100k, color=TEXT2, lw=1, ls="--")
    ax.axhline(port.pct_fatal, color=TEXT2, lw=1, ls="--")
    ax.annotate(
        f"portfolio: {port.accident_rate_per_100k:.2f} per 100k h, {port.pct_fatal:.0f}% fatal",
        (port.accident_rate_per_100k, 1),
        xytext=(4, 0),
        textcoords="offset points",
        fontsize=8,
        color=TEXT2,
    )
    for r in d.itertuples():
        ax.annotate(
            _label(r.mission_key),
            (r.accident_rate_per_100k, r.pct_fatal),
            xytext=(7, 4),
            textcoords="offset points",
            fontsize=8.5,
        )
    ax.set_xscale("log")
    ticks = [1, 2, 5, 10, 20]
    ax.set_xticks(ticks, [str(t) for t in ticks])
    ax.set_ylim(0, max(45, d["pct_fatal_upper"].max() + 3))
    ax.set_xlabel("Accidents per 100,000 flight hours (log scale, 95% CI)")
    ax.set_ylabel("Share of accidents that were fatal, % (95% CI)")
    # the finding: the most severe segment and where it sits on frequency
    top = d.sort_values("pct_fatal").iloc[-1]
    rank = int((d["accident_rate_per_100k"] > top.accident_rate_per_100k).sum()) + 1
    _title(
        fig,
        f"{_label(top.mission_key)} is the most severe mission ({top.pct_fatal:.0f}% fatal) "
        f"but #{rank} of {len(d)} on accident frequency",
        "U.S. civil helicopters, 2008-2024 excl. 2011, experimental excluded (rate scope).",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    fig.savefig(IMG / "p4_frequency_vs_severity.png")
    plt.close(fig)


def severity_odds_ratios(odds: pd.DataFrame) -> None:
    """Forest plot of the condition terms in the two main severity models."""
    keep = [
        "light_group",
        "imc",
        "phase_model",
        "engine_type_key",
        "log_pic_total",
        "log_pic_in_type",
    ]
    names = {"log_pic_total_f": "log_pic_total", "log_pic_in_type_f": "log_pic_in_type"}
    o = odds.assign(factor=odds["factor"].replace(names))
    cc = o[(o["model"] == "Main, complete case") & o["factor"].isin(keep)]
    un = o[(o["model"] == "Main, explicit unknown") & o["factor"].isin(keep)]
    un = un.sort_values("odds_ratio").reset_index(drop=True)
    cc = cc.set_index(["factor", "level"]).loc[list(zip(un["factor"], un["level"], strict=True))]
    labels = {
        "imc": "IMC (vs VMC)",
        "log_pic_total": "Pilot total hours, x2",
        "log_pic_in_type": "Pilot hours in type, x2",
    }
    ylab = [
        labels.get(f, f"{_label(lv)} ({_label(f.replace('_key', '').replace('_model', ''))})")
        for f, lv in zip(un["factor"], un["level"], strict=True)
    ]
    fig, ax = plt.subplots(figsize=(9, 6.2))
    y = list(range(len(un)))
    ax.hlines(
        [v + 0.17 for v in y],
        un["or_lower"],
        un["or_upper"],
        color=BLUE,
        lw=2.2,
        label="Explicit 'unknown' for missing pilot hours (primary)",
    )
    ax.plot(un["odds_ratio"], [v + 0.17 for v in y], "o", color=BLUE, ms=6)
    ax.hlines(
        [v - 0.17 for v in y],
        cc["or_lower"],
        cc["or_upper"],
        color=ORANGE,
        lw=2.2,
        label="Complete case (rows with missing hours dropped)",
    )
    ax.plot(cc["odds_ratio"], [v - 0.17 for v in y], "s", color=ORANGE, ms=5)
    ax.axvline(1, color=TEXT2, lw=1, ls="--")
    ax.set_xscale("log")
    ticks = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20]
    ax.set_xticks(ticks, [f"{t:g}" for t in ticks])
    ax.set_yticks(y, ylab)
    ax.set_xlabel(
        "Odds ratio for a fatal outcome (log scale, 95% CI); references: day, VMC, "
        "maneuvering, piston"
    )
    ax.legend(loc="lower right", frameon=False, fontsize=8)
    imc = un[un["factor"] == "imc"].iloc[0]
    night = un[(un["factor"] == "light_group") & (un["level"] == "NIGHT")].iloc[0]
    _title(
        fig,
        f"Given an accident, IMC multiplies the odds that it is fatal by {imc.odds_ratio:.1f}, "
        f"night by {night.odds_ratio:.1f}",
        "Logistic regression, 2008-2024, also adjusted for mission and experimental status.",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    fig.savefig(IMG / "p4_severity_odds_ratios.png")
    plt.close(fig)


def calibration(cal: pd.DataFrame, hl_p: float) -> None:
    fig, ax = plt.subplots(figsize=(6, 5.4))
    ax.grid(axis="both")
    m = max(cal["observed_pct"].max(), cal["predicted_pct"].max()) * 1.08
    ax.plot([0, m], [0, m], color=TEXT2, lw=1, ls="--", label="Perfect calibration")
    ax.plot(
        cal["predicted_pct"],
        cal["observed_pct"],
        "o-",
        color=BLUE,
        ms=7,
        lw=1.5,
        label="Deciles of predicted risk",
    )
    ax.set_xlim(0, m)
    ax.set_ylim(0, m)
    ax.set_xlabel("Predicted fatal share, % (decile mean)")
    ax.set_ylabel("Observed fatal share, %")
    ax.legend(loc="upper left", frameon=False, fontsize=8)
    _title(
        fig,
        "Predicted and observed fatal shares agree in every decile",
        f"Main severity model (explicit unknown). Hosmer-Lemeshow p = {hl_p:.2f}.",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(IMG / "p4_calibration.png")
    plt.close(fig)


def trend(d: pd.DataFrame, fitted: dict) -> None:
    """Annual rates with exact CIs (2 panels: total and fatal), ITS fit, 2011 marked."""
    from heli import rates

    fig, axes = plt.subplots(2, 1, figsize=(10, 7.5), sharex=True)
    for ax, col, label in (
        (axes[0], "accidents", "Accidents per 100,000 flight hours"),
        (axes[1], "fatal_accidents", "Fatal accidents per 100,000 flight hours"),
    ):
        ax.grid(axis="y")
        ax.grid(axis="x", visible=False)
        r, lo, hi = rates.rate_with_ci(d[col], d["hours"])
        survey = d["is_survey_year"].to_numpy()
        ax.vlines(d["year"], lo, hi, color=BLUE, lw=1.5, alpha=0.6)
        ax.plot(d["year"][survey], r[survey], "o", color=BLUE, ms=6, label="Rate (95% exact CI)")
        ax.plot(
            d["year"][~survey],
            r[~survey],
            "o",
            mfc="white",
            mec=BLUE,
            ms=7,
            label="2011: hours are an FAA forecast estimate",
        )
        ax.plot(d["year"], fitted[col], color=ORANGE, lw=2, label="Interrupted time-series fit")
        ax.axvline(2016.5, color=TEXT2, lw=1, ls="--")
        ax.set_ylabel(label)
        ax.set_ylim(bottom=0)
    axes[0].annotate(
        "USHST push (break after 2016)",
        (2016.6, axes[0].get_ylim()[1] * 0.93),
        fontsize=8,
        color=TEXT2,
    )
    axes[0].legend(loc="lower left", frameon=False, fontsize=8)
    axes[1].set_xticks(list(range(2005, 2025, 2)))
    _title(
        fig,
        "The fatal accident rate shows no detectable change since 2005, before or after 2016",
        "U.S. civil helicopters (no experimental, no public use). 2005-2007 from NTSB Pre2008.",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    fig.savefig(IMG / "p4_trend.png")
    plt.close(fig)


def credibility_shift(c: pd.DataFrame, bs: pd.DataFrame | None = None) -> None:
    """Raw vs credibility-weighted accident rate per mission: both limited-fluctuation
    standards and (Phase 4b) Buhlmann-Straub."""
    a = c[c["measure"] == "accidents"]
    prim = a[a["is_primary_standard"]].sort_values("raw_rate_per_100k").reset_index(drop=True)
    loose = a[~a["is_primary_standard"]].set_index("mission_key").loc[prim["mission_key"]]
    port = prim["portfolio_rate_per_100k"].iloc[0]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    y = list(range(len(prim)))
    ax.hlines(y, prim["raw_lower"], prim["raw_upper"], color=TEXT2, lw=2, alpha=0.5)
    ax.plot(prim["raw_rate_per_100k"], y, "o", color=TEXT, ms=6, label="Own rate (95% CI)")
    ax.plot(
        loose["credibility_rate_per_100k"],
        y,
        "^",
        color=ORANGE,
        ms=8,
        label=f"Credibility-weighted, {loose['standard'].iloc[0]}",
    )
    ax.plot(
        prim["credibility_rate_per_100k"],
        y,
        "s",
        color=BLUE,
        ms=7,
        label=f"Credibility-weighted, {prim['standard'].iloc[0]}",
    )
    if bs is not None:
        b = bs[bs["measure"] == "accidents"].set_index("mission_key").loc[prim["mission_key"]]
        ax.plot(
            b["buhlmann_rate_per_100k"],
            y,
            "D",
            mfc="none",
            mec=TEXT,
            mew=1.5,
            ms=10,
            label="Credibility-weighted, Buhlmann-Straub",
        )
    ax.axvline(port, color=TEXT2, lw=1, ls="--")
    ax.annotate(
        f"portfolio {port:.2f}",
        (port, len(y) - 0.6),
        xytext=(4, 0),
        textcoords="offset points",
        fontsize=8,
        color=TEXT2,
    )
    ax.set_xscale("log")
    ticks = [1, 2, 5, 10, 20]
    ax.set_xticks(ticks, [str(t) for t in ticks])
    ax.set_yticks(y, [_label(k) for k in prim["mission_key"]])
    ax.set_xlabel("Accidents per 100,000 flight hours (log scale)")
    ax.legend(loc="lower right", frameon=False, fontsize=8)
    am = prim[prim["mission_key"] == "AIR_MED"].iloc[0]
    _title(
        fig,
        f"The classical standard pulls even precise segments to the average: Air Med "
        f"{am.raw_rate_per_100k:.2f} -> {am.credibility_rate_per_100k:.2f}"
        + (
            ""
            if bs is None
            else "; Buhlmann-Straub keeps " + f"{b.loc['AIR_MED', 'buhlmann_rate_per_100k']:.2f}"
        ),
        "Limited fluctuation: Z = min(1, sqrt(n / n_full)). Buhlmann-Straub: Z = w / (w + k), "
        "k = EPV / VHM. Complement = portfolio.",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    fig.savefig(IMG / "p4_credibility.png")
    plt.close(fig)


def phase4(res) -> None:
    import numpy as np

    IMG.mkdir(parents=True, exist_ok=True)
    frequency_vs_severity(res.freq_sev)
    severity_odds_ratios(res.odds_ratios)
    hl = res.model_fit.set_index("model").at["Main, explicit unknown", "hosmer_lemeshow_p"]
    calibration(res.calibration, hl)
    d = res.trend_annual
    fitted = {}
    for col in ("accidents", "fatal_accidents"):
        from heli import trend as tr

        f = tr.fit_trend(d, col, its=True)["result"]
        fitted[col] = np.asarray(f.fittedvalues) / d["hours"].to_numpy() * 1e5
    trend(d, fitted)
    credibility_shift(res.credibility, res.buhlmann)
    hull_liability(res.hull_liability)


def hull_liability(h: pd.DataFrame) -> None:
    """Phase 4b: hull-loss rate vs fatalities rate per mission (MC 95% intervals)."""
    m = h[h["mission_key"] != "ALL"]
    fat = m[m["measure"] == "fatalities"].sort_values("rate_per_100k").reset_index(drop=True)
    order = list(fat["mission_key"])
    hull = m[m["measure"] == "hull_loss"].set_index("mission_key").loc[order].reset_index()
    shift = (hull["rank"].astype(int) - fat["rank"].astype(int)).abs()
    big = fat.loc[shift.idxmax()]
    big_hull = hull.loc[shift.idxmax()]
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.2), sharey=True)
    y = list(range(len(order)))
    for ax, df, color, xlabel in (
        (axes[0], hull, BLUE, "Helicopters destroyed per 100,000 flight hours (hull proxy)"),
        (axes[1], fat, ORANGE, "Fatalities onboard per 100,000 flight hours (liability proxy)"),
    ):
        ax.hlines(y, df["mc_lower"], df["mc_upper"], color=color, lw=2, alpha=0.6)
        ax.plot(df["rate_per_100k"], y, "o", color=color, ms=7)
        for yi, r in zip(y, df.itertuples(), strict=True):
            ax.annotate(
                f"#{int(r.rank)}",
                (r.mc_upper, yi),
                xytext=(4, -3),
                textcoords="offset points",
                fontsize=8,
                color=TEXT2,
            )
        ax.set_xscale("log")
        ticks = [0.1, 0.2, 0.5, 1, 2, 5, 10]
        ax.set_xticks(ticks, [str(t) for t in ticks])
        ax.set_xlabel(xlabel, fontsize=9)
    axes[0].set_yticks(y, [_label(k) for k in order])
    _title(
        fig,
        f"Hull and liability rank missions differently: {_label(big.mission_key)} is "
        f"#{int(big_hull['rank'])} of {len(order)} for hull loss but #{int(big['rank'])} "
        "for fatalities",
        "2008-2024 excl. 2011, experimental excluded. Bars: 95% Monte Carlo interval (FAA hours "
        "error; fatalities also resample people per accident). #n = rank, 1 = highest.",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(IMG / "p4_hull_liability.png")
    plt.close(fig)
