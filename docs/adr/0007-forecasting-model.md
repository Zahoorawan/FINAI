# 7. Monthly profile for the month-end projection; boosted models stay in the backtest

Date: 2026-12-06. Status: accepted.

## Context

The Overview should say where the month's spending is heading, and later milestones (budget
warnings) build on the same number. The report plans naive, seasonal-naive and moving-average
baselines, SARIMA, Prophet and a gradient-boosted model with calendar features (payday, Ramadan,
Eid). We backtested all of them on PakLedger v2 with a rolling origin: 12 origins in the second
half of 2025, four personas, horizons of the next 7 days, the next 30 days and the month-end total
(`docs/results/forecasting.md`). We added one more baseline, the **monthly profile**: each future
day is the average of the same day of the month over the last three months, which captures rent,
bills and payday spending that fall on fixed dates.

| Horizon | Best (MASE) | Runner-up |
| --- | --- | --- |
| next 7 days | XGBoost 0.56 | LightGBM 0.64 |
| next 30 days | XGBoost 0.68 | LightGBM 0.70 |
| month-end total | Monthly profile 1.10 | LightGBM 1.16 |
| month-end by category | Monthly profile (all four categories) | XGBoost / moving average |

SARIMA was slowest and worst at the month-end.

Prophet was added once Smart App Control was turned off (weekly and yearly seasonality, Ramadan
and both Eids as holidays, payday as a regressor, fitted on log spending). It sits between SARIMA
and the boosted models at daily horizons (MASE 0.69 next 7 days, 0.72 next 30) and is far behind
at the month-end (1.68, against 1.10 for the monthly profile), with every category worse than the
monthly profile. With under two years of history its yearly term is barely identified, and it
took 81 s for the 48 fits. It changes nothing below.

## Decision

- `finai.forecasting.project_month` uses the monthly profile, falling back to the 28-day moving
  average when there are fewer than 84 days of history. Category projections use the same.
- The 80% interval comes from the model's own error on the last 28 days (refitted without them),
  widening with the square root of the days left. It covered 17 of 24 backtest month-ends (71%), a little under its nominal 80%.
- LightGBM and XGBoost stay in `finai.forecasting` and the backtest. They win at daily horizons,
  which the budget warnings of milestone 5 may use; switching the Overview to one is one line in
  `PREFERRED`.

## Consequences

- The projection needs no ML library and takes milliseconds, so the app works the same with only
  `requirements.txt`. Results are still cached on the exact history.
- An earlier backtest run (before the generator's last changes) had LightGBM narrowly ahead at the
  month-end; the two are within noise of each other. We chose the simpler, faster model the latest
  numbers favour.
- MASE near 1 at the month-end means the models only slightly beat "same as last month" on
  synthetic data whose month totals are steady by construction. Real ledgers will be noisier; the
  interval is shown so the number is not read as exact.
