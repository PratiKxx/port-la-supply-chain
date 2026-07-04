# Port of LA Import Supply Chain Dashboard

Demand forecasting and safety-stock analysis built on **official Port of
Los Angeles monthly container statistics** (137 months, Jan 2015 – May 2026,
scraped live from portoflosangeles.org — no fabricated data, see
[DATA_PROVENANCE.md](DATA_PROVENANCE.md)).

**What it does:**
1. **Pipeline** — scrapes and audits 11+ years of monthly loaded-import
   TEUs ([src/fetch_data.py](src/fetch_data.py)).
2. **Forecast** — SARIMA selected by statistical tests + AIC grid search,
   backtested rolling-origin against a seasonal-naive baseline
   (SARIMA MAPE 7.2% vs 8.4%) ([src/forecast.py](src/forecast.py)).
3. **Inventory policy** — 20,000-run Monte Carlo of demand during a
   lognormal ocean lead time → service-level vs. safety-stock tradeoff
   ([src/inventory_sim.py](src/inventory_sim.py)).
4. **Dashboard** — Streamlit app with a live simulator and a one-page
   planner brief ([app.py](app.py)).

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

Data and model outputs ship with the repo, so the app runs immediately.
To rebuild everything from the source website:

```bash
python src/fetch_data.py && python src/eda.py && python src/forecast.py && python src/inventory_sim.py
```

## Key files

| File | What it is |
|---|---|
| [PLANNERS_BRIEF.md](PLANNERS_BRIEF.md) | One-page recommendation, written for a demand planner |
| [INTERVIEW_DEFENSE.md](INTERVIEW_DEFENSE.md) | The 15 hardest questions about this project, answered |
| [DATA_PROVENANCE.md](DATA_PROVENANCE.md) | Where every number comes from |
| [DEPLOY.md](DEPLOY.md) | 30-minute deployment checklist |
| `outputs/backtest.csv` | Rolling-origin backtest vs. seasonal-naive |
| `outputs/sarima_grid.csv` | The full AIC model search, auditable |
| `data/raw/` | Exact HTML of every source page as fetched |

## Headline findings

- Imports ran **5.38M loaded TEUs over the trailing year** — near record,
  but shaped by tariff timing (2024 pull-forward, May-2025 air pocket),
  not steady growth.
- Next 12 months forecast **~3% softer than the trailing year**, with wide,
  honest intervals (±18% at 80%).
- **Lead-time variability beats demand variability** as a safety-stock
  driver: doubling lead-time sd raises the 95%-service requirement ~90%;
  a 10% demand uplift raises it ~10%.
