"""Pure, documented transformations of official series (no I/O)."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

PERIOD_PATTERNS = {
    "A": r"\d{4}",
    "Q": r"\d{4}-Q[1-4]",
    "M": r"\d{4}-(0[1-9]|1[0-2])",
    "D": r"\d{4}-\d{2}-\d{2}",
}
_PANDAS_FREQ = {"A": "Y", "Q": "Q", "M": "M", "D": "D"}


def period_to_timestamp(period: str, freq: str) -> pd.Timestamp:
    """Start date of an official period label ('2026-Q3' -> 2026-07-01, '2025' -> 2025-01-01)."""
    if not re.fullmatch(PERIOD_PATTERNS[freq], str(period)):
        raise ValueError(f"period {period!r} does not match frequency {freq}")
    if freq == "D":
        return pd.Timestamp(period)
    return pd.Period(period, freq=_PANDAS_FREQ[freq]).start_time


def period_end(period: str, freq: str) -> pd.Timestamp:
    """Last calendar day of an official period label."""
    if freq == "D":
        return pd.Timestamp(period)
    return pd.Period(period, freq=_PANDAS_FREQ[freq]).end_time.normalize()


def yoy_pct_change(s: pd.Series) -> pd.Series:
    """Percentage change versus the observation dated exactly one year earlier.

    Lags are matched by date (not by row position), so a missing observation produces
    a missing growth rate rather than a comparison with the wrong month.
    """
    s = s.sort_index()
    prior = s.reindex(s.index - pd.DateOffset(years=1))
    return pd.Series((s.to_numpy() / prior.to_numpy() - 1.0) * 100.0, index=s.index, name=s.name)


def trailing_sum(s: pd.Series, window: int = 12) -> pd.Series:
    """Sum over the last ``window`` calendar months; missing if any month in the window is absent."""
    s = s.sort_index()
    if s.empty:
        return s.copy()
    full = s.reindex(pd.date_range(s.index.min(), s.index.max(), freq="MS"))
    return full.rolling(window, min_periods=window).sum().reindex(s.index)


def usd_ron_cross(ron_per_eur: pd.Series, usd_per_eur: pd.Series) -> pd.DataFrame:
    """Daily USD/RON (lei per dollar) = (RON per EUR) / (USD per EUR).

    Only dates on which *both* ECB reference rates exist are used: no forward filling.
    """
    df = pd.concat({"eur_ron": ron_per_eur, "usd_eur": usd_per_eur}, axis=1, join="inner").dropna()
    df["usd_ron"] = df["eur_ron"] / df["usd_eur"]
    df.index.name = "date"
    return df.sort_index()


def monthly_average(daily: pd.DataFrame, as_of: pd.Timestamp, columns: list[str] | None = None) -> pd.DataFrame:
    """Arithmetic monthly mean of daily observations.

    A month is ``complete`` only once ``as_of`` is past its last calendar day; the current
    month is therefore flagged as month-to-date. USD/RON must be averaged from the daily
    cross rates (pass the ``usd_ron`` column), never as a ratio of monthly averages.
    """
    columns = columns or list(daily.columns)
    months = daily.index.to_period("M")
    grouped = daily[columns].groupby(months)
    out = grouped.mean()
    out["n_obs"] = grouped.size()
    month_end = out.index.to_timestamp(how="end").normalize()
    out["complete"] = pd.Timestamp(as_of).tz_localize(None).normalize() > month_end
    out.insert(0, "date", out.index.to_timestamp(how="start"))
    out.insert(0, "period", out.index.strftime("%Y-%m"))
    return out.reset_index(drop=True)


def rebase_to_first_common(df: pd.DataFrame, base: float = 100.0) -> pd.DataFrame:
    """Rebase every column to ``base`` at the first row where all columns are observed."""
    common = df.dropna()
    if common.empty:
        return df * np.nan
    return df / common.iloc[0] * base


def compare_overlap(a: pd.Series, b: pd.Series) -> dict:
    """Summary statistics comparing two series over their common index (used for HICP D1)."""
    joined = pd.concat({"a": a, "b": b}, axis=1, join="inner").dropna()
    diff = (joined["a"] - joined["b"]).round(6)
    return {
        "n_common": int(len(joined)),
        "n_identical": int((diff == 0).sum()),
        "max_abs_diff": float(diff.abs().max()) if len(diff) else float("nan"),
        "mean_abs_diff": float(diff.abs().mean()) if len(diff) else float("nan"),
        "first_common": joined.index.min(),
        "last_common": joined.index.max(),
    }
