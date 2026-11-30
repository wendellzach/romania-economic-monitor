import numpy as np
import pandas as pd
import pytest

from src.trade import build_trade_table, to_eur_billions
from src.transformations import (compare_overlap, monthly_average, period_end, period_to_timestamp,
                                 rebase_to_first_common, trailing_sum, usd_ron_cross, yoy_pct_change)

TRADE_UNIT = "Trade value in million ECU/EURO"


# ---------------------------------------------------------------- periods
@pytest.mark.parametrize("period,freq,expected", [
    ("2026-Q3", "Q", "2026-07-01"), ("2026-Q1", "Q", "2026-01-01"), ("2025", "A", "2025-01-01"),
    ("2026-10", "M", "2026-10-01"), ("2026-11-30", "D", "2026-11-30"),
])
def test_period_to_timestamp(period, freq, expected):
    assert period_to_timestamp(period, freq) == pd.Timestamp(expected)


@pytest.mark.parametrize("period,freq", [("2026-Q5", "Q"), ("2026-13", "M"), ("2026-Q1", "M"), ("26", "A")])
def test_period_to_timestamp_rejects_wrong_frequency(period, freq):
    with pytest.raises(ValueError):
        period_to_timestamp(period, freq)


def test_period_end():
    assert period_end("2026-Q3", "Q") == pd.Timestamp("2026-09-30")
    assert period_end("2024-02", "M") == pd.Timestamp("2024-02-29")


# ---------------------------------------------------------------- y/y growth (industrial production)
def test_yoy_uses_same_month_previous_year():
    idx = pd.date_range("2020-01-01", periods=24, freq="MS")
    s = pd.Series(np.arange(100.0, 124.0), index=idx)
    yoy = yoy_pct_change(s)
    assert yoy.iloc[:12].isna().all()
    assert yoy.iloc[12] == pytest.approx((112 / 100 - 1) * 100)
    assert yoy.iloc[23] == pytest.approx((123 / 111 - 1) * 100)


def test_yoy_with_missing_observation_gives_gap_not_misalignment():
    idx = pd.date_range("2020-01-01", periods=25, freq="MS").delete(5)  # 2020-06 missing
    s = pd.Series(100.0 + np.arange(24), index=idx)
    yoy = yoy_pct_change(s)
    assert np.isnan(yoy.loc["2021-06-01"])  # compared month absent -> no value
    # 2021-07 must still be compared with 2020-07 (not shifted by the gap)
    assert yoy.loc["2021-07-01"] == pytest.approx((s.loc["2021-07-01"] / s.loc["2020-07-01"] - 1) * 100)


def test_ip_yoy_quarterly_lag_by_date():
    idx = pd.to_datetime(["2024-01-01", "2024-04-01", "2025-01-01", "2025-04-01"])
    yoy = yoy_pct_change(pd.Series([100.0, 110.0, 105.0, 99.0], index=idx))
    assert yoy.iloc[2] == pytest.approx(5.0)
    assert yoy.iloc[3] == pytest.approx(-10.0)


# ---------------------------------------------------------------- exchange rates
def test_usd_ron_cross_rate_and_alignment_without_forward_fill():
    ron = pd.Series([5.00, 5.10, 5.20], index=pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"]))
    usd = pd.Series([1.25, 1.20], index=pd.to_datetime(["2026-01-02", "2026-01-06"]))
    df = usd_ron_cross(ron, usd)
    assert list(df.index) == list(pd.to_datetime(["2026-01-02", "2026-01-06"]))  # 01-05 dropped, not filled
    assert df.loc["2026-01-02", "usd_ron"] == pytest.approx(4.0)
    assert df.loc["2026-01-06", "usd_ron"] == pytest.approx(5.20 / 1.20)


def test_monthly_average_is_mean_of_daily_cross_not_ratio_of_averages():
    idx = pd.to_datetime(["2026-01-05", "2026-01-06"])
    daily = usd_ron_cross(pd.Series([5.0, 5.0], index=idx), pd.Series([1.0, 2.0], index=idx))
    m = monthly_average(daily, pd.Timestamp("2026-03-01"), ["eur_ron", "usd_ron"])
    assert m.loc[0, "usd_ron"] == pytest.approx((5.0 + 2.5) / 2)  # 3.75
    assert m.loc[0, "usd_ron"] != pytest.approx(5.0 / 1.5)  # ratio of averages would be 3.333
    assert m.loc[0, "eur_ron"] == pytest.approx(5.0)
    assert m.loc[0, "n_obs"] == 2 and m.loc[0, "period"] == "2026-01"


def test_monthly_average_flags_current_month_as_month_to_date():
    idx = pd.to_datetime(["2026-10-30", "2026-11-02", "2026-11-03"])
    daily = pd.DataFrame({"eur_ron": [5.0, 5.1, 5.3]}, index=idx)
    m = monthly_average(daily, pd.Timestamp("2026-11-03 15:00"))
    assert m["complete"].tolist() == [True, False]
    assert m.loc[1, "eur_ron"] == pytest.approx(5.2)
    # once the month has ended it becomes complete
    assert monthly_average(daily, pd.Timestamp("2026-12-01"))["complete"].tolist() == [True, True]


def test_rebase_to_first_common_observation():
    df = pd.DataFrame({"a": [np.nan, 4.0, 5.0], "b": [2.0, 2.0, 3.0]})
    r = rebase_to_first_common(df)
    assert r.loc[1].tolist() == [100.0, 100.0]
    assert r.loc[2, "a"] == pytest.approx(125.0)
    assert r.loc[2, "b"] == pytest.approx(150.0)
    assert np.isnan(r.loc[0, "a"])


# ---------------------------------------------------------------- trade
def test_trade_unit_conversion_uses_source_unit():
    s = pd.Series([12527.4])
    assert to_eur_billions(s, TRADE_UNIT).iloc[0] == pytest.approx(12.5274)
    assert to_eur_billions(s, "Thousand euro").iloc[0] == pytest.approx(0.0125274)
    with pytest.raises(ValueError):
        to_eur_billions(s, "Million US dollars")
    with pytest.raises(ValueError):
        to_eur_billions(s, "Euro")  # magnitude unknown


def _trade(series_factory, months, n=26, gap=None):
    periods = months("2020-01", n)
    exp = [1000.0 + 10 * i for i in range(n)]
    imp = [1250.0 + 10 * i for i in range(n)]
    e = series_factory(periods, exp)
    i = series_factory(periods, imp)
    if gap:
        e = e[e["period"] != gap].reset_index(drop=True)
    return build_trade_table(e, i, TRADE_UNIT), exp, imp


def test_trade_balance_and_coverage(series_factory, months):
    t, exp, imp = _trade(series_factory, months)
    assert t.loc[0, "exports_bn"] == pytest.approx(1.0)
    assert t.loc[0, "trade_balance_bn"] == pytest.approx((exp[0] - imp[0]) / 1000)
    assert t.loc[0, "coverage_ratio_pct"] == pytest.approx(exp[0] / imp[0] * 100)
    assert list(t.columns[:2]) == ["period", "date"]


def test_trailing_12m_totals(series_factory, months):
    t, exp, imp = _trade(series_factory, months)
    assert t.loc[:10, "exports_t12m_bn"].isna().all()
    assert t.loc[11, "exports_t12m_bn"] == pytest.approx(sum(exp[:12]) / 1000)
    assert t.loc[25, "imports_t12m_bn"] == pytest.approx(sum(imp[14:26]) / 1000)
    assert t.loc[25, "trade_balance_t12m_bn"] == pytest.approx((sum(exp[14:26]) - sum(imp[14:26])) / 1000)
    assert t.loc[25, "coverage_ratio_t12m_pct"] == pytest.approx(sum(exp[14:26]) / sum(imp[14:26]) * 100)


def test_trade_yoy_growth(series_factory, months):
    t, exp, _ = _trade(series_factory, months)
    assert t.loc[12, "exports_yoy_pct"] == pytest.approx((exp[12] / exp[0] - 1) * 100)


def test_trailing_sum_with_missing_month_is_missing(series_factory, months):
    t, _, _ = _trade(series_factory, months, gap="2020-06")
    row = t.set_index("period")
    assert np.isnan(row.loc["2020-06", "exports_bn"])
    assert np.isnan(row.loc["2020-12", "exports_t12m_bn"])  # window contains the gap
    assert np.isnan(row.loc["2021-05", "exports_t12m_bn"])
    assert not np.isnan(row.loc["2021-06", "exports_t12m_bn"])  # window 2020-07..2021-06 complete
    assert np.isnan(row.loc["2020-06", "trade_balance_bn"])  # never treated as zero


def test_trailing_sum_basic():
    s = pd.Series(1.0, index=pd.date_range("2020-01-01", periods=13, freq="MS"))
    r = trailing_sum(s)
    assert r.iloc[11] == 12 and r.iloc[12] == 12 and r.iloc[:11].isna().all()


# ---------------------------------------------------------------- inflation compatibility
def test_compare_overlap_reports_differences():
    idx = pd.date_range("2015-01-01", periods=4, freq="MS")
    a = pd.Series([1.0, 2.0, 3.0, 4.0], index=idx)
    b = pd.Series([1.0, 2.1, 3.0], index=idx[:3])
    st = compare_overlap(a, b)
    assert st["n_common"] == 3 and st["n_identical"] == 2
    assert st["max_abs_diff"] == pytest.approx(0.1)
