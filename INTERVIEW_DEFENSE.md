# Interview Defense — the 15 hardest questions, answered

*First-person answers, 3–5 sentences each, for Supply Chain Analyst /
Strategy & Ops interviews (AMD, Applied Materials, Google Supply Chain PM).*

### 1. Why SARIMA and not Prophet?

I had 137 monthly observations of one seasonal series — exactly the shape
SARIMA was built for. Prophet's advantages (multiple seasonalities, holiday
effects, many series, analysts who don't want to pick orders) don't apply
to monthly port data with a single annual cycle. Prophet also drags in a
heavier dependency stack, which matters for a Streamlit Cloud deployment,
and its default uncertainty intervals only sample trend uncertainty, so
they're less honest than SARIMA's model-based intervals. I kept Prophet
out rather than "optional" because a comparison I can't defend line-by-line
weakens the project instead of strengthening it.

### 2. Why SARIMA(2,1,2)(1,0,1,12) specifically?

I didn't hand-pick it — I fixed the differencing orders with statistical
tests first, then let an AIC grid search over 36 candidate (p,q,P,Q)
combinations choose the rest, and the full grid is saved in
`outputs/sarima_grid.csv` so anyone can audit the search. The KPSS test
said the level series isn't stationary but its first difference is, giving
d=1. The winner beat the runner-up by ~3.6 AIC points, and the Ljung-Box
test on its residuals (p=0.61 at lag 12) shows no autocorrelation left —
the model extracted the signal that was there.

### 3. You claim annual seasonality — why no seasonal differencing (D=0)?

Because the data said the seasonality, while real, is not strong enough to
warrant it: Hyndman's seasonal-strength statistic came out at 0.39, well
under the 0.64 threshold auto.arima uses for seasonal differencing. The
shocks of 2020–2025 dominate the variance, so forcing D=1 would have thrown
away information to remove a pattern the seasonal AR and MA terms capture
more gently. This is also why my forecast's seasonal swing is muted relative
to a textbook year — the model has learned that recent years' "seasonality"
was partly policy timing, not just peak season.

### 4. SARIMA's MAPE is 7.2% vs 8.4% for seasonal-naive. Why not just use seasonal-naive?

A 1.2-point MAPE gap understates the practical difference, because
seasonal-naive fails worst exactly when planning matters most: it missed by
21% in May 2026 and 15% in January 2026, since it mechanically repeats
last year's tariff distortions. SARIMA's errors are not only smaller on
average but more evenly distributed, which is what you want feeding a
safety-stock calculation. That said, I keep seasonal-naive in every
backtest as the floor — if the model ever stops beating it, that's the
signal to retire the model, and I'd rather discover that in a backtest
table than in a stockout.

### 5. Why lognormal lead times?

Three reasons. Lead times physically can't be negative, and a normal
distribution with mean 30 and sd 12 (my congestion scenario) would put
~1% of probability below zero. Delays are asymmetric — a vessel can be
three weeks late (port queue, blank sailing, customs hold) but never three
weeks early, and the lognormal's right skew matches that. And it's the
standard choice in the inventory literature for transport lead times, so
I'm not defending an exotic assumption, just parameterizing a conventional
one with my own mean and sd.

### 6. Where did lead-time mean 30 days and sd 6 days come from?

The 30-day mean is a stated assumption for an Asia-to-LA door-to-dock
cycle: 14–20 days of ocean transit plus origin dwell, discharge, and
terminal dwell. The sd of 6 days (CV 0.2) represents a normal operating
year, anchored on published transpacific schedule-reliability figures that
have swung between roughly 30% and 90% on-time since 2020. Because this is
the assumption I'm least able to source precisely, I made it a slider in
the dashboard from 2 to 15 days — the point of the simulator is that the
conclusion ("watch lead-time variability more than demand") holds across
the whole range.

### 7. Why cycle service level instead of fill rate?

Cycle service level — the probability of not stocking out in a
replenishment cycle — is what the quantile of the demand-during-lead-time
distribution directly gives you, so the Monte Carlo maps to it without
extra assumptions. Fill rate (fraction of demand served) is often the
better business metric, but computing it honestly requires modeling
backorder behavior and order sizes, which would add assumptions I can't
source. In an interview I'd say: I chose the metric my data could support,
and I'd switch to fill rate the day I had real order-line data.

### 8. Port-level TEUs aren't a company's demand. Why is this a valid proxy?

It isn't a company's demand, and the project doesn't pretend it is — the
port series drives the *uncertainty structure*, not the demand level. The
importer's mean demand (10,000 units/month) is an explicit scale assumption,
while the demand CV comes from the port forecast's interval width, on the
logic that an importer's replenishment flow through LA inherits the
macro-level volatility of the trade lane. For a real client I'd swap in
their POS or shipment history in one line of code; the pipeline,
simulation, and tradeoff logic are unchanged.

### 9. What breaks this model?

Policy discontinuities — the model extrapolates patterns, and a new tariff
with a future effective date creates a pull-forward surge and an air pocket
that no univariate model anticipates. It also has no notion of capacity:
a port strike, a Panama-style canal constraint, or carrier blank sailings
change volumes for supply reasons, not demand reasons. That's why the
planner brief defines explicit triggers (tariff announcements, schedule
reliability, two months outside the 80% band) instead of promising the
forecast will hold — the model's job is to be a good baseline and to fail
loudly.

### 10. Your training window includes COVID. Doesn't that distort the fit?

It widens the prediction intervals, and I kept it deliberately, because
2020–2022 is real information about how violent this series can get — the
safety-stock tab exists precisely because of that tail. Truncating to
post-2022 data would leave ~40 observations, too few to estimate seasonal
terms reliably, and would quietly assume shocks like that can't recur.
The cost is a wider 80% band; I'd rather hand a planner honest-but-wide
intervals than narrow ones built by amputating the ugly years.

### 11. Deriving demand CV from the forecast interval — justify that.

The 1-step forecast interval width is the model's own estimate of one
month of unexplained variability, which is exactly what safety stock has
to absorb — variation you couldn't predict. Over a 30-day lead-time window
that forecast error is persistent (if the month surprises high, it
surprises high for the whole window), so I model it as a shift in the
demand rate rather than independent daily noise, which would wrongly
average out. It also creates a live link between the two halves of the
project: when the forecast gets more uncertain, the simulator's safety
stock rises automatically.

### 12. Why Monte Carlo instead of the textbook safety-stock formula?

The closed-form formula (z × √(L·σ_D² + D²·σ_L²)) assumes demand during
lead time is normal, and with lognormal lead times it isn't — the formula
understates the 99th percentile, which is the tail you're buying insurance
against. Monte Carlo with 20,000 draws costs milliseconds and gets the tail
right, and it lets the dashboard recompute live when a slider moves. The
dollar figures use a 25%/year carrying rate on a $50 unit cost — the
20–30% range is the standard planning convention for capital, warehousing,
obsolescence, and insurance, and both are labeled assumptions that scale
the answer linearly without changing its shape.

### 13. What would you do with three more months?

First, replace the demand proxy with a real importer-level series (retail
import orders or a partner's shipment data) and validate that the CV link
holds. Second, add exogenous regressors — announced tariff effective dates
and schedule-reliability indices — as a SARIMAX layer, and test whether
they cut the backtest MAPE below 6%. Third, extend the backtest to
3-month-ahead horizons, because a planner locks purchase orders a quarter
out, and 1-step accuracy flatters any model.

### 14. Where is the data weakest?

The inventory side. The port volume data is official and monthly back to
2015 — that half is solid. But lead-time variability (sd 6 days) is a
reasoned assumption anchored on industry reliability statistics, not on a
carrier-level transit dataset, and mean demand is a stated scale parameter.
I mitigated both the honest way: they're sliders, the conclusions hold
across the entire slider range, and every assumption is labeled with its
source in one block rather than buried in code.

### 15. How does this map to semiconductor supply chains (AMD / Applied Materials)?

The structure transfers one-to-one; the parameters get harsher. AMD's
problem is demand-during-lead-time with 20+ week wafer lead times and
demand uncertainty from hyperscaler order timing — same DDLT quantile
logic, longer L, fatter tails, and service measured against customer
commit dates. Applied Materials lives on the other side: its tools ship
with long, variable logistics lead times into fabs where a stockout stops
a billion-dollar line — that's the "when 99% service is worth it" branch
of my tradeoff curve. And the tariff front-running I found in the port
data is the same pull-forward dynamic semis saw with export-control
deadlines: policy dates, not consumption, moving order books — which is
why my triggers watch announcements, not just actuals.
