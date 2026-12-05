"""Draw reports/holdout_backtest.png from reports/backtests.csv (the chart shown in the README).

    uv run --no-project --with matplotlib --with pandas python backend/scripts/plot_backtest.py

Re-run it after a new `bp backtest`: the chart shows the latest run of each target and method.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

REPORTS = Path(__file__).resolve().parents[2] / "reports"
TARGETS = {"demand": "Company demand", "price": "Import price", "volume": "Import volume"}
METHODS = {
    "seasonal_naive": ("Seasonal naive (same month, one year earlier)", "#b9b2a6"),
    "timestral_history_only": ("Timestral, history only", "#6f675c"),
    "timestral_vibe": ("Timestral with the tuning agent's variables", "#16130f"),
    "timestral_enriched": ("Same + verified dated events announced before the window", "#c8762b"),
}


def main() -> None:
    df = pd.read_csv(REPORTS / "backtests.csv")
    df = df.sort_values("created_at").groupby(["target", "method"], as_index=False).last()
    window = pd.to_datetime(df["decision_period"]).max()
    end = window + pd.DateOffset(months=5)

    fig, ax = plt.subplots(figsize=(9.5, 4.4), dpi=200)
    width = 0.8 / len(METHODS)
    for i, (method, (label, colour)) in enumerate(METHODS.items()):
        rows = df[df["method"] == method].set_index("target").reindex(list(TARGETS))
        xs = [x + (i - (len(METHODS) - 1) / 2) * width for x in range(len(TARGETS))]
        bars = ax.bar(xs, rows["wape"] * 100, width * 0.92, label=label, color=colour)
        ax.bar_label(bars, fmt="%.1f %%", padding=2, fontsize=8)

    ax.set_xticks(range(len(TARGETS)), list(TARGETS.values()), fontsize=11)
    ax.set_ylabel("WAPE on the holdout (lower is better)")
    ax.set_ylim(0, df["wape"].max() * 100 * 1.18)
    ax.yaxis.set_major_formatter("{x:.0f} %")
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="x", length=0)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.set_title(
        f"Final holdout, {window:%Y-%m} to {end:%Y-%m}: forecast error by target",
        loc="left",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(REPORTS / "holdout_backtest.png", facecolor="white")


if __name__ == "__main__":
    main()
