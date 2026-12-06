"""Daily spending models with one shape: `fit(dates, values)` then `predict(future_dates)`.

Baselines are plain Python so the app runs without numpy. SARIMA needs statsmodels;
the gradient-boosting model needs numpy and LightGBM (or XGBoost). All forecasts
are clipped at zero: spending is never negative.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from statistics import fmean

from finai.forecasting.calendar import features


class Naive:
    """Tomorrow looks like today."""

    name = "Naive"

    def fit(self, dates: Sequence[date], y: Sequence[float]) -> "Naive":
        self.last = y[-1] if y else 0.0
        return self

    def predict(self, future: Sequence[date]) -> list[float]:
        return [self.last for _ in future]


class SeasonalNaive:
    """Each day repeats the same weekday of the last week."""

    name = "Seasonal naive (weekly)"

    def fit(self, dates: Sequence[date], y: Sequence[float]) -> "SeasonalNaive":
        self.by_weekday = {d.weekday(): v for d, v in zip(dates[-7:], y[-7:], strict=True)}
        return self

    def predict(self, future: Sequence[date]) -> list[float]:
        return [self.by_weekday.get(d.weekday(), 0.0) for d in future]


class MovingAverage:
    """The mean of the last 28 days, flat."""

    name = "Moving average (28 days)"

    def __init__(self, window: int = 28) -> None:
        self.window = window

    def fit(self, dates: Sequence[date], y: Sequence[float]) -> "MovingAverage":
        self.level = fmean(y[-self.window :]) if y else 0.0
        return self

    def predict(self, future: Sequence[date]) -> list[float]:
        return [self.level for _ in future]


class MonthlyProfile:
    """Each day is the average of the same day of the month over the last three months.

    Fixed payments (rent on the 3rd, school fees on the 10th) land on their day, so the
    month-end total does not count a rent that is already paid.
    """

    name = "Monthly profile (3 months)"

    def __init__(self, months: int = 3) -> None:
        self.months = months

    def fit(self, dates: Sequence[date], y: Sequence[float]) -> "MonthlyProfile":
        self.values = dict(zip(dates, y, strict=True))
        self.end = dates[-1] if dates else date.today()
        return self

    def predict(self, future: Sequence[date]) -> list[float]:
        out = []
        for d in future:
            seen = []
            for back in range(1, self.months + 1):
                year, month = d.year, d.month - back
                while month < 1:
                    month += 12
                    year -= 1
                for day in (d.day, 30, 29, 28):
                    try:
                        past = date(year, month, day)
                        break
                    except ValueError:
                        continue
                if past <= self.end and past in self.values:
                    seen.append(self.values[past])
            out.append(fmean(seen) if seen else 0.0)
        return out


class Sarima:
    """SARIMA(1,0,1)(1,0,1)7 with a constant, on log(1 + spend)."""

    name = "SARIMA (1,0,1)(1,0,1)7"

    def fit(self, dates: Sequence[date], y: Sequence[float]) -> "Sarima":
        import numpy as np
        from statsmodels.tsa.statespace.sarimax import SARIMAX

        model = SARIMAX(np.log1p(np.asarray(y[-365:], dtype=float)), order=(1, 0, 1), seasonal_order=(1, 0, 1, 7),
                        trend="c", enforce_stationarity=False, enforce_invertibility=False)
        self.result = model.fit(disp=False, maxiter=60)
        return self

    def predict(self, future: Sequence[date]) -> list[float]:
        import numpy as np

        values = np.expm1(self.result.forecast(len(future)))
        return [max(0.0, float(v)) for v in values]


class Boosted:
    """Gradient-boosted trees on lags and calendar features, forecast one day at a time.

    Features: day of week, day of month, days to month end, payday window, Ramadan,
    days to Eid, and lags 1, 7, 14, 28 with 7- and 28-day means.
    """

    LAGS = (1, 7, 14, 28)

    def __init__(self, library: str = "lightgbm") -> None:
        self.library = library
        self.name = "LightGBM (lags + calendar)" if library == "lightgbm" else "XGBoost (lags + calendar)"

    def _row(self, d: date, history: list[float]) -> list[float]:
        lags = [history[-k] if len(history) >= k else 0.0 for k in self.LAGS]
        return [*features(d), *lags, fmean(history[-7:]), fmean(history[-28:])]

    def fit(self, dates: Sequence[date], y: Sequence[float]) -> "Boosted":
        import numpy as np

        history = list(y)
        X = [self._row(d, history[:i]) for i, d in enumerate(dates) if i >= 28]
        target = np.log1p(np.asarray(history[28:], dtype=float))
        if self.library == "lightgbm":
            from lightgbm import LGBMRegressor

            self.model = LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=15, min_child_samples=10,
                                       subsample=0.9, subsample_freq=1, random_state=13, verbose=-1)
        else:
            from xgboost import XGBRegressor

            self.model = XGBRegressor(n_estimators=300, learning_rate=0.05, max_depth=4, subsample=0.9, random_state=13)
        self.model.fit(np.asarray(X, dtype=float), target)
        self.history = history
        return self

    def predict(self, future: Sequence[date]) -> list[float]:
        import numpy as np

        history = list(self.history)
        out = []
        for d in future:
            value = float(np.expm1(self.model.predict(np.asarray([self._row(d, history)], dtype=float))[0]))
            value = max(0.0, value)
            out.append(value)
            history.append(value)
        return out


class ProphetModel:
    """Prophet with weekly and yearly seasonality, Ramadan and both Eids as holidays, and the
    payday window (first three days of the month) as an extra regressor, on log(1 + spend)."""

    name = "Prophet (holidays + payday)"

    def fit(self, dates: Sequence[date], y: Sequence[float]) -> "ProphetModel":
        import logging

        import numpy as np
        import pandas as pd
        from prophet import Prophet

        logging.getLogger("cmdstanpy").setLevel(logging.WARNING)
        frame = pd.DataFrame({"ds": pd.to_datetime(list(dates)), "y": np.log1p(np.asarray(y, dtype=float))})
        frame["payday"] = [1.0 if d.day <= 3 else 0.0 for d in dates]
        self.model = Prophet(weekly_seasonality=True, yearly_seasonality=len(dates) >= 365, daily_seasonality=False,
                             holidays=holiday_frame(), uncertainty_samples=0)
        self.model.add_regressor("payday")
        self.model.fit(frame)
        return self

    def predict(self, future: Sequence[date]) -> list[float]:
        import numpy as np
        import pandas as pd

        frame = pd.DataFrame({"ds": pd.to_datetime(list(future))})
        frame["payday"] = [1.0 if d.day <= 3 else 0.0 for d in future]
        values = np.expm1(self.model.predict(frame)["yhat"].to_numpy())
        return [max(0.0, float(v)) for v in values]


def holiday_frame():
    """Ramadan (each day) and the two Eids (with the days around them) for Prophet."""
    import pandas as pd

    from pakledger.generator import EID_UL_ADHA, EID_UL_FITR, RAMADAN

    rows = []
    for start, end in RAMADAN:
        rows += [{"holiday": "ramadan", "ds": start + timedelta(days=i), "lower_window": 0, "upper_window": 0}
                 for i in range((end - start).days + 1)]
    rows += [{"holiday": "eid_ul_fitr", "ds": d, "lower_window": -7, "upper_window": 2} for d in EID_UL_FITR]
    rows += [{"holiday": "eid_ul_adha", "ds": d, "lower_window": -7, "upper_window": 2} for d in EID_UL_ADHA]
    frame = pd.DataFrame(rows)
    frame["ds"] = pd.to_datetime(frame["ds"])
    return frame


BASELINES = (Naive, SeasonalNaive, MovingAverage, MonthlyProfile)


def candidates() -> list:
    """Every model that can run here: the baselines, then the ones whose libraries load."""
    import logging

    logging.getLogger("prophet.plot").setLevel(logging.CRITICAL)  # it only warns that plotly is missing
    out = [Naive(), SeasonalNaive(), MovingAverage(), MonthlyProfile()]
    for make, module in ((Sarima, "statsmodels"), (ProphetModel, "prophet"), (lambda: Boosted("lightgbm"), "lightgbm"),
                         (lambda: Boosted("xgboost"), "xgboost")):
        try:
            __import__(module)
            __import__("numpy")
        except Exception:  # not installed, or blocked by Smart App Control
            continue
        out.append(make())
    return out


def days_between(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]
