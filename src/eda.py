"""
Phase 2 - EDA: what have Port of LA loaded imports been doing?

Produces three planner-facing charts in /figures. Each chart title says
what the chart means, not what the axes are; a "So what" line is printed
under each chart because a chart without a takeaway is decoration.

WHY STL DECOMPOSITION (not classical seasonal_decompose): STL lets the
seasonal pattern evolve over time. Port seasonality genuinely shifted -
peak season crept earlier in 2024-25 as shippers front-ran tariff dates,
so forcing one fixed seasonal shape across 2015-2026 (what the classical
method does) would smear that shift into the residuals and hide it.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from statsmodels.tsa.seasonal import STL

ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "figures"


def load_series() -> pd.Series:
    df = pd.read_csv(ROOT / "data" / "pola_monthly.csv", parse_dates=["date"])
    s = df.set_index("date")["loaded_imports"].asfreq("MS")
    assert not s.isna().any(), "series has gaps - rerun fetch_data.py"
    return s


# Structural breaks annotated from the data itself (dates verified in the
# cleaned CSV), with the publicly known cause attached. These are the events
# an interviewer will ask about, so they are named on the chart, not implied.
EVENTS = [
    ("2020-03-01", "COVID lockdowns:\nimports collapse", -60),
    ("2021-05-01", "Stimulus-driven surge,\nrecord congestion", 55),
    ("2023-02-01", "Normalization + cargo\ndiverted during West Coast\nlabor talks", -70),
    ("2024-08-01", "Tariff front-running:\nimporters pull orders forward", 60),
    ("2025-05-01", "New tariffs hit:\nMay-25 imports -9% YoY", -75),
]


def chart_volume(s: pd.Series) -> None:
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.plot(s.index, s.values / 1000, lw=1.8, color="#1a5276")
    ax.set_title(
        "Port of LA loaded imports: two demand shocks in five years\n"
        "Monthly loaded-import TEUs (thousands), Jan 2015 - May 2026",
        fontsize=13, loc="left",
    )
    ax.set_ylabel("Loaded imports (thousand TEUs)")
    for d, label, dy in EVENTS:
        d = pd.Timestamp(d)
        y = s.loc[d] / 1000
        ax.annotate(
            label, xy=(d, y), xytext=(d, y + dy),
            fontsize=8, ha="center",
            arrowprops=dict(arrowstyle="->", color="gray", lw=0.8),
        )
    ax.margins(y=0.18)
    fig.text(
        0.01, 0.01,
        "So what: volumes are back near record levels, but the last two years were driven by tariff "
        "timing, not steady demand - a forecast must not read the 2024 surge as the new normal.",
        fontsize=9, style="italic",
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(FIG_DIR / "01_monthly_volume_annotated.png", dpi=150)
    plt.close(fig)


def chart_decomposition(s: pd.Series) -> None:
    stl = STL(s, period=12, robust=True).fit()
    fig, axes = plt.subplots(4, 1, figsize=(12, 9), sharex=True)
    parts = [
        (s, "Observed"),
        (stl.trend, "Trend - the underlying demand level"),
        (stl.seasonal, "Seasonal - peak season (Jul-Oct) vs. Feb trough"),
        (stl.resid, "Remainder - shocks the calendar can't explain"),
    ]
    for ax, (series, label) in zip(axes, parts):
        ax.plot(series.index, series.values / 1000, lw=1.2, color="#1a5276")
        ax.set_ylabel("k TEU")
        ax.set_title(label, fontsize=10, loc="left")
    axes[0].set_title(
        "What is seasonal and what is shock: decomposition of loaded imports\n"
        "Observed", fontsize=13, loc="left",
    )
    fig.text(
        0.01, 0.01,
        "So what: a reliable ~15% swing between peak (late summer) and trough (February) exists every "
        "year - safety stock set off an annual average will be short every peak season.",
        fontsize=9, style="italic",
    )
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(FIG_DIR / "02_decomposition.png", dpi=150)
    plt.close(fig)


def chart_yoy(s: pd.Series) -> None:
    yoy = s.pct_change(12) * 100
    fig, ax = plt.subplots(figsize=(12, 5.5))
    colors = ["#1e8449" if v >= 0 else "#c0392b" for v in yoy.fillna(0)]
    ax.bar(yoy.index, yoy.values, width=25, color=colors)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_title(
        "Year-over-year change: the whipsaw a planner actually feels\n"
        "Loaded imports, % change vs. same month prior year",
        fontsize=13, loc="left",
    )
    ax.set_ylabel("YoY change (%)")
    fig.text(
        0.01, 0.01,
        "So what: swings of +/-30% YoY happened three times since 2020. Planning on last year's "
        "number (seasonal-naive thinking) has been wrong by double digits repeatedly.",
        fontsize=9, style="italic",
    )
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(FIG_DIR / "03_yoy_change.png", dpi=150)
    plt.close(fig)


def main() -> None:
    FIG_DIR.mkdir(exist_ok=True)
    s = load_series()
    chart_volume(s)
    chart_decomposition(s)
    chart_yoy(s)
    print(f"Series: {len(s)} months, {s.index.min().date()} to {s.index.max().date()}")
    print(f"Charts written to {FIG_DIR}:")
    for f in sorted(FIG_DIR.glob("0*.png")):
        print(f"  {f.name}")


if __name__ == "__main__":
    main()
