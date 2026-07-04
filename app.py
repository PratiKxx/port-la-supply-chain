"""
Port of LA Import Supply Chain Dashboard.

Run:  pip install -r requirements.txt && streamlit run app.py

Tabs: volume trends -> forecast -> live inventory simulator -> planner's
brief. All data ships with the repo (data/ and outputs/ are committed) so
the app runs without network access; rerun src/fetch_data.py + src/forecast.py
monthly to refresh (see DEPLOY.md).
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from inventory_sim import forecast_cv, simulate_ddlt, tradeoff_table  # noqa: E402

ROOT = Path(__file__).resolve().parent

st.set_page_config(page_title="Port of LA Import Dashboard", layout="wide")


@st.cache_data
def load_all():
    hist = pd.read_csv(ROOT / "data" / "pola_monthly.csv", parse_dates=["date"])
    fc = pd.read_csv(ROOT / "outputs" / "forecast.csv", parse_dates=["date"])
    bt = pd.read_csv(ROOT / "outputs" / "backtest.csv")
    cv = forecast_cv(ROOT / "outputs" / "forecast.csv")
    return hist, fc, bt, cv


hist, fc, bt, demand_cv = load_all()
s = hist.set_index("date")["loaded_imports"]

st.title("Port of LA Import Supply Chain Dashboard")
st.caption(
    f"Official Port of Los Angeles monthly container statistics, "
    f"{s.index.min():%b %Y} – {s.index.max():%b %Y}. "
    "Sources and every assumption: see DATA_PROVENANCE.md in the repo."
)

tab1, tab2, tab3, tab4 = st.tabs(
    ["Volume trends", "Forecast", "Inventory simulator", "Planner's brief"]
)

# ---------------------------------------------------------------- tab 1
with tab1:
    c1, c2, c3 = st.columns(3)
    latest = s.iloc[-1]
    yoy = (s.iloc[-1] / s.iloc[-13] - 1) * 100
    t12 = s.iloc[-12:].sum()
    c1.metric(f"Latest month ({s.index[-1]:%b %Y})", f"{latest:,.0f} TEU", f"{yoy:+.1f}% YoY")
    c2.metric("Trailing 12 months", f"{t12/1e6:.2f}M TEU")
    c3.metric("vs. 2024 full year", f"{(t12/5356680 - 1)*100:+.1f}%")

    fig, ax = plt.subplots(figsize=(11, 4.5))
    ax.plot(s.index, s.values / 1000, lw=1.6, color="#1a5276")
    ax.set_ylabel("Loaded imports (k TEU)")
    ax.set_title("Monthly loaded imports, Jan 2015 – present", loc="left")
    st.pyplot(fig)
    plt.close(fig)

    st.markdown(
        "**So what:** volumes are near record levels, but the 2024–25 path was driven by "
        "tariff timing, not steady demand growth. The annotated chart below names each shock."
    )
    st.image(str(ROOT / "figures" / "01_monthly_volume_annotated.png"))
    with st.expander("Seasonality and year-over-year detail"):
        st.image(str(ROOT / "figures" / "02_decomposition.png"))
        st.image(str(ROOT / "figures" / "03_yoy_change.png"))

# ---------------------------------------------------------------- tab 2
with tab2:
    st.subheader("12-month SARIMA forecast with honest uncertainty")
    fig, ax = plt.subplots(figsize=(11, 5))
    recent = s.iloc[-48:]
    ax.plot(recent.index, recent.values / 1000, lw=1.6, color="#1a5276", label="Actual")
    ax.plot(fc.date, fc.forecast / 1000, lw=1.6, ls="--", color="#c0392b", label="Forecast")
    ax.fill_between(fc.date, fc.lo95 / 1000, fc.hi95 / 1000, color="#c0392b", alpha=0.10, label="95% interval")
    ax.fill_between(fc.date, fc.lo80 / 1000, fc.hi80 / 1000, color="#c0392b", alpha=0.22, label="80% interval")
    ax.set_ylabel("Loaded imports (k TEU)")
    ax.legend(loc="upper left", fontsize=9)
    st.pyplot(fig)
    plt.close(fig)

    st.markdown(
        f"**So what:** next 12 months average **{fc.forecast.mean():,.0f} TEU/month** "
        f"(~{(fc.forecast.mean()/s.iloc[-12:].mean()-1)*100:+.1f}% vs. the trailing year). "
        "Plan to the band, not the line — the 80% band is what safety stock must absorb."
    )

    st.subheader("Did the model earn its keep? Backtest vs. seasonal-naive")
    mape_s, mape_n = bt.sarima_ape_pct.mean(), bt.snaive_ape_pct.mean()
    c1, c2 = st.columns(2)
    c1.metric("SARIMA MAPE (12 rolling origins)", f"{mape_s:.1f}%")
    c2.metric("Seasonal-naive MAPE", f"{mape_n:.1f}%",
              f"SARIMA {'beats' if mape_s < mape_n else 'LOSES to'} baseline",
              delta_color="off")
    st.dataframe(bt, width="stretch", hide_index=True)
    st.caption(
        "Rolling-origin: the model was refit each month using only data available at that "
        "time, then judged on the following month. Seasonal-naive = same month last year."
    )

# ---------------------------------------------------------------- tab 3
with tab3:
    st.subheader("Safety stock simulator — recomputes live")
    st.markdown(
        "An importer replenishing one SKU family by ocean through the Port of LA. "
        "20,000-run Monte Carlo of demand during a variable lead time. "
        f"Demand uncertainty (CV = {demand_cv:.1%}) comes from the SARIMA forecast interval, "
        "not an arbitrary guess. All other assumptions: see the block below."
    )
    col_a, col_b, col_c = st.columns(3)
    sl = col_a.slider("Cycle service level (%)", 80, 99, 95)
    lt_sd = col_b.slider("Lead-time std dev (days) — raise to replay 2021 congestion", 2, 15, 6)
    uplift = col_c.slider("Demand uplift vs. baseline (%)", -30, 50, 0)

    demand = 10_000 * (1 + uplift / 100)
    ddlt = simulate_ddlt(demand, demand_cv, 30.0, float(lt_sd))
    ss = max(0.0, float(np.quantile(ddlt, sl / 100)) - ddlt.mean())
    days = ss / (demand / 30.44)
    cost = ss * 50 * 0.25

    m1, m2, m3 = st.columns(3)
    m1.metric("Safety stock", f"{ss:,.0f} units")
    m2.metric("Days of cover", f"{days:.1f} days")
    m3.metric("Holding cost", f"${cost:,.0f}/year")

    curve = tradeoff_table(
        mean_monthly_demand=demand, demand_cv=demand_cv, lt_sd_days=float(lt_sd),
        service_levels=np.arange(0.80, 0.995, 0.005),
    )
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(curve.service_level_pct, curve.safety_stock_units, lw=2, color="#1a5276")
    ax.axvline(sl, color="#c0392b", ls=":", lw=1.5)
    ax.scatter([sl], [ss], color="#c0392b", zorder=5)
    ax.set_xlabel("Cycle service level (%)")
    ax.set_ylabel("Safety stock (units)")
    ax.set_title("The cost of certainty rises steeply past ~95%", loc="left")
    st.pyplot(fig)
    plt.close(fig)

    st.markdown(
        "**So what:** lead-time variability moves safety stock more than demand does. "
        "Doubling lead-time sd from 6 to 12 days raises the 95% requirement by ~90%; "
        "a 10% demand uplift raises it ~10%. Watch schedule reliability weekly."
    )
    with st.expander("ASSUMPTIONS (every number, with source)"):
        st.markdown(
            """
| # | Assumption | Value | Source / reasoning |
|---|-----------|-------|--------------------|
| 1 | Mean demand | 10,000 units/mo (slider-adjustable) | Stated scale assumption; results scale linearly |
| 2 | Demand CV | from SARIMA 80% interval (~11%) | This project's forecast, `outputs/forecast.csv` |
| 3 | Lead time | Lognormal, mean 30 d, sd slider (base 6 d) | Asia→LA cycle; sd range spans normal ops → 2021 congestion (Sea-Intelligence reliability data) |
| 4 | Carrying rate | 25%/yr on $50 unit cost | Industry-standard 20–30% range, midpoint |
| 5 | Service metric | Cycle service level | Probability of no stockout per replenishment cycle |
| 6 | Runs | 20,000 | 99th-percentile quantile stable well under 1% |
"""
        )

# ---------------------------------------------------------------- tab 4
with tab4:
    st.markdown((ROOT / "PLANNERS_BRIEF.md").read_text(encoding="utf-8"))
