"""Validation of retrieved source series before they replace last-known-good data."""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone

import pandas as pd

from config import COVERAGE_REQUIRED_FROM, STALENESS_DAYS, SeriesSpec
from src.transformations import PERIOD_PATTERNS, period_end

REQUIRED_COLUMNS = ["period", "date", "value", "status"]
MIN_RETAINED_SHARE = 0.9  # a refreshed series must keep >= 90 % of the previous observation count


def naive_utc(ts) -> pd.Timestamp:
    """Timezone-naive UTC timestamp (observation dates are stored without timezone)."""
    ts = pd.Timestamp(ts)
    return ts.tz_convert("UTC").tz_localize(None) if ts.tzinfo else ts


def check_eurostat_dimensions(payload: dict, spec: SeriesSpec) -> list[str]:
    """Confirm the response is exactly one series whose labels match the intended definition."""
    errors = []
    dims, sizes = payload.get("id", []), payload.get("size", [])
    for dim, size in zip(dims, sizes):
        if dim != "time" and size != 1:
            errors.append(f"dimension '{dim}' is not filtered to a single code ({size} codes)")
    geo = list(payload.get("dimension", {}).get("geo", {}).get("category", {}).get("index", {}))
    if geo != [spec.filters.get("geo")]:
        errors.append(f"geography {geo} != requested {spec.filters.get('geo')}")
    for dim, code in spec.filters.items():
        got = list(payload.get("dimension", {}).get(dim, {}).get("category", {}).get("index", {}))
        if got != [code]:
            errors.append(f"dimension '{dim}' returned codes {got}, expected ['{code}']")
    labels = {}
    for dim in dims:
        if dim != "time":
            labels[dim] = next(iter(payload["dimension"][dim]["category"].get("label", {}).values()), "")
    for dim, expected in spec.expected_labels.items():
        if expected.lower() not in labels.get(dim, "").lower():
            errors.append(f"dimension '{dim}' label {labels.get(dim)!r} does not match expected {expected!r}")
    return errors


def check_ecb_dimensions(raw: pd.DataFrame, spec: SeriesSpec) -> list[str]:
    errors = []
    for col, expected in spec.expected_labels.items():
        if col not in raw.columns:
            errors.append(f"column {col} missing from ECB response")
            continue
        got = set(raw[col].astype(str).unique())
        if got != {expected}:
            errors.append(f"{col} values {sorted(got)} != expected {expected!r}")
    return errors


def validate_series(
    df: pd.DataFrame,
    spec: SeriesSpec,
    previous: pd.DataFrame | None = None,
    now: datetime | None = None,
) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Any error means the new data must not replace the old."""
    errors: list[str] = []
    warnings: list[str] = []
    now = now or datetime.now(timezone.utc)

    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        return [f"missing columns {missing_cols}"], warnings
    if df.empty:
        return ["no observations returned"], warnings

    bad_periods = [p for p in df["period"] if not re.fullmatch(PERIOD_PATTERNS[spec.freq], str(p))]
    if bad_periods:
        errors.append(f"periods inconsistent with frequency {spec.freq}: {bad_periods[:5]}")
    dups = df.loc[df["period"].duplicated(keep=False), "period"].unique().tolist()
    if dups:
        errors.append(f"duplicate observations for periods {dups[:5]}")
    if not df["date"].is_monotonic_increasing:
        errors.append("observations are not in chronological order")
    vals = pd.to_numeric(df["value"], errors="coerce")
    nonfinite = df.loc[~vals.map(lambda v: isinstance(v, float) and math.isfinite(v)), "period"].tolist()
    if nonfinite:
        errors.append(f"non-numeric or non-finite values at {nonfinite[:5]}")
    lo, hi = spec.bounds
    out_of_range = df.loc[(vals < lo) | (vals > hi), "period"].tolist()
    if out_of_range:
        errors.append(f"values outside plausible range [{lo}, {hi}] at {out_of_range[:5]}")
    if errors:
        return errors, warnings

    first_date = df["date"].iloc[0]
    if first_date > pd.Timestamp(COVERAGE_REQUIRED_FROM):
        errors.append(f"history starts {df['period'].iloc[0]}, after required {COVERAGE_REQUIRED_FROM}")

    if previous is not None and not previous.empty:
        if len(df) < MIN_RETAINED_SHARE * len(previous):
            errors.append(f"response has {len(df)} observations vs {len(previous)} previously "
                          "(possible truncated response)")
        if df["date"].iloc[-1] < previous["date"].iloc[-1]:
            errors.append(f"latest observation {df['period'].iloc[-1]} is older than previously stored "
                          f"{previous['period'].iloc[-1]}")

    # Internal gaps: reported, kept as gaps (never interpolated).
    if spec.freq in ("M", "Q", "A"):
        alias = {"M": "M", "Q": "Q", "A": "Y"}[spec.freq]
        expected = pd.period_range(df["period"].iloc[0], df["period"].iloc[-1], freq=alias)
        expected_labels = {str(p) if spec.freq != "Q" else f"{p.year}-Q{p.quarter}" for p in expected}
        gaps = sorted(expected_labels - set(df["period"]))
        if gaps:
            warnings.append(f"{len(gaps)} missing periods inside the series: {gaps[:6]}")

    age_days = (naive_utc(now) - period_end(df["period"].iloc[-1], spec.freq)).days
    if age_days > STALENESS_DAYS[spec.freq]:
        warnings.append(f"latest observation {df['period'].iloc[-1]} ended {age_days} days ago "
                        f"(threshold {STALENESS_DAYS[spec.freq]})")
    return errors, warnings
