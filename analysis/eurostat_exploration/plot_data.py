"""Draw the charts in img/ from the CSV files next to this script (`make data-snapshot` restores them).

    uv run --no-project --with matplotlib --with pandas python analysis/eurostat_exploration/plot_data.py
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent
EXPORT = ROOT
OUT = ROOT / "img"
OUT.mkdir(parents=True, exist_ok=True)

INK, MUTED, BLUE, ORANGE, GREEN, RED = "#1f2933", "#7b8794", "#2f6fde", "#e8833a", "#2e9e6b", "#d64545"
plt.rcParams.update({
    "figure.dpi": 150, "savefig.bbox": "tight", "font.size": 10, "axes.spines.top": False,
    "axes.spines.right": False, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.titleweight": "bold", "axes.titlesize": 12,
    "axes.titlelocation": "left", "legend.frameon": False,
})

obs_prod = pd.read_csv(EXPORT / "observations_production.csv", parse_dates=["ts"])
obs_imp = pd.read_csv(EXPORT / "observations_imports.csv", parse_dates=["ts"])
fc = pd.read_csv(EXPORT / "forecasts.csv", parse_dates=["cut_ts", "target_ts"])
need = pd.read_csv(EXPORT / "ingredient_need.csv", parse_dates=["month"])
supply = pd.read_csv(EXPORT / "ingredient_supply_by_country.csv", dtype={"hs6": str})
recipe = pd.read_csv(EXPORT / "recipe_kg_per_tonne.csv", dtype={"hs6": str})

COUNTRY = {"TR": "Turkey", "IT": "Italy", "GE": "Georgia", "CL": "Chile", "AZ": "Azerbaijan", "DE": "Germany",
           "NL": "Netherlands", "BE": "Belgium", "ES": "Spain", "GB": "United Kingdom", "DK": "Denmark",
           "LU": "Luxembourg", "IE": "Ireland", "PL": "Poland", "UA": "Ukraine", "US": "United States"}


def runs_for(series: str):
    """The scored run (window already observed) and the live run of a series; with a variable if there is one."""
    f = fc[fc.series_id == series]
    last_obs = pd.concat([obs_prod, obs_imp]).query("series_id == @series").ts.max()
    scored, live = f[f.cut_ts < last_obs], f[f.cut_ts == last_obs]
    pick = lambda d: d[d.features != "[]"] if (d.features != "[]").any() else d
    return pick(scored).sort_values("target_ts"), pick(live).sort_values("target_ts")


def band(ax, f, color, label):
    ax.fill_between(f.target_ts, f.q10, f.q90, color=color, alpha=0.18, linewidth=0)
    ax.plot(f.target_ts, f.q50, color=color, linewidth=1.8, label=label)


# 1. French biscuit production: history, the scored year, the year ahead
s = obs_prod[(obs_prod.series_id == "FR/C1072") & (obs_prod.ts >= "2021-01-01")]
scored, live = runs_for("FR/C1072")
fig, ax = plt.subplots(figsize=(9.5, 3.8))
ax.plot(s.ts, s.value, color=INK, linewidth=1.4, label="Observed (Eurostat)")
band(ax, scored, ORANGE, "Forecast made in Oct 2025, scored against what followed")
band(ax, live, BLUE, "Forecast made in Oct 2026, the year ahead")
ax.axvline(scored.cut_ts.iloc[0], color=MUTED, linewidth=0.8, linestyle=":")
ax.axvline(live.cut_ts.iloc[0], color=MUTED, linewidth=0.8, linestyle=":")
ax.set_title("French biscuit manufacturing, monthly production index (2021 = 100)")
ax.set_ylabel("index")
ax.xaxis.set_major_locator(mdates.YearLocator())
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3, fontsize=8.5)
fig.text(0.125, -0.12, "Shaded: q10 to q90. Timestral-209M, called from ClickHouse SQL, with weekdays per month as a known variable.", fontsize=8, color=MUTED)
fig.savefig(OUT / "biscuit_production_forecast.png")
plt.close(fig)

# 2. Shelled hazelnuts into France by country, 12-month rolling sum
h = obs_imp[obs_imp.series_id.str.startswith("import/080222/")].copy()
h["country"] = h.series_id.str.split("/").str[2]
wide = h.pivot(index="ts", columns="country", values="value").rolling(12).sum().dropna(how="all")
wide = wide[wide.index >= "2018-01-01"]
fig, ax = plt.subplots(figsize=(9.5, 3.8))
for c, col in [("TR", RED), ("IT", GREEN)]:
    ax.plot(wide.index, wide[c] / 1000, color=col, linewidth=2, label=COUNTRY[c])
others = wide.drop(columns=["TR", "IT"]).sum(axis=1)
ax.plot(wide.index, others / 1000, color=MUTED, linewidth=1.6, label="Other regular flows (" + ", ".join(sorted(set(wide.columns) - {"TR", "IT"})) + ")")
ax.set_title("Shelled hazelnuts arriving in France, by country: tonnes over the previous 12 months")
ax.set_ylabel("thousand tonnes")
ax.set_ylim(0)
ax.legend(loc="center left", fontsize=8.5)
fig.text(0.125, -0.02, "Source: Eurostat Comext, HS 080222, monthly imports reported by France. Flows present in at least 90% of months since 2015.", fontsize=8, color=MUTED)
fig.savefig(OUT / "hazelnuts_by_country.png")
plt.close(fig)

# 3. Turkish hazelnuts: what the forecast expected against what arrived
t = obs_imp[(obs_imp.series_id == "import/080222/TR") & (obs_imp.ts >= "2023-01-01")]
scored, live = runs_for("import/080222/TR")
fig, ax = plt.subplots(figsize=(9.5, 3.8))
ax.plot(t.ts, t.value, color=INK, linewidth=1.4, marker="o", markersize=2.5, label="Arrived (Eurostat)")
band(ax, scored, ORANGE, "Forecast made in Aug 2025 from history alone")
ax.axvline(scored.cut_ts.iloc[0], color=MUTED, linewidth=0.8, linestyle=":")
act = t.set_index("ts").value.reindex(scored.target_ts.values)
ax.set_title(f"Hazelnuts from Turkey: {scored.q50.sum():,.0f} t expected over 12 months, {act.sum():,.0f} t arrived")
ax.set_ylabel("tonnes per month")
ax.set_ylim(0)
ax.legend(loc="lower left", fontsize=8.5)
below = int((act.values < scored.q10.values).sum())
fig.text(0.125, -0.02, f"Shaded: q10 to q90. {below} of 12 months fell below the range. The model saw nothing after the dotted line.", fontsize=8, color=MUTED)
fig.savefig(OUT / "turkey_hazelnuts_forecast_miss.png")
plt.close(fig)

# 4. The recipe and where each ingredient comes from
top = (recipe[recipe.hs6.notna()].groupby("hs6").agg(kg=("kg_per_tonne", "sum"), name=("ingredient", lambda x: " + ".join(sorted(set(x)))))
       .sort_values("kg", ascending=False).head(8))
fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4), gridspec_kw={"width_ratios": [1, 1.6], "wspace": 0.05}, sharey=True)
names = list(top.name)[::-1]
a1.barh(names, list(top.kg)[::-1], color=INK, height=0.6)
for y, v in enumerate(list(top.kg)[::-1]):
    a1.text(v + 4, y, f"{v:g}", va="center", fontsize=8.5)
a1.set_title("Recipe: kg per tonne of biscuit")
a1.set_xlim(0, 400)
a1.xaxis.set_visible(False)
a1.spines["bottom"].set_visible(False)
palette = [BLUE, ORANGE, GREEN, "#9b6ad6", MUTED]
for y, hs6 in enumerate(list(top.index)[::-1]):
    rows = supply[supply.hs6 == hs6].sort_values("share_pct", ascending=False)
    parts = [(r.shipped_from, r.share_pct) for r in rows.head(4).itertuples()]
    parts.append(("other", max(0.0, 100 - sum(p for _, p in parts))))
    left = 0.0
    for (label, pct), col in zip(parts, palette):
        a2.barh(y, pct, left=left, color=col, height=0.6, edgecolor="white", linewidth=0.8)
        text = f"{COUNTRY.get(label, label)} {pct:.0f}%" if pct >= 15 else f"{label} {pct:.0f}%" if pct >= 8 and label != "other" else ""
        if text:
            a2.text(left + pct / 2, y, text, ha="center", va="center", fontsize=7.5, color="white")
        left += pct
a2.set_title("Shipped to France from (share of imports, Sep 2025 to Aug 2026)")
a2.set_xlim(0, 100)
a2.xaxis.set_visible(False)
a2.spines["bottom"].set_visible(False)
a2.spines["left"].set_visible(False)
a2.tick_params(left=False)
fig.text(0.125, 0.02, "Recipe: three figures from a maker's label, the rest assumed. Shares: Eurostat Comext. For EU countries the country is where the goods were shipped from.", fontsize=8, color=MUTED)
fig.savefig(OUT / "recipe_and_sources.png")
plt.close(fig)

# 5. Ingredient need of the demo factory for the next three months, with its range
live_run = need[need.month == need.month.max()].run_id.iloc[0]
n = need[need.run_id == live_run]
first3 = sorted(n.month.unique())[:3]
agg = n[n.month.isin(first3)].groupby("ingredient")[["need_q10", "need_q50", "need_q90"]].sum().sort_values("need_q50", ascending=False).head(8)[::-1]
fig, ax = plt.subplots(figsize=(9.5, 3.6))
ax.barh(agg.index, agg.need_q50, color=BLUE, height=0.6, alpha=0.85)
ax.errorbar(agg.need_q50, range(len(agg)), xerr=[agg.need_q50 - agg.need_q10, agg.need_q90 - agg.need_q50], fmt="none", ecolor=INK, capsize=3, linewidth=1.2)
for y, (lo, mid, hi) in enumerate(zip(agg.need_q10, agg.need_q50, agg.need_q90)):
    ax.text(hi + 10, y, f"{mid:,.0f} t  ({lo:,.0f} to {hi:,.0f})", va="center", fontsize=8.5)
months = pd.to_datetime(first3)
ax.set_title(f"Ingredient need of the demo factory, {months[0]:%b %Y} to {months[-1]:%b %Y}")
ax.set_xlim(0, agg.need_q90.max() * 1.35)
ax.set_xlabel("tonnes (bar: median, whiskers: q10 to q90)")
fig.text(0.125, -0.06, "Factory size is invented: its best month of the last five years is set to 1,000 t of biscuit.", fontsize=8, color=MUTED)
fig.savefig(OUT / "ingredient_need_next_quarter.png")
plt.close(fig)

print("wrote", ", ".join(sorted(p.name for p in OUT.glob("*.png"))))
