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
