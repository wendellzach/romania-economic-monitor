"""Dashboard logic: windows, KPIs, chart builders, CSV export, verification register, app smoke test."""
from datetime import date

import pandas as pd
import pytest

from config import DATA_DIR, METADATA_FILENAME
from src import charts
from src.data_loader import Bundle, fmt_num, fmt_period, in_window, long_export, preset_window
from src.kpis import compute_kpis
from src.verification import evaluate, pending_template

HAS_DATA = (DATA_DIR / METADATA_FILENAME).exists()


def test_preset_windows_never_start_before_2015():
    assert preset_window("All", date(2026, 11, 30)) == (pd.Timestamp("2015-01-01"), pd.Timestamp("2026-11-30"))
    assert preset_window("3Y", date(2026, 11, 30))[0] == pd.Timestamp("2023-11-30")
    assert preset_window("10Y", date(2026, 11, 30))[0] == pd.Timestamp("2016-11-30")


def test_window_includes_overlapping_periods_and_does_not_modify_data(series_factory):
    annual = series_factory(["2022", "2023", "2024", "2025"], [-6.5, -6.6, -9.2, -7.8], freq="A")
    before = annual.copy()
    w = in_window(annual, "A", pd.Timestamp("2023-11-30"), pd.Timestamp("2026-11-30"))
    assert w["period"].tolist() == ["2023", "2024", "2025"]  # 2023 overlaps the window
    pd.testing.assert_frame_equal(annual, before)


def test_formatting():
    assert fmt_period("2026-Q3", "Q") == "Q3 2026"
    assert fmt_period("2026-10", "M") == "Oct 2026"
    assert fmt_period("2025", "A") == "2025"
    assert fmt_num(-1.94, 1) == "−1.9"
    assert fmt_num(2.2, 1, signed=True) == "+2.2"
    assert fmt_num(float("nan")) == "n/a"


def _bundle(series_factory, months):
    gdp = series_factory(["2026-Q1", "2026-Q2", "2026-Q3"], [-1.4, -1.9, 0.3], freq="Q", status=["", "p", "p"])
    hicp = series_factory(months("2026-08", 3), [6.3, 6.5, 7.0])
    une = series_factory(months("2026-07", 3), [6.4, 6.4, 6.3])
    fx = pd.DataFrame({"period": ["2026-11-27", "2026-11-30"], "date": pd.to_datetime(["2026-11-27", "2026-11-30"]),
                       "eur_ron": [5.3437, 5.3445], "usd_eur": [1.0957, 1.0894]})
    fx["usd_ron"] = fx["eur_ron"] / fx["usd_eur"]
    p = months("2025-09", 13)
    trade = pd.DataFrame({"period": p, "date": pd.to_datetime([x + "-01" for x in p]),
                          "trade_balance_bn": [-2.51] + [-2.8] * 11 + [-3.07],
                          "exports_status": "", "imports_status": ""})
    return Bundle(series={"gdp_real_yoy_ro": gdp, "hicp_yoy_ro": hicp, "unemployment_ro": une},
                  tables={"fx_daily": fx, "trade": trade}, meta={})


def test_kpis_use_percentage_points_and_neutral_wording(series_factory, months):
    k = {x.label: x for x in compute_kpis(_bundle(series_factory, months))}
    assert k["Real GDP growth"].value == "0.3" and k["Real GDP growth"].period == "Q3 2026"
    assert k["Real GDP growth"].change == "▲ +2.2 pp vs Q2 2026"
    assert k["Real GDP growth"].flag == "provisional"
    assert "pp" in k["HICP inflation"].change and "pp" in k["Unemployment rate"].change
    assert "%" in k["EUR/RON"].change and "weaker leu" in k["EUR/RON"].note
    assert k["USD/RON"].value == f"{5.3445 / 1.0894:.4f}"
    assert k["Merchandise trade balance"].change.startswith("▼ −0.56 bn vs Sep 2025")
    for x in k.values():
        assert not any(w in (x.change + x.note).lower() for w in ("good", "bad", "improv", "worse"))


def test_kpis_handle_missing_data():
    k = compute_kpis(Bundle(series={}, tables={}, meta={}))
    assert all(x.value == "n/a" for x in k)


def test_quarterly_chart_tooltips_use_period_labels(series_factory):
    df = series_factory(["2026-Q2", "2026-Q3"], [-1.9, 0.3], freq="Q", status=["p", ""])
    fig = charts.gdp_chart(df)
    main = fig.data[0]
    assert [c[0] for c in main.customdata] == ["Q2 2026", "Q3 2026"]
    assert main.customdata[0][1] == "Flag: provisional"
    assert fig.data[1].marker.symbol == "circle-open"  # provisional marker trace
    assert main.connectgaps is False


def test_budget_chart_reference_lines(series_factory):
    fig = charts.budget_chart(series_factory(["2024", "2025"], [-9.2, -7.8], freq="A"))
    ys = [s.y0 for s in fig.layout.shapes]
    assert 0 in ys and -3 in ys
    assert any("−3% of GDP" in a.text for a in fig.layout.annotations)


def test_debt_chart_has_60_percent_line(series_factory):
    fig = charts.debt_chart(series_factory(["2026-Q1", "2026-Q2"], [59.7, 59.4], freq="Q"))
    assert any(s.y0 == 60 for s in fig.layout.shapes)


def test_fx_indexed_view_rebases_to_100_at_first_common_observation():
    df = pd.DataFrame({"period": ["2026-01", "2026-02"], "date": pd.to_datetime(["2026-01-01", "2026-02-01"]),
                       "eur_ron": [5.0, 5.5], "usd_ron": [4.0, 3.6], "n_obs": [21, 20], "complete": [True, False]})
    fig = charts.fx_chart(df, "indexed", "monthly")
    eur = next(t for t in fig.data if t.name.startswith("EUR/RON") and t.mode != "markers")
    assert list(eur.y) == pytest.approx([100.0, 110.0])
    assert "month-to-date" in eur.customdata[1][1]


def test_trade_chart_colours_deficits_red():
    df = pd.DataFrame({"period": ["2026-08", "2026-09"], "date": pd.to_datetime(["2026-08-01", "2026-09-01"]),
                       "exports_bn": [8.0, 9.0], "imports_bn": [7.0, 12.0], "trade_balance_bn": [1.0, -3.0],
                       "exports_t12m_bn": [None, None], "imports_t12m_bn": [None, None],
                       "trade_balance_t12m_bn": [None, None], "exports_status": "", "imports_status": ""})
    bar = next(t for t in charts.trade_chart(df, "monthly").data if t.type == "bar")
    assert list(bar.marker.color) == [charts.RO_BLUE, charts.RO_RED]


def test_empty_window_gives_message_not_error():
    empty = pd.DataFrame(columns=["period", "date", "value", "status"])
    fig = charts.hicp_chart(empty)
    assert "No observations" in fig.layout.annotations[0].text


@pytest.mark.skipif(not HAS_DATA, reason="data not generated")
def test_long_export_and_verification_on_real_data():
    from src.data_loader import load_bundle
    b = load_bundle(DATA_DIR)
    out = long_export(b, pd.Timestamp("2015-01-01"), pd.Timestamp("2026-11-30"))
    assert {"indicator", "series_id", "period", "value", "unit", "status_flag", "source"} <= set(out.columns)
    assert "hicp_yoy_ro_archived" not in set(out["series_id"])
    assert out["value"].notna().all()
    tpl = pending_template(b)
    assert (tpl["verification_result"] == "Pending").all()
    assert (tpl["official_source_value"] == "").all()  # never pre-filled
    assert {"V01", "V07", "V08", "V09", "V10", "V11", "V12", "V13", "V14"} <= set(tpl["check_id"])


@pytest.mark.skipif(not HAS_DATA, reason="data not generated")
def test_verification_evaluation_and_revision_detection():
    from src.data_loader import load_bundle
    b = load_bundle(DATA_DIR)
    tpl = pending_template(b)
    ev = evaluate(tpl, b)
    assert (ev["verification_result"] == "Pending").all() and ev["difference"].isna().all()
    assert not ev["revised_since_recorded"].any()
    filled = tpl.copy()
    filled.loc[0, "official_source_value"] = filled.loc[0, "dashboard_value"]
    filled.loc[0, "verification_result"] = "Match"
    filled.loc[1, "dashboard_value"] = "999"  # simulates a later revision of the dashboard value
    ev = evaluate(filled, b)
    assert ev.loc[0, "difference"] == 0 and ev.loc[0, "verification_result"] == "Match"
    assert bool(ev.loc[1, "revised_since_recorded"])


@pytest.mark.skipif(not HAS_DATA, reason="data not generated")
def test_app_runs_without_exceptions(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("REM_REMOTE_DATA", "0")  # no network in tests
    at = AppTest.from_file(str(DATA_DIR.parent / "app.py"), default_timeout=60).run()
    assert not at.exception
    assert len(at.tabs) == 3
    at.toggle(key="eu").set_value(True).run()
    assert not at.exception
