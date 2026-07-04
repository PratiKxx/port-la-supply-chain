"""
Phase 4 - Safety stock via Monte Carlo for an importer receiving through
the Port of LA.

FRAME: a US importer of one SKU family (e.g. consumer electronics
accessories) replenishes by ocean freight through LA. It must set safety
stock to cover demand during the replenishment lead time. We simulate
demand-during-lead-time (DDLT) and read safety stock off its quantiles.

============================ ASSUMPTIONS =============================
Every number here is either derived from this project's forecast or a
stated business assumption with its source.

1. MEAN DEMAND = 10,000 units/month (baseline, adjustable in the app).
   A stated business assumption that sets the SCALE of the answer only -
   safety stock in units scales linearly with it, service-level tradeoffs
   do not change shape.

2. DEMAND UNCERTAINTY: coefficient of variation taken from THIS
   PROJECT'S SARIMA forecast - the width of the 1-step 80% interval
   implies sigma/mean of about 11% (computed live from
   outputs/forecast.csv, not hardcoded). Reasoning: for a 30-day
   window, forecast error (which persists across the whole window)
   dominates day-to-day demand noise (which averages out), so we model
   the demand RATE over the lead time as Normal(mu, (cv*mu)^2).

3. LEAD TIME ~ Lognormal, mean 30 days, sd 6 days (baseline).
   - Mean 30 d: typical Asia -> LA door-to-dock cycle (ocean transit
     ~14-20 d plus origin dwell, discharge and terminal dwell).
   - Sd 6 d (CV 0.2): transpacific schedule reliability has ranged from
     ~30% to ~90% on-time over 2020-2025 (Sea-Intelligence publishes
     this monthly); at the observed extremes ships queued outside San
     Pedro Bay for 2+ weeks (2021). CV 0.2 reflects a NORMAL year; the
     dashboard slider goes to sd = 15 d to replay congestion conditions.
   - WHY LOGNORMAL: lead times can never be negative and delays have a
     long right tail (a ship is occasionally very late but never
     arrives 3 weeks early) - a Normal would put probability on
     impossible negative lead times and understate tail risk.

4. HOLDING COST = unit cost $50 x 25%/year carrying rate = $12.50 per
   unit per year. The 20-30%/yr carrying rate (capital + warehousing +
   obsolescence + insurance) is the standard industry planning range;
   25% is the midpoint. $50/unit is a stated assumption for a mid-value
   consumer SKU - dollar outputs scale linearly with it.

5. SERVICE LEVEL = cycle service level (probability of not stocking
   out during one replenishment cycle), the definition planners set
   policy against. Safety stock = DDLT quantile minus DDLT mean.

6. N_RUNS = 20,000 Monte Carlo draws (>= the 10,000 required; quantile
   estimates at the 99th percentile are stable to well under 1%).
======================================================================
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

DAYS_PER_MONTH = 30.44  # 365.25 / 12
UNIT_COST = 50.0        # $ per unit (stated assumption #4)
CARRYING_RATE = 0.25    # per year   (stated assumption #4)
N_RUNS = 20_000


def forecast_cv(forecast_csv: Path | None = None) -> float:
    """Demand CV derived from the SARIMA 1-step-ahead 80% interval:
    sigma = (hi80 - lo80) / (2 * z_0.90), z_0.90 = 1.2816."""
    path = forecast_csv or ROOT / "outputs" / "forecast.csv"
    fc = pd.read_csv(path)
    row = fc.iloc[0]
    sigma = (row.hi80 - row.lo80) / (2 * 1.2816)
    return float(sigma / row.forecast)


def simulate_ddlt(
    mean_monthly_demand: float,
    demand_cv: float,
    lt_mean_days: float = 30.0,
    lt_sd_days: float = 6.0,
    n_runs: int = N_RUNS,
    seed: int = 42,
) -> np.ndarray:
    """Draw n_runs samples of demand-during-lead-time.

    Lead time: lognormal parameterized so its (arithmetic) mean and sd
    match the inputs. Demand: persistent rate uncertainty at the
    forecast CV (assumption #2), floored at zero.
    """
    rng = np.random.default_rng(seed)
    # lognormal parameters from desired arithmetic mean m and sd s:
    m2, s2 = lt_mean_days**2, lt_sd_days**2
    mu = np.log(m2 / np.sqrt(m2 + s2))
    sigma = np.sqrt(np.log(1 + s2 / m2))
    lead_days = rng.lognormal(mu, sigma, n_runs)

    daily_rate = mean_monthly_demand / DAYS_PER_MONTH
    rate = rng.normal(daily_rate, demand_cv * daily_rate, n_runs).clip(min=0)
    return rate * lead_days


def tradeoff_table(
    mean_monthly_demand: float = 10_000.0,
    demand_cv: float | None = None,
    lt_mean_days: float = 30.0,
    lt_sd_days: float = 6.0,
    service_levels=(0.90, 0.95, 0.99),
    unit_cost: float = UNIT_COST,
    carrying_rate: float = CARRYING_RATE,
) -> pd.DataFrame:
    cv = demand_cv if demand_cv is not None else forecast_cv()
    ddlt = simulate_ddlt(mean_monthly_demand, cv, lt_mean_days, lt_sd_days)
    mean_ddlt = ddlt.mean()
    rows = []
    for sl in service_levels:
        ss = max(0.0, float(np.quantile(ddlt, sl)) - mean_ddlt)
        rows.append({
            "service_level_pct": sl * 100,
            "safety_stock_units": round(ss),
            "days_of_cover": round(ss / (mean_monthly_demand / DAYS_PER_MONTH), 1),
            "holding_cost_per_year_usd": round(ss * unit_cost * carrying_rate),
        })
    return pd.DataFrame(rows)


def main() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_dir = ROOT / "outputs"
    fig_dir = ROOT / "figures"
    out_dir.mkdir(exist_ok=True)
    fig_dir.mkdir(exist_ok=True)

    cv = forecast_cv()
    print(f"Demand CV from SARIMA 1-step 80% interval: {cv:.3f}")

    # Dense grid for the curve, headline rows for the table
    dense = tradeoff_table(service_levels=np.arange(0.80, 0.995, 0.005), demand_cv=cv)
    headline = tradeoff_table(service_levels=(0.90, 0.95, 0.99), demand_cv=cv)
    headline.to_csv(out_dir / "tradeoff.csv", index=False)
    print("\nSafety stock tradeoff (mean demand 10,000 u/mo, LT 30 +/- 6 d):")
    print(headline.to_string(index=False))

    fig, ax1 = plt.subplots(figsize=(11, 6))
    ax1.plot(dense.service_level_pct, dense.safety_stock_units, lw=2, color="#1a5276")
    ax1.set_xlabel("Cycle service level (%)")
    ax1.set_ylabel("Safety stock (units)", color="#1a5276")
    ax2 = ax1.twinx()
    ax2.plot(dense.service_level_pct, dense.holding_cost_per_year_usd, lw=0, alpha=0)
    ax2.set_ylabel("Holding cost ($/year at $12.50/unit/yr)", color="#7d6608")
    for _, r in headline.iterrows():
        ax1.annotate(
            f"{r.service_level_pct:.0f}%: {r.safety_stock_units:,.0f} u\n"
            f"(${r.holding_cost_per_year_usd:,.0f}/yr)",
            xy=(r.service_level_pct, r.safety_stock_units),
            xytext=(r.service_level_pct - 6, r.safety_stock_units + 300),
            fontsize=9, arrowprops=dict(arrowstyle="->", color="gray", lw=0.8),
        )
    ax1.set_title(
        "The cost of certainty rises steeply past 95% service\n"
        "Safety stock needed vs. cycle service level (20,000-run Monte Carlo)",
        fontsize=13, loc="left",
    )
    fig.text(
        0.01, 0.01,
        "So what: going from 95% to 99% service costs roughly as much extra stock as going from 80% to 95% - "
        "reserve 99% for SKUs where a stockout stops a customer's line.",
        fontsize=9, style="italic",
    )
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(fig_dir / "05_tradeoff_curve.png", dpi=150)
    plt.close(fig)
    print(f"\nWrote outputs/tradeoff.csv and figures/05_tradeoff_curve.png")


if __name__ == "__main__":
    main()
