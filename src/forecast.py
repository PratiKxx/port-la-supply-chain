"""
Phase 3 - SARIMA forecast of Port of LA loaded imports.

WHY SARIMA (and not Prophet or an ML model): the series is a single
monthly seasonal series with 137 observations. SARIMA handles exactly
this shape, gives honest prediction intervals from a stated statistical
model, installs from statsmodels with no compiled extras, and every
parameter can be explained to a hiring manager in one sentence. Prophet
adds a dependency tree and, on 11 years of monthly data, mostly re-learns
what SARIMA already captures. With ~137 points, deep learning is out.

HOW THE ORDER IS CHOSEN (the defensible way, mirroring auto.arima):
1. Differencing orders (d, D) are chosen by STATISTICAL TESTS, not AIC -
   AIC values are not comparable across different differencing because
   the model likelihoods are computed on different transformed series.
   - D (seasonal): decided by seasonal strength (Hyndman's F_s measure
     from an STL fit). F_s > 0.64 is the standard auto.arima threshold.
   - d (regular): KPSS test on the seasonally-differenced series -
     difference until the null of stationarity is no longer rejected.
2. With d, D fixed, (p, q, P, Q) are chosen by an AIC grid search over
   p,q in {0,1,2} and P,Q in {0,1}. The full grid is saved to
   outputs/sarima_grid.csv so the search is auditable - we show the
   search, not just the winner.

BACKTEST: rolling-origin, one-month-ahead, over the final 12 months.
The model is refit at every origin using only data available at that
time - no leakage. The comparison baseline is seasonal-naive
(forecast = same month last year), the standard "did the model earn its
complexity" test. If SARIMA loses, we say so in the outputs.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.seasonal import STL
from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.tsa.stattools import kpss

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "outputs"
FIG_DIR = ROOT / "figures"

warnings.filterwarnings("ignore")  # SARIMAX convergence chatter during grid search


def load_series() -> pd.Series:
    df = pd.read_csv(ROOT / "data" / "pola_monthly.csv", parse_dates=["date"])
    return df.set_index("date")["loaded_imports"].asfreq("MS")


def choose_differencing(s: pd.Series) -> tuple[int, int, dict]:
    """Pick (d, D) by tests, not AIC - see module docstring."""
    stl = STL(s, period=12, robust=True).fit()
    # Hyndman's seasonal strength: 1 - Var(resid)/Var(seasonal + resid)
    f_s = max(0.0, 1 - np.var(stl.resid) / np.var(stl.seasonal + stl.resid))
    D = 1 if f_s > 0.64 else 0

    work = s.diff(12).dropna() if D else s.copy()
    d = 0
    kpss_stats = []
    while d <= 2:
        stat, pval, *_ = kpss(work, regression="c", nlags="auto")
        kpss_stats.append((d, round(stat, 3), round(pval, 3)))
        if pval >= 0.05:  # cannot reject stationarity -> stop differencing
            break
        work = work.diff().dropna()
        d += 1
    return d, D, {"seasonal_strength": round(f_s, 3), "kpss": kpss_stats}


def grid_search(s: pd.Series, d: int, D: int) -> pd.DataFrame:
    rows = []
    for p in range(3):
        for q in range(3):
            for P in range(2):
                for Q in range(2):
                    try:
                        res = SARIMAX(
                            s, order=(p, d, q), seasonal_order=(P, D, Q, 12),
                            enforce_stationarity=False, enforce_invertibility=False,
                        ).fit(disp=False)
                        rows.append({"p": p, "d": d, "q": q, "P": P, "D": D, "Q": Q,
                                     "aic": res.aic, "converged": res.mle_retvals.get("converged", True)})
                    except Exception:
                        rows.append({"p": p, "d": d, "q": q, "P": P, "D": D, "Q": Q,
                                     "aic": np.inf, "converged": False})
    grid = pd.DataFrame(rows).sort_values("aic").reset_index(drop=True)
    grid.to_csv(OUT_DIR / "sarima_grid.csv", index=False)
    return grid


def fit(s: pd.Series, order, seasonal_order):
    return SARIMAX(
        s, order=order, seasonal_order=seasonal_order,
        enforce_stationarity=False, enforce_invertibility=False,
    ).fit(disp=False)


def backtest(s: pd.Series, order, seasonal_order, n_origins: int = 12) -> pd.DataFrame:
    """Rolling-origin, 1-month-ahead. Refit at each origin; compare to
    seasonal-naive (same month last year)."""
    rows = []
    for i in range(n_origins, 0, -1):
        train = s.iloc[:-i]
        target_date = s.index[-i]
        actual = s.iloc[-i]
        sarima_fc = float(fit(train, order, seasonal_order).forecast(1).iloc[0])
        snaive_fc = float(s.loc[target_date - pd.DateOffset(months=12)])
        rows.append({
            "month": target_date.strftime("%Y-%m"),
            "actual": round(actual),
            "sarima": round(sarima_fc),
            "seasonal_naive": round(snaive_fc),
            "sarima_ape_pct": round(abs(sarima_fc - actual) / actual * 100, 1),
            "snaive_ape_pct": round(abs(snaive_fc - actual) / actual * 100, 1),
        })
    bt = pd.DataFrame(rows)
    bt.to_csv(OUT_DIR / "backtest.csv", index=False)
    return bt


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    FIG_DIR.mkdir(exist_ok=True)
    s = load_series()

    print("=== Step 1: differencing orders by statistical test ===")
    d, D, diag = choose_differencing(s)
    print(f"Seasonal strength F_s = {diag['seasonal_strength']} "
          f"(>0.64 -> seasonal differencing) -> D = {D}")
    print(f"KPSS ladder (d, stat, p-value): {diag['kpss']} -> d = {d}")

    print("\n=== Step 2: AIC grid search over (p,q,P,Q), 36 candidates ===")
    grid = grid_search(s, d, D)
    print(grid.head(10).to_string(index=False))
    best = grid.iloc[0]
    order = (int(best.p), int(best.d), int(best.q))
    seasonal_order = (int(best.P), int(best.D), int(best.Q), 12)
    print(f"\nSelected: SARIMA{order}x{seasonal_order}  AIC={best.aic:.1f}")

    print("\n=== Step 3: rolling-origin backtest, last 12 months ===")
    bt = backtest(s, order, seasonal_order)
    print(bt.to_string(index=False))
    mape_sarima = bt.sarima_ape_pct.mean()
    mape_snaive = bt.snaive_ape_pct.mean()
    verdict = ("SARIMA BEATS seasonal-naive" if mape_sarima < mape_snaive
               else "SARIMA DOES NOT beat seasonal-naive - report this honestly")
    print(f"\nMAPE  SARIMA: {mape_sarima:.1f}%   seasonal-naive: {mape_snaive:.1f}%   -> {verdict}")

    print("\n=== Step 4: final fit + 12-month forecast ===")
    res = fit(s, order, seasonal_order)
    lb_p = float(acorr_ljungbox(res.resid[res.loglikelihood_burn:], lags=[12]).lb_pvalue.iloc[0])
    print(f"Ljung-Box p-value at lag 12 on residuals: {lb_p:.3f} "
          f"({'no leftover autocorrelation' if lb_p > 0.05 else 'residuals still autocorrelated - noted'})")

    fc = res.get_forecast(12)
    ci80 = fc.conf_int(alpha=0.20)
    ci95 = fc.conf_int(alpha=0.05)
    out = pd.DataFrame({
        "date": fc.predicted_mean.index,
        "forecast": fc.predicted_mean.values,
        "lo80": ci80.iloc[:, 0].values, "hi80": ci80.iloc[:, 1].values,
        "lo95": ci95.iloc[:, 0].values, "hi95": ci95.iloc[:, 1].values,
    }).round(0)
    out.to_csv(OUT_DIR / "forecast.csv", index=False)

    with open(OUT_DIR / "model_summary.txt", "w") as f:
        f.write(f"SARIMA{order}x{seasonal_order}\n")
        f.write(f"Selected by: D from seasonal strength ({diag['seasonal_strength']}), "
                f"d from KPSS ladder {diag['kpss']}, (p,q,P,Q) by AIC grid (see sarima_grid.csv)\n")
        f.write(f"AIC: {best.aic:.1f}\nLjung-Box lag-12 p: {lb_p:.3f}\n")
        f.write(f"Backtest MAPE (12 rolling origins, 1-step): SARIMA {mape_sarima:.1f}% "
                f"vs seasonal-naive {mape_snaive:.1f}%\n{verdict}\n")
        f.write(str(res.summary()))

    # Chart: last 4 years of history + forecast with both interval bands
    fig, ax = plt.subplots(figsize=(12, 6))
    hist = s.iloc[-48:]
    ax.plot(hist.index, hist.values / 1000, lw=1.8, color="#1a5276", label="Actual")
    ax.plot(out.date, out.forecast / 1000, lw=1.8, color="#c0392b", ls="--", label="Forecast")
    ax.fill_between(out.date, out.lo95 / 1000, out.hi95 / 1000, color="#c0392b", alpha=0.12,
                    label="95% interval")
    ax.fill_between(out.date, out.lo80 / 1000, out.hi80 / 1000, color="#c0392b", alpha=0.25,
                    label="80% interval")
    ax.set_title(
        "Next 12 months: loaded imports expected to hold near current levels\n"
        f"SARIMA{order}x{seasonal_order} forecast with 80% / 95% intervals",
        fontsize=13, loc="left",
    )
    ax.set_ylabel("Loaded imports (thousand TEUs)")
    ax.legend(loc="upper left", fontsize=9)
    fig.text(
        0.01, 0.01,
        "So what: plan to the interval, not the line - the 80% band is what safety stock must absorb.",
        fontsize=9, style="italic",
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(FIG_DIR / "04_forecast.png", dpi=150)
    plt.close(fig)

    print(f"\nForecast (next 12 months):")
    print(out.assign(date=out.date.dt.strftime("%Y-%m")).to_string(index=False))
    print(f"\nWrote outputs/forecast.csv, outputs/backtest.csv, outputs/sarima_grid.csv,")
    print(f"outputs/model_summary.txt, figures/04_forecast.png")


if __name__ == "__main__":
    main()
