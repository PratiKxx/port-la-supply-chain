# Data Provenance

Every number in this project traces back to the sources below. Nothing is
interpolated, simulated-as-if-real, or filled from memory.

## Primary dataset: Port of Los Angeles monthly container statistics

- **Source:** Port of Los Angeles official website, per-year container
  statistics pages:
  `https://www.portoflosangeles.org/business/statistics/container-statistics/historical-teu-statistics-<YEAR>`
  for YEAR = 2015 through 2026.
- **Pull date:** 2026-07-04 (all pages fetched live by `src/fetch_data.py`).
- **Coverage:** January 2015 through May 2026 — 137 consecutive months,
  verified gap-free by the fetch script (it fails loudly if any month is
  missing rather than filling it).
- **Fields kept:** `loaded_imports`, `loaded_exports`, `total_teus`
  (all in TEUs — twenty-foot equivalent units, the standard container count).
- **Raw evidence:** the exact HTML of every page as fetched is archived in
  `data/raw/pola_<YEAR>.html`, so the cleaned CSV (`data/pola_monthly.csv`)
  can be re-derived and audited offline.

### Transformations applied
1. Parsed the single statistics table on each page (`pandas.read_html`,
   matched on the "Loaded Imports" column header because table markup
   changed across years).
2. Dropped header rows and annual-total rows; kept only the 12 month rows.
3. Removed thousands separators and cast to numeric. TEU counts have
   fractional values (e.g. 441,763.05) because some container sizes convert
   to non-integer TEU equivalents — these are kept as published, not rounded.
4. Concatenated years, sorted by month, verified the date index is
   consecutive with no missing months.

No smoothing, no imputation, no outlier removal. The COVID surge and the
2025 tariff swings are left in the data on purpose — they are the story.

### Known gaps and caveats
- The series ends at **May 2026**, the latest month the Port had published
  at pull time. June 2026 onward is forecast, never presented as actual.
- The Port publishes calendar-month vessel activity; it does not restate
  history, but the current year-to-date page can lag by ~2–6 weeks.
- Loaded imports measure containers discharged at the port — a proxy for
  US import demand through San Pedro Bay, not a measure of any single
  importer's volume.

## Fallback sources (not needed this run)
The fetch hierarchy was: (1) portoflosangeles.org, (2) US Census Bureau
international trade API (`api.census.gov` — works keyless for low request
volumes; a free API key is required above ~500 requests/day per IP),
(3) knowledge-vintage constants clearly labeled as such. Source (1)
succeeded for every year, so (2) and (3) were never invoked and **no
knowledge-vintage numbers exist anywhere in this project's data**.

## Assumption constants (not data, sourced in-code)
Inventory-simulation assumptions (lead-time mean/sd, holding-cost rate,
unit cost) are stated with sources and reasoning in the ASSUMPTIONS block
at the top of `src/inventory_sim.py` and in `INTERVIEW_DEFENSE.md`.
