"""
Phase 1 - Data acquisition: Port of Los Angeles monthly container statistics.

WHY THIS SOURCE: The Port of LA publishes official monthly TEU counts
(loaded imports, exports, empties) on portoflosangeles.org, one HTML page
per calendar year. This is the primary source - it is the port's own
operational data, not a third-party estimate, and it goes back decades.
We scrape the per-year "historical TEU statistics" pages rather than any
aggregator so every number in this project traces to a single official URL.

FALLBACK CHAIN (per project constraints):
  1. portoflosangeles.org per-year pages  <- this script
  2. US Census Bureau trade API           <- src/fetch_census_fallback.py
  3. Knowledge-vintage constants, labeled  <- only if both fail; none used

Raw HTML is saved to data/raw/ so the cleaned CSV can be re-derived and
audited without re-hitting the site.
"""

from __future__ import annotations

import io
import re
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

BASE = "https://www.portoflosangeles.org/business/statistics/container-statistics"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) portfolio-project"}

# WHY 2015: the project targets ~10 years of history. That spans one full
# pre-COVID baseline (2015-2019), the 2021-22 surge, the 2023 normalization,
# and the 2024-25 tariff-front-running period - enough cycles for annual
# seasonality estimation without dragging in the 2008-09 recession regime,
# which behaves differently and would bias the trend component.
START_YEAR = 2015

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
OUT_CSV = ROOT / "data" / "pola_monthly.csv"

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def fetch_year(year: int, session: requests.Session) -> str | None:
    """Fetch the HTML page for one year. Current year lives at the main
    container-statistics URL (year-to-date); past years have their own page."""
    urls = [
        f"{BASE}/historical-teu-statistics-{year}",
        BASE,  # current-year YTD page fallback
    ]
    for url in urls:
        try:
            r = session.get(url, headers=HEADERS, timeout=60)
        except requests.RequestException as e:
            print(f"  {year}: request failed for {url}: {e}")
            continue
        # Page titles changed over the years ("Container Statistics 2015" vs
        # "2024 Port of Los Angeles Container Statistics"), so accept either.
        if r.status_code == 200 and (
            f"Container Statistics {year}" in r.text
            or f"{year} Port of Los Angeles Container Statistics" in r.text
        ):
            print(f"  {year}: OK from {url}")
            return r.text
    print(f"  {year}: no page found")
    return None


def parse_year(html: str, year: int) -> pd.DataFrame:
    """Parse the statistics table. Table markup varies by year (newer pages
    have a summary attribute, older ones don't), so match on the one string
    every vintage shares: the 'Loaded Imports' column header."""
    tables = pd.read_html(io.StringIO(html), match="Loaded Imports")
    if not tables:
        raise ValueError(f"No statistics table found for {year}")
    t = tables[0]
    t.columns = [
        "month", "loaded_imports", "empty_imports", "total_imports",
        "loaded_exports", "empty_exports", "total_exports", "total_teus",
        "prior_year_change",
    ][: len(t.columns)]
    t = t[t["month"].isin(MONTHS)].copy()  # drop header + annual-total rows
    t["date"] = pd.to_datetime(
        t["month"].map(lambda m: f"{year}-{MONTHS.index(m) + 1:02d}-01")
    )
    for col in ["loaded_imports", "loaded_exports", "total_teus"]:
        t[col] = pd.to_numeric(
            t[col].astype(str).str.replace(",", "", regex=False), errors="coerce"
        )
    return t[["date", "loaded_imports", "loaded_exports", "total_teus"]]


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    frames = []
    current_year = date.today().year
    print(f"Fetching Port of LA container statistics {START_YEAR}-{current_year}")
    for year in range(START_YEAR, current_year + 1):
        html = fetch_year(year, session)
        if html is None:
            if year < current_year:
                print(f"FATAL: missing full year {year}; falling back is required.")
                return 1
            continue  # current year may simply not be posted yet
        (RAW_DIR / f"pola_{year}.html").write_text(html, encoding="utf-8")
        frames.append(parse_year(html, year))
        time.sleep(1)  # be polite to the port's web server

    df = pd.concat(frames).sort_values("date").reset_index(drop=True)
    df = df.dropna(subset=["loaded_imports"])

    # Integrity check: months must be consecutive - a silent gap would
    # corrupt the SARIMA seasonal indexing (constraint: no undocumented gaps).
    expected = pd.date_range(df["date"].min(), df["date"].max(), freq="MS")
    missing = expected.difference(df["date"])
    if len(missing) > 0:
        print(f"FATAL: missing months in series: {[str(m.date()) for m in missing]}")
        return 1

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_CSV, index=False)
    print(f"\nWrote {len(df)} months to {OUT_CSV}")
    print(f"Range: {df['date'].min().date()} to {df['date'].max().date()}")
    print(df.tail(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
