"""KPI card values. Changes are reported neutrally: no indicator change is labelled good or bad."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.data_loader import Bundle, fmt_num, fmt_period


@dataclass
class Kpi:
    label: str
    value: str
    unit: str
    period: str
    change: str
    note: str = ""
    flag: str = ""


def _latest_two(df: pd.DataFrame | None) -> tuple[pd.Series | None, pd.Series | None]:
    if df is None or df.empty:
        return None, None
    return df.iloc[-1], (df.iloc[-2] if len(df) > 1 else None)


def _arrow(delta: float) -> str:
    return "▲" if delta > 0 else ("▼" if delta < 0 else "▶")


def _pp_kpi(label, df, freq, unit) -> Kpi:
    last, prev = _latest_two(df)
    if last is None:
        return Kpi(label, "n/a", "", "No data available", "")
    change = ""
    if prev is not None:
        d = last["value"] - prev["value"]
        change = f"{_arrow(d)} {fmt_num(d, 1, signed=True)} pp vs {fmt_period(prev['period'], freq)}"
    flag = "provisional" if last["status"] == "p" else (last["status"] or "")
    return Kpi(label, fmt_num(last["value"], 1), unit, fmt_period(last["period"], freq), change, flag=flag)


def _fx_kpi(label, daily: pd.DataFrame | None, col: str, unit: str) -> Kpi:
    if daily is None or daily.empty:
        return Kpi(label, "n/a", "", "No data available", "")
    last, prev = daily.iloc[-1], daily.iloc[-2]
    d = last[col] - prev[col]
    pct = d / prev[col] * 100
    change = (f"{_arrow(d)} {fmt_num(d, 4, signed=True)} ({fmt_num(pct, 2, signed=True)}%) "
              f"vs {fmt_period(prev['period'], 'D')}")
    return Kpi(label, fmt_num(last[col], 4), unit, f"ECB reference rate, {fmt_period(last['period'], 'D')}",
               change, note="An increase means a weaker leu.")


def compute_kpis(b: Bundle) -> list[Kpi]:
    kpis = [
        _pp_kpi("Real GDP growth", b.s("gdp_real_yoy_ro"), "Q", "% y/y"),
        _pp_kpi("HICP inflation", b.s("hicp_yoy_ro"), "M", "% y/y"),
        _pp_kpi("Unemployment rate", b.s("unemployment_ro"), "M", "%"),
    ]
    fx = b.tables.get("fx_daily")
    kpis.append(_fx_kpi("EUR/RON", fx, "eur_ron", "lei per €"))
    kpis.append(_fx_kpi("USD/RON", fx, "usd_ron", "lei per $"))

    tr = b.tables.get("trade")
    if tr is None or tr.empty or pd.isna(tr["trade_balance_bn"].iloc[-1]):
        kpis.append(Kpi("Merchandise trade balance", "n/a", "", "No data available", ""))
    else:
        last = tr.iloc[-1]
        prev_period = f"{int(last['period'][:4]) - 1}{last['period'][4:]}"
        prev = tr[tr["period"] == prev_period]
        change = ""
        if not prev.empty and pd.notna(prev["trade_balance_bn"].iloc[0]):
            d = last["trade_balance_bn"] - prev["trade_balance_bn"].iloc[0]
            change = (f"{_arrow(d)} {fmt_num(d, 2, signed=True)} bn vs {fmt_period(prev_period, 'M')} "
                      f"({fmt_num(prev['trade_balance_bn'].iloc[0], 2)} bn)")
        kpis.append(Kpi("Merchandise trade balance", fmt_num(last["trade_balance_bn"], 2), "€ bn",
                        fmt_period(last["period"], "M"), change,
                        note="Monthly, not seasonally adjusted; compared with the same month a year earlier."))
    return kpis
