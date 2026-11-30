"""Plotly chart builders. Each takes already-windowed data and returns a Figure.

Conventions: one y-axis per plot (never dual axes); missing observations are gaps
(``connectgaps=False``); provisional observations get open markers and a tooltip note;
quarterly/annual data never show day-level dates in tooltips.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.data_loader import fmt_period
from src.styling import (CHART_HEIGHT, GOLD, REFERENCE, RO_BLUE, RO_RED, SLATE, TRADE_CHART_HEIGHT,
                         plotly_layout)
from src.transformations import rebase_to_first_common

FLAG_TEXT = {"p": "provisional", "e": "estimated", "b": "break in series", "d": "definition differs",
             "u": "low reliability", "c": "confidential"}
X_HOVER = {"M": "%b %Y", "D": "%a %-d %b %Y", "Q": "%Y", "A": "%Y"}


def _flag_note(status: str) -> str:
    if not status:
        return ""
    return "Flag: " + ", ".join(FLAG_TEXT.get(c, c) for c in str(status))


def empty_figure(message: str, height: int = CHART_HEIGHT) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(**plotly_layout(height))
    fig.add_annotation(text=message, showarrow=False, x=0.5, y=0.5, xref="paper", yref="paper",
                       font=dict(color=SLATE, size=13))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def _line(df: pd.DataFrame, name: str, color: str, freq: str, value_fmt: str, *, y: str = "value",
          dash: str = "solid", status: str = "status", markers: bool | None = None,
          show_legend: bool = True, width: float = 2, hover_name: str | None = None) -> list[go.Scatter]:
    """A line plus open markers for flagged (e.g. provisional) observations."""
    period_labels = [fmt_period(p, freq) for p in df["period"]]
    notes = [_flag_note(s) for s in df[status]] if status in df else [""] * len(df)
    custom = list(zip(period_labels, notes))
    markers = (freq in ("Q", "A")) if markers is None else markers
    main = go.Scatter(
        x=df["date"], y=df[y], name=name, mode="lines+markers" if markers else "lines",
        line=dict(color=color, width=width, dash=dash), marker=dict(size=6, color=color),
        connectgaps=False, customdata=custom, showlegend=show_legend, legendgroup=name,
        hovertemplate=f"{hover_name or name}: <b>%{{y:{value_fmt}}}</b> <span style='color:{SLATE}'>"
                      f"(%{{customdata[0]}})</span> %{{customdata[1]}}<extra></extra>",
    )
    traces = [main]
    if status in df:
        flagged = df[df[status].astype(str) != ""]
        if not flagged.empty:
            traces.append(go.Scatter(
                x=flagged["date"], y=flagged[y], mode="markers", name=f"{name}: provisional/flagged",
                marker=dict(size=9, symbol="circle-open", color=color, line=dict(width=2)),
                legendgroup=name, showlegend=False, hoverinfo="skip",
            ))
    return traces


def _reference(fig: go.Figure, y: float, label: str, color: str = REFERENCE, dash: str = "dot",
               row: int | None = None, position: str = "top left") -> None:
    kwargs = dict(row=row, col=1) if row else {}
    fig.add_hline(y=y, line=dict(color=color, width=1.2, dash=dash), annotation_text=label,
                  annotation_position=position, annotation_font=dict(size=10.5, color=color), **kwargs)


def _finish(fig: go.Figure, freq: str, y_title: str, height: int = CHART_HEIGHT, n_series: int = 1,
            y_suffix: str = "") -> go.Figure:
    fig.update_layout(**plotly_layout(height))
    fig.update_layout(showlegend=n_series > 1)
    fig.update_yaxes(title_text=y_title, ticksuffix=y_suffix)
    if freq == "A":
        fig.update_xaxes(type="category")
    else:
        fig.update_xaxes(hoverformat=X_HOVER[freq], tickformat="%Y" if freq != "D" else None)
    if freq == "Q":
        # Unified-hover header would show a day; tooltips carry the quarter label instead.
        fig.update_layout(hovermode="x")
    return fig


# ---------------------------------------------------------------- indicators
def gdp_chart(ro: pd.DataFrame, eu: pd.DataFrame | None = None) -> go.Figure:
    if ro.empty:
        return empty_figure("No observations in the selected period")
    fig = go.Figure()
    for t in _line(ro, "Romania", RO_BLUE, "Q", ".1f"):
        fig.add_trace(t)
    if eu is not None and not eu.empty:
        for t in _line(eu, "EU-27", GOLD, "Q", ".1f", dash="dash"):
            fig.add_trace(t)
    _reference(fig, 0, "0% growth", position="bottom left")
    return _finish(fig, "Q", "% y/y", n_series=1 + (eu is not None and not eu.empty), y_suffix="%")


def hicp_chart(ro: pd.DataFrame, eu: pd.DataFrame | None = None) -> go.Figure:
    if ro.empty:
        return empty_figure("No observations in the selected period")
    fig = go.Figure()
    for t in _line(ro, "Romania", RO_BLUE, "M", ".1f"):
        fig.add_trace(t)
    if eu is not None and not eu.empty:
        for t in _line(eu, "EU-27", GOLD, "M", ".1f", dash="dash"):
            fig.add_trace(t)
    _reference(fig, 0, "0% inflation", position="bottom right")
    return _finish(fig, "M", "% y/y", n_series=1 + (eu is not None and not eu.empty), y_suffix="%")


def unemployment_chart(ro: pd.DataFrame, eu: pd.DataFrame | None = None) -> go.Figure:
    if ro.empty:
        return empty_figure("No observations in the selected period")
    fig = go.Figure()
    for t in _line(ro, "Romania", RO_BLUE, "M", ".1f"):
        fig.add_trace(t)
    if eu is not None and not eu.empty:
        for t in _line(eu, "EU-27", GOLD, "M", ".1f", dash="dash"):
            fig.add_trace(t)
    fig = _finish(fig, "M", "% of labour force", n_series=1 + (eu is not None and not eu.empty), y_suffix="%")
    fig.update_yaxes(rangemode="tozero")
    return fig


def industrial_production_chart(ip: pd.DataFrame, view: str) -> go.Figure:
    if ip.empty:
        return empty_figure("No observations in the selected period")
    fig = go.Figure()
    if view == "index":
        for t in _line(ip, "Industrial production", RO_BLUE, "M", ".1f", y="index_2021_100"):
            fig.add_trace(t)
        _reference(fig, 100, "2021 = 100")
        return _finish(fig, "M", "Index, 2021 = 100")
    for t in _line(ip, "Industrial production, y/y", RO_BLUE, "M", ".1f", y="yoy_pct"):
        fig.add_trace(t)
    _reference(fig, 0, "0% growth", position="bottom right")
    return _finish(fig, "M", "% y/y", y_suffix="%")


def budget_chart(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return empty_figure("No observations in the selected period")
    fig = go.Figure(go.Bar(
        x=df["period"], y=df["value"], name="Budget balance", marker=dict(color=RO_BLUE, cornerradius=3),
        customdata=[_flag_note(s) for s in df["status"]],
        hovertemplate="%{x}: <b>%{y:.1f}% of GDP</b> %{customdata}<extra></extra>",
    ))
    fig.add_hline(y=0, line=dict(color=SLATE, width=1))
    _reference(fig, -3, "EU reference value: −3% of GDP", color=RO_RED, dash="dash", position="bottom left")
    fig = _finish(fig, "A", "% of GDP", y_suffix="%")
    fig.update_layout(bargap=0.35, hovermode="closest")
    lo = min(df["value"].min(), -3)
    fig.update_yaxes(range=[lo * 1.15, max(df["value"].max(), 0) + 1])
    return fig


def debt_chart(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return empty_figure("No observations in the selected period")
    fig = go.Figure()
    for t in _line(df, "Government debt", RO_BLUE, "Q", ".1f"):
        fig.add_trace(t)
    _reference(fig, 60, "EU reference value: 60% of GDP", color=RO_RED, dash="dash", position="top left")
    fig = _finish(fig, "Q", "% of GDP", y_suffix="%")
    fig.update_yaxes(range=[0, max(df["value"].max(), 60) * 1.12])
    return fig


def fx_chart(data: pd.DataFrame, view: str, frequency: str) -> go.Figure:
    """``data``: windowed fx_daily or fx_monthly. ``view``: both | eur | usd | indexed."""
    if data.empty:
        return empty_figure("No observations in the selected period")
    freq = "D" if frequency == "daily" else "M"
    df = data.copy()
    if freq == "M":
        df["status"] = [("" if c else f"month-to-date, {n} days")
                        for c, n in zip(df["complete"], df["n_obs"])]
    else:
        df["status"] = ""
    fmt = ".4f"
    series = {"eur": ("EUR/RON (lei per euro)", "eur_ron", RO_BLUE, "solid"),
              "usd": ("USD/RON (lei per US dollar)", "usd_ron", GOLD, "dash")}
    keys = ["eur", "usd"] if view in ("both", "indexed") else [view]
    if view == "indexed":
        rebased = rebase_to_first_common(df[["eur_ron", "usd_ron"]])
        df[["eur_ron", "usd_ron"]] = rebased
        fmt = ".2f"
    fig = go.Figure()
    for k in keys:
        name, col, color, dash = series[k]
        tr = _line(df, name, color, freq, fmt, y=col, dash=dash if freq == "M" else "solid", markers=False,
                   width=1.6 if freq == "D" else 2, hover_name=name.split(" ")[0])
        tr[0].customdata = [(fmt_period(p, freq), s) for p, s in zip(df["period"], df["status"])]
        for t in tr:
            fig.add_trace(t)
    if view == "indexed":
        first = df.dropna(subset=["eur_ron", "usd_ron"]).iloc[0]
        _reference(fig, 100, f"100 = {fmt_period(first['period'], freq)}", position="bottom right")
        y_title = "Index (first common observation = 100)"
    else:
        y_title = "Lei per unit of foreign currency"
    return _finish(fig, freq, y_title, TRADE_CHART_HEIGHT - 34, n_series=len(keys))


def trade_chart(tr: pd.DataFrame, view: str) -> go.Figure:
    """``view``: monthly | t12m | yoy | coverage."""
    if tr.empty:
        return empty_figure("No observations in the selected period", TRADE_CHART_HEIGHT)
    df = tr.copy()
    df["status"] = (df["exports_status"] + df["imports_status"]).str.strip()

    if view in ("monthly", "t12m"):
        suffix = "" if view == "monthly" else "_t12m"
        label = "monthly" if view == "monthly" else "trailing 12 months"
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.62, 0.38], vertical_spacing=0.07)
        for name, col, color, dash in [("Exports", f"exports{suffix}_bn", RO_BLUE, "solid"),
                                       ("Imports", f"imports{suffix}_bn", GOLD, "dash")]:
            for t in _line(df, f"{name} ({label})", color, "M", ".2f", y=col, dash=dash, hover_name=name):
                fig.add_trace(t, row=1, col=1)
        bal = df[f"trade_balance{suffix}_bn"]
        fig.add_trace(go.Bar(
            x=df["date"], y=bal, name="Trade balance",
            marker=dict(color=[RO_RED if v < 0 else RO_BLUE for v in bal.fillna(0)]),
            hovertemplate="Trade balance: <b>%{y:.2f}</b> EUR bn<extra></extra>", showlegend=True,
        ), row=2, col=1)
        fig.update_layout(**plotly_layout(TRADE_CHART_HEIGHT))
        fig.add_hline(y=0, line=dict(color=SLATE, width=1), row=2, col=1)
        fig.update_yaxes(title_text="EUR bn", row=1, col=1, rangemode="tozero")
        fig.update_yaxes(title_text="Balance, EUR bn", row=2, col=1)
        fig.update_xaxes(hoverformat=X_HOVER["M"], tickformat="%Y")
        fig.update_xaxes(showgrid=False)
        fig.update_layout(bargap=0.15, showlegend=True)
        return fig

    fig = go.Figure()
    if view == "yoy":
        for name, col, color, dash in [("Exports, y/y", "exports_yoy_pct", RO_BLUE, "solid"),
                                       ("Imports, y/y", "imports_yoy_pct", GOLD, "dash")]:
            for t in _line(df, name, color, "M", ".1f", y=col, dash=dash):
                fig.add_trace(t)
        _reference(fig, 0, "0% growth", position="bottom right")
        return _finish(fig, "M", "% y/y", TRADE_CHART_HEIGHT, n_series=2, y_suffix="%")
    for name, col, color, dash in [("Coverage ratio, monthly", "coverage_ratio_pct", RO_BLUE, "solid"),
                                   ("Coverage ratio, trailing 12 months", "coverage_ratio_t12m_pct", GOLD, "dash")]:
        for t in _line(df, name, color, "M", ".1f", y=col, dash=dash):
            fig.add_trace(t)
    _reference(fig, 100, "100 = exports equal imports")
    return _finish(fig, "M", "Exports / imports × 100", TRADE_CHART_HEIGHT, n_series=2)
