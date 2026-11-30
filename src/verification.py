"""Independent verification register (data/verification.csv).

Entries start as *Pending*. A value is only marked verified once a person records the value
they read in the official source; matching the dashboard against its own API response is
not independent verification.
"""
from __future__ import annotations

import pandas as pd

from src.data_loader import Bundle
from src.methodology import ECB_PORTAL, EUROSTAT_BROWSER

COLUMNS = ["check_id", "indicator_or_series", "series_id", "observation_date", "unit", "dashboard_value",
           "dashboard_value_retrieved_utc", "official_source_value", "difference", "verification_result",
           "official_source_link", "checked_by", "checked_on", "verification_notes"]
TOLERANCE_NOTE = "Compare at the precision published by the source (1 decimal for Eurostat rates, 4 for ECB)."


def _row(check_id, label, sid, period, unit, value, retrieved, link, notes=""):
    return {"check_id": check_id, "indicator_or_series": label, "series_id": sid, "observation_date": period,
            "unit": unit, "dashboard_value": "" if value is None or pd.isna(value) else f"{value:.10g}",
            "dashboard_value_retrieved_utc": retrieved or "", "official_source_value": "", "difference": "",
            "verification_result": "Pending", "official_source_link": link, "checked_by": "", "checked_on": "",
            "verification_notes": notes}


def pending_template(b: Bundle) -> pd.DataFrame:
    """One pending check per underlying source series plus the required recalculations."""
    rows = []
    series_meta = b.meta.get("series", {})
    checks = [
        ("V01", "Real GDP growth, Romania", "gdp_real_yoy_ro", "namq_10_gdp"),
        ("V02", "HICP inflation, Romania", "hicp_yoy_ro", "prc_hicp_minr"),
        ("V03", "Unemployment rate, Romania", "unemployment_ro", "une_rt_m"),
        ("V04", "Industrial production index, Romania", "industrial_production_ro", "sts_inpr_m"),
        ("V05", "Government budget balance, Romania", "budget_balance_ro", "gov_10dd_edpt1"),
        ("V06", "Government debt, Romania", "gov_debt_ro", "gov_10q_ggdebt"),
        ("V07", "ECB reference rate, RON per EUR", "ecb_ron_per_eur", "EXR.D.RON.EUR.SP00.A"),
        ("V08", "ECB reference rate, USD per EUR", "ecb_usd_per_eur", "EXR.D.USD.EUR.SP00.A"),
        ("V09", "Merchandise exports, Romania (EUR million)", "exports_ro", "ext_st_27_2020msbec"),
        ("V10", "Merchandise imports, Romania (EUR million)", "imports_ro", "ext_st_27_2020msbec"),
        ("V15", "Real GDP growth, EU-27", "gdp_real_yoy_eu27", "namq_10_gdp"),
        ("V16", "HICP inflation, EU-27", "hicp_yoy_eu27", "prc_hicp_minr"),
        ("V17", "Unemployment rate, EU-27", "unemployment_eu27", "une_rt_m"),
    ]
    for cid, label, sid, ds in checks:
        df = b.s(sid)
        if df is None or df.empty:
            continue
        last = df.iloc[-1]
        link = ECB_PORTAL.format(ds) if ds.startswith("EXR.") else EUROSTAT_BROWSER.format(ds)
        flag = f"Source flag '{last['status']}' (provisional/revisable). " if last["status"] else ""
        rows.append(_row(cid, label, sid, last["period"], series_meta.get(sid, {}).get("unit", ""), last["value"],
                         series_meta.get(sid, {}).get("last_success_utc"), link, flag + TOLERANCE_NOTE))

    fx_d, fx_m, tr = b.tables.get("fx_daily"), b.tables.get("fx_monthly"), b.tables.get("trade")
    retrieved = b.meta.get("last_successful_refresh_utc")
    if fx_d is not None:
        last = fx_d.iloc[-1]
        rows.append(_row("V11", "Recalculation: USD/RON cross rate", "usd_ron_daily", last["period"],
                         "RON per 1 USD", last["usd_ron"], retrieved, ECB_PORTAL.format("EXR.D.RON.EUR.SP00.A"),
                         "Recalculate as (RON per EUR) / (USD per EUR) for the same date; both ECB rates "
                         "are listed as V07 and V08."))
    if fx_m is not None:
        complete = fx_m[fx_m["complete"]]
        if not complete.empty:
            last = complete.iloc[-1]
            rows.append(_row("V12", "Recalculation: EUR/RON monthly average", "eur_ron_monthly_avg",
                             last["period"], "RON per 1 EUR", last["eur_ron"], retrieved,
                             ECB_PORTAL.format("EXR.D.RON.EUR.SP00.A"),
                             f"Arithmetic mean of the {int(last['n_obs'])} daily ECB rates in the month. "
                             "Also recalculate USD/RON as the mean of the daily cross rates."))
    if tr is not None:
        last = tr.iloc[-1]
        link = EUROSTAT_BROWSER.format("ext_st_27_2020msbec")
        rows.append(_row("V13", "Recalculation: merchandise trade balance", "trade_balance_bn", last["period"],
                         "EUR billions", last["trade_balance_bn"], retrieved, link,
                         "Exports (V09) minus imports (V10), divided by 1,000 to convert EUR million to billions."))
        rows.append(_row("V14", "Recalculation: export coverage ratio", "coverage_ratio_pct", last["period"],
                         "exports / imports x 100", last["coverage_ratio_pct"], retrieved, link,
                         "Exports (V09) divided by imports (V10), multiplied by 100."))
    return pd.DataFrame(rows, columns=COLUMNS).sort_values("check_id").reset_index(drop=True)


def current_value(b: Bundle, series_id: str, period: str) -> float | None:
    """The value the dashboard currently holds for a check (detects later revisions)."""
    if (df := b.s(series_id)) is not None:
        hit = df[df["period"] == period]
        return float(hit["value"].iloc[0]) if not hit.empty else None
    table_col = {"usd_ron_daily": ("fx_daily", "usd_ron"), "eur_ron_monthly_avg": ("fx_monthly", "eur_ron"),
                 "trade_balance_bn": ("trade", "trade_balance_bn"),
                 "coverage_ratio_pct": ("trade", "coverage_ratio_pct")}.get(series_id)
    if table_col and (t := b.tables.get(table_col[0])) is not None:
        hit = t[t["period"] == period]
        return float(hit[table_col[1]].iloc[0]) if not hit.empty else None
    return None


def evaluate(ver: pd.DataFrame, b: Bundle) -> pd.DataFrame:
    """Add current dashboard values and compute differences for rows with an official value."""
    out = ver.copy()
    out["current_dashboard_value"] = [current_value(b, s, p) for s, p in zip(out["series_id"],
                                                                            out["observation_date"])]
    diffs, results = [], []
    for _, r in out.iterrows():
        official = pd.to_numeric(r["official_source_value"], errors="coerce")
        recorded = pd.to_numeric(r["dashboard_value"], errors="coerce")
        if pd.isna(official):
            diffs.append(None)
            results.append(r["verification_result"] or "Pending")
            continue
        diffs.append(recorded - official)
        results.append(r["verification_result"] if r["verification_result"] not in ("", "Pending")
                       else "Checked (result not recorded)")
    out["difference"] = diffs
    out["verification_result"] = results
    revised = [pd.notna(c) and pd.notna(pd.to_numeric(d, errors="coerce"))
               and abs(c - float(d)) > 1e-9 for c, d in zip(out["current_dashboard_value"], out["dashboard_value"])]
    out["revised_since_recorded"] = revised
    return out
