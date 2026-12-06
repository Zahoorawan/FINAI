# Spending forecasts

Data: PakLedger v2, four personas, seed 1, 2024-01-01 to 2025-12-31. Spending is every debit in an expense category (transfers between own accounts and cash withdrawals are not spending).

Rolling-origin backtest: 12 origins (the 1st and 15th of July to December 2025). At each origin every model is fitted on all earlier days and forecasts the next 31. MASE compares with the in-sample error of the weekly seasonal naive (daily horizons) or of last month's total (month-end); below 1 is better than that reference. Regenerate with `python -m finai.evaluation forecasting`.

## Total spending

| Horizon | Model | MAE (PKR) | RMSE (PKR) | sMAPE | MASE | Fit and predict, all runs (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| next 7 days (daily) | Naive | 4,734 | 9,074 | 105.0% | 0.811 | 0.0 |
| next 7 days (daily) | Seasonal naive (weekly) | 5,601 | 14,010 | 110.0% | 1.094 | 0.0 |
| next 7 days (daily) | Moving average (28 days) | 4,675 | 8,646 | 95.6% | 0.867 | 0.0 |
| next 7 days (daily) | Monthly profile (3 months) | 3,027 | 7,136 | 83.1% | 0.573 | 0.1 |
| next 7 days (daily) | SARIMA (1,0,1)(1,0,1)7 | 4,372 | 9,299 | 111.0% | 0.760 | 112.3 |
| next 7 days (daily) | Prophet (holidays + payday) | 3,921 | 8,267 | 107.5% | 0.689 | 81.1 |
| next 7 days (daily) | LightGBM (lags + calendar) | 3,591 | 7,672 | 104.6% | 0.640 | 30.7 |
| next 7 days (daily) | **XGBoost (lags + calendar)** | 3,074 | 6,745 | 98.0% | **0.558** | 46.6 |
| next 30 days (daily) | Naive | 4,398 | 10,919 | 108.3% | 0.854 | 0.0 |
| next 30 days (daily) | Seasonal naive (weekly) | 5,346 | 16,150 | 112.1% | 1.169 | 0.0 |
| next 30 days (daily) | Moving average (28 days) | 4,369 | 10,567 | 98.7% | 0.916 | 0.0 |
| next 30 days (daily) | Monthly profile (3 months) | 3,811 | 11,291 | 92.4% | 0.849 | 0.1 |
| next 30 days (daily) | SARIMA (1,0,1)(1,0,1)7 | 3,783 | 10,979 | 111.6% | 0.749 | 112.3 |
| next 30 days (daily) | Prophet (holidays + payday) | 3,623 | 10,672 | 111.6% | 0.720 | 81.1 |
| next 30 days (daily) | LightGBM (lags + calendar) | 3,448 | 10,383 | 104.3% | 0.697 | 30.7 |
| next 30 days (daily) | **XGBoost (lags + calendar)** | 3,290 | 10,137 | 103.2% | **0.675** | 46.6 |
| month-end total | Naive | 65,043 | 82,887 | 65.9% | 1.650 | 0.0 |
| month-end total | Seasonal naive (weekly) | 82,432 | 163,458 | 48.7% | 2.410 | 0.0 |
| month-end total | Moving average (28 days) | 49,721 | 63,599 | 39.0% | 1.410 | 0.0 |
| month-end total | **Monthly profile (3 months)** | 37,940 | 52,631 | 34.1% | **1.099** | 0.1 |
| month-end total | SARIMA (1,0,1)(1,0,1)7 | 76,588 | 96,086 | 81.1% | 1.971 | 112.3 |
| month-end total | Prophet (holidays + payday) | 63,594 | 84,107 | 63.9% | 1.678 | 81.1 |
| month-end total | LightGBM (lags + calendar) | 40,892 | 61,222 | 36.5% | 1.158 | 30.7 |
| month-end total | XGBoost (lags + calendar) | 42,999 | 64,302 | 39.7% | 1.221 | 46.6 |

Best by MASE: next 7 days (daily): **XGBoost (lags + calendar)**; next 30 days (daily): **XGBoost (lags + calendar)**; month-end total: **Monthly profile (3 months)**.

Prophet uses weekly and yearly seasonality, Ramadan and both Eids as holidays and the payday window as a regressor.

## Month-end total by category

| Category | Naive | Seasonal naive (weekly) | Moving average (28 days) | Monthly profile (3 months) | SARIMA (1,0,1)(1,0,1)7 | Prophet (holidays + payday) | LightGBM (lags + calendar) | XGBoost (lags + calendar) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| groceries | 8.364 | 3.126 | 2.204 | **1.716** | 6.127 | 5.124 | 3.077 | 2.536 |
| dining | 3.954 | 1.840 | 0.755 | **0.498** | 3.603 | 3.487 | 1.899 | 1.670 |
| transport | 23.428 | 9.921 | 3.696 | **1.953** | 16.630 | 16.128 | 9.359 | 8.759 |
| utilities | 18.018 | 11.050 | 2.550 | **0.529** | 4.221 | 4.235 | 0.900 | 0.804 |

Cells are MASE (lower is better).

## The app's projection

The Overview projects month-end spending with the first available model of Monthly profile (3 months), Moving average (28 days), and an 80% interval from the model's error on the last 28 days. On the 15th of each month in the backtest the actual month total fell inside the interval 17 of 24 times (71%).

![Projected month-end for one persona and month](forecasting.png)

## Caveats

- PakLedger spending is generated from monthly budgets, so its month totals are steadier than a real person's; real ledgers will show larger errors. The ranking of models is the useful part.
- Daily spending is lumpy (rent and school fees fall on fixed days), which is why the daily MASE values sit near 1 for every model while month totals are forecast far better.
