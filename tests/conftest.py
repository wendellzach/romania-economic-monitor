"""Shared test setup. Synthetic fixtures defined here are used only inside automated tests."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def make_series(periods, values, freq="M", status=None):
    """Synthetic tidy series (period, date, value, status) for unit tests only."""
    from src.transformations import period_to_timestamp
    return pd.DataFrame({
        "period": list(periods),
        "date": [period_to_timestamp(p, freq) for p in periods],
        "value": [float(v) for v in values],
        "status": status or [""] * len(periods),
    })


def monthly_periods(start: str, n: int) -> list[str]:
    return [str(p) for p in pd.period_range(start, periods=n, freq="M")]


@pytest.fixture
def series_factory():
    return make_series


@pytest.fixture
def months():
    return monthly_periods
