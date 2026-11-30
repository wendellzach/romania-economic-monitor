"""Integrity checks on the real stored data (data/). Skipped if the data have not been generated.

These tests independently recompute every derived value from the stored official series.
"""
import json

import numpy as np
import pandas as pd
import pytest

from config import DATA_DIR, METADATA_FILENAME, SERIES, SERIES_BY_ID
from src.storage import read_series_csv, read_table_csv
from src.transformations import compare_overlap, period_to_timestamp

PROC = DATA_DIR / "processed"
META = DATA_DIR / METADATA_FILENAME
pytestmark = pytest.mark.skipif(not META.exists(), reason="data not generated; run scripts/refresh_data.py")


@pytest.fixture(scope="module")
def meta():
    return json.loads(META.read_text())


@pytest.fixture(scope="module")
def stored():
    return {s.id: read_series_csv(PROC / f"{s.id}.csv") for s in SERIES}


@pytest.mark.parametrize("spec", [s for s in SERIES if s.required], ids=lambda s: s.id)
def test_required_series_present_and_clean(spec, stored):
    df = stored[spec.id]
    assert df is not None and len(df) > 0, f"{spec.id} missing"
    assert df["period"].is_unique
    assert df["date"].is_monotonic_increasing
    assert np.isfinite(df["value"]).all()
    lo, hi = spec.bounds
    assert df["value"].between(lo, hi).all()
    assert df["date"].iloc[0] <= pd.Timestamp("2015-01-01"), "history must cover January 2015"
    assert all(period_to_timestamp(p, spec.freq) == d for p, d in zip(df["period"], df["date"]))


def test_raw_responses_preserved():
    for s in SERIES:
        ext = "json" if s.source == "eurostat" else "csv"
        assert (DATA_DIR / "raw" / f"{s.id}.{ext}").exists(), s.id


def test_processed_matches_raw_eurostat(stored):
    """Every processed Eurostat value equals the value in the preserved raw JSON-stat response."""
    for s in SERIES:
        if s.source != "eurostat":
            continue
        raw = json.loads((DATA_DIR / "raw" / f"{s.id}.json").read_text())
        tidx = {v: k for k, v in raw["dimension"]["time"]["category"]["index"].items()}
        raw_vals = {tidx[int(k)]: float(v) for k, v in raw["value"].items()}
        proc = stored[s.id].set_index("period")["value"].to_dict()
        assert proc == raw_vals, s.id


def test_metadata_consistent_with_files(meta, stored):
    assert meta["timezone"] == "UTC"
    assert meta["overall_status"] in {"success", "partial", "failed"}
    for sid, e in meta["series"].items():
        df = stored.get(sid)
        if df is not None:
            assert e["latest_obs"] == df["period"].iloc[-1], sid
            assert e["n_obs"] == len(df), sid
    assert meta["last_attempted_refresh_utc"].endswith("Z")


def test_usd_ron_cross_rate_recomputed(stored):
    fx = read_table_csv(PROC / "fx_daily.csv").set_index("date")
    ron = stored["ecb_ron_per_eur"].set_index("date")["value"]
    usd = stored["ecb_usd_per_eur"].set_index("date")["value"]
    common = ron.index.intersection(usd.index)
    assert list(fx.index) == list(common)  # no forward-filled dates
    assert np.allclose(fx["usd_ron"], ron.loc[common] / usd.loc[common], rtol=1e-9)


def test_monthly_fx_averages_recomputed():
    fx = read_table_csv(PROC / "fx_daily.csv")
    monthly = read_table_csv(PROC / "fx_monthly.csv").set_index("period")
    grp = fx.groupby(fx["date"].dt.strftime("%Y-%m"))
    assert np.allclose(monthly["eur_ron"], grp["eur_ron"].mean().loc[monthly.index], rtol=1e-9)
    assert np.allclose(monthly["usd_ron"], grp["usd_ron"].mean().loc[monthly.index], rtol=1e-9)
    assert (monthly["n_obs"] == grp.size().loc[monthly.index]).all()
    assert monthly["complete"].iloc[:-1].all()  # only the last month may be month-to-date


def test_industrial_production_yoy_recomputed(stored):
    ip = read_table_csv(PROC / "industrial_production.csv").set_index("period")
    src = stored["industrial_production_ro"].set_index("period")["value"]
    for p in ["2016-03", "2020-04", "2025-12"]:
        prev = f"{int(p[:4]) - 1}{p[4:]}"
        assert ip.loc[p, "yoy_pct"] == pytest.approx((src[p] / src[prev] - 1) * 100, rel=1e-8)


def test_trade_table_recomputed(stored):
    t = read_table_csv(PROC / "trade.csv").set_index("period")
    exp = stored["exports_ro"].set_index("period")["value"] / 1000
    imp = stored["imports_ro"].set_index("period")["value"] / 1000
    assert np.allclose(t["exports_bn"], exp.loc[t.index])
    assert np.allclose(t["trade_balance_bn"], (exp - imp).loc[t.index])
    assert np.allclose(t["coverage_ratio_pct"], (exp / imp * 100).loc[t.index])
    last = t.index[-1]
    window = [str(p) for p in pd.period_range(end=last, periods=12, freq="M")]
    assert t.loc[last, "exports_t12m_bn"] == pytest.approx(exp.loc[window].sum())
    assert t.loc[last, "trade_balance_t12m_bn"] == pytest.approx(exp.loc[window].sum() - imp.loc[window].sum())
    assert t.loc["2015-01":, "exports_t12m_bn"].notna().all()  # fully defined over display window


def test_hicp_current_and_archived_compatible_since_2015(stored):
    """Deviation D1: prc_hicp_minr vs discontinued prc_hicp_manr agree within rounding since 2015."""
    new = stored["hicp_yoy_ro"].set_index("date")["value"]
    old = stored.get("hicp_yoy_ro_archived")
    if old is None:
        pytest.skip("archived reference series not available")
    old = old.set_index("date")["value"]
    st = compare_overlap(new.loc["2015":], old.loc["2015":])
    assert st["n_common"] >= 120
    assert st["max_abs_diff"] <= 0.15
    assert SERIES_BY_ID["hicp_yoy_ro"].dataset == "prc_hicp_minr"
