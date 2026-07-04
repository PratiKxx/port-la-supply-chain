# Deployment Checklist — target: live in under 30 minutes

## 0. What you need
- A GitHub account.
- Git installed (`git --version` to check).
- This folder as-is: `data/`, `outputs/`, and `figures/` are **committed on
  purpose** so the app deploys and runs with zero network calls or build steps.

## 1. Create the GitHub repo (~5 min)

```powershell
cd D:\Sambhav\port-la-dashboard
git init
git add .
git commit -m "Port of LA import supply chain dashboard"
```

Create an empty repo on github.com (suggested name:
`port-la-supply-chain`, public, no README — this folder has one), then:

```powershell
git remote add origin https://github.com/<YOUR_USERNAME>/port-la-supply-chain.git
git branch -M main
git push -u origin main
```

A `.gitignore` is included and already excludes `.venv/` and caches.
`data/raw/*.html` (~1.5 MB total) is kept — it is the audit trail.

## 2. Deploy on Streamlit Community Cloud (~10 min)

1. Go to https://share.streamlit.io and sign in with GitHub.
2. **Create app → Deploy a public app from GitHub.**
3. Repository: `<YOUR_USERNAME>/port-la-supply-chain`, branch `main`,
   main file path: `app.py`.
4. Click **Deploy**. First build takes ~3–5 minutes (it pip-installs
   `requirements.txt`). The app URL will be
   `https://<something>.streamlit.app` — put it at the top of the README
   and on your resume.

No secrets, environment variables, or API keys are required.

## 3. Optional: US Census API key (only if you extend the project)

The current pipeline scrapes portoflosangeles.org directly and needs no
key. If you add the Census trade-data fallback at scale
(`api.census.gov`), request a free key at
https://api.census.gov/data/key_signup.html and put it in
`.streamlit/secrets.toml` as `CENSUS_API_KEY = "..."` — keyless access is
fine below ~500 requests/day, so a resume project rarely needs one.

## 4. Monthly data refresh (~5 min, around mid-month)

The Port posts a new month roughly 2–3 weeks after month-end.

```powershell
cd D:\Sambhav\port-la-dashboard
.\.venv\Scripts\python.exe src\fetch_data.py     # pulls the new month
.\.venv\Scripts\python.exe src\eda.py            # refreshes charts
.\.venv\Scripts\python.exe src\forecast.py       # refits + new 12-mo forecast
.\.venv\Scripts\python.exe src\inventory_sim.py  # refreshes tradeoff outputs
git add data outputs figures
git commit -m "Data refresh: <month>"
git push
```

Streamlit Cloud redeploys automatically on push. Skim the backtest table
after each refresh: if SARIMA stops beating seasonal-naive, that is worth
a sentence in the planner brief, not a cover-up.

## 5. Local run (for interviews / demos)

```powershell
pip install -r requirements.txt
streamlit run app.py
```

Opens at http://localhost:8501. Total cold-start: ~2 minutes.
