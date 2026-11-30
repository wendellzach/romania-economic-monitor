"""Load stored data for the dashboard and slice it for display windows (no network access)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

from config import DISPLAY_START, METADATA_FILENAME, PROCESSED_SUBDIR, SERIES, SERIES_BY_ID, VERIFICATION_FILE
from src.storage import read_json, read_series_csv, read_table_csv
from src.transformations import period_end

DERIVED_TABLES = ("fx_daily", "fx_monthly", "industrial_production", "trade")


@dataclass
class Bundle:
    series: dict[str, pd.DataFrame | None]
    tables: dict[str, pd.DataFrame | None]
    meta: dict
    verification: pd.DataFrame | None = None
    data_dir: Path = field(default_factory=Path)

    def s(self, sid: str) -> pd.DataFrame | None:
        return self.series.get(sid)


def data_signature(data_dir: Path) -> str:
    """Changes whenever any stored file changes; used as a cache key."""
    files = sorted(Path(data_dir).rglob("*.csv")) + [Path(data_dir) / METADATA_FILENAME]
    return "|".join(f"{f.name}:{f.stat().st_mtime_ns}:{f.stat().st_size}" for f in files if f.exists())


def load_bundle(data_dir: Path, verification_file: Path | None | str = "auto") -> Bundle:
    """Load a data folder. ``verification_file="auto"`` reads ``<data_dir>/verification.csv``."""
    data_dir = Path(data_dir)
    if verification_file == "auto":
        verification_file = data_dir / VERIFICATION_FILE.name
    proc = data_dir / PROCESSED_SUBDIR
    series = {s.id: read_series_csv(proc / f"{s.id}.csv") for s in SERIES}
    tables = {t: read_table_csv(proc / f"{t}.csv") for t in DERIVED_TABLES}
    if tables["fx_monthly"] is not None:
        tables["fx_monthly"]["complete"] = tables["fx_monthly"]["complete"].astype(str).str.lower() == "true"
    verification = None
    if verification_file is not None and Path(verification_file).exists():
        verification = pd.read_csv(verification_file, dtype=str, keep_default_na=False)
    return Bundle(series, tables, read_json(data_dir / METADATA_FILENAME) or {}, verification, data_dir)


# ---------------------------------------------------------------- display windows
PRESETS = {"3Y": 3, "5Y": 5, "10Y": 10, "All": None}


def preset_window(preset: str, today: date) -> tuple[pd.Timestamp, pd.Timestamp]:
    """(start, end) for a preset. 'All' starts at the dashboard's display start (January 2015)."""
    end = pd.Timestamp(today)
    years = PRESETS[preset]
    floor = pd.Timestamp(DISPLAY_START)
    start = floor if years is None else max(floor, end - pd.DateOffset(years=years))
    return start, end


def in_window(df: pd.DataFrame | None, freq: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Rows whose period overlaps [start, end]. Underlying data are never modified."""
    if df is None or df.empty:
        return pd.DataFrame(columns=[] if df is None else df.columns)
    ends = df["period"].map(lambda p: period_end(p, freq)) if freq != "D" else df["date"]
    return df[(ends >= start) & (df["date"] <= end)]


# ---------------------------------------------------------------- formatting
MINUS = "−"


def fmt_num(v: float | None, decimals: int = 1, signed: bool = False) -> str:
    if v is None or pd.isna(v):
        return "n/a"
    s = f"{v:+,.{decimals}f}" if signed else f"{v:,.{decimals}f}"
    return s.replace("-", MINUS)


def fmt_period(period: str, freq: str) -> str:
    """Human-readable period label without spurious day precision."""
    if freq == "Q":
        y, q = period.split("-")
        return f"{q} {y}"
    if freq == "M":
        return pd.Timestamp(period + "-01").strftime("%b %Y")
    if freq == "D":
        return pd.Timestamp(period).strftime("%-d %b %Y")
    return str(period)


def fmt_utc(iso: str | None) -> str:
    if not iso:
        return "never"
    return pd.Timestamp(iso).strftime("%-d %b %Y, %H:%M UTC")


# ---------------------------------------------------------------- tidy export
def long_export(b: Bundle, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """All displayed series for the window in one tidy table (for the CSV download)."""
    rows = []

    def add(indicator, series_id, df, freq, unit, source, dataset, value_col="value", status_col="status"):
        w = in_window(df, freq, start, end)
        if w.empty:
            return
        rows.append(pd.DataFrame({
            "indicator": indicator, "series_id": series_id, "period": w["period"].values,
            "frequency": {"A": "annual", "Q": "quarterly", "M": "monthly", "D": "daily"}[freq],
            "value": w[value_col].values, "unit": unit,
            "status_flag": w[status_col].values if status_col in w else "",
            "source": source, "dataset": dataset,
        }))

    for spec in SERIES:
        if spec.role == "reference":
            continue
        src = "Eurostat" if spec.source == "eurostat" else "ECB"
        add(spec.name, spec.id, b.s(spec.id), spec.freq, spec.unit, src, spec.dataset)

    fx_d, fx_m = b.tables.get("fx_daily"), b.tables.get("fx_monthly")
    if fx_d is not None:
        add("USD/RON daily cross rate (derived)", "usd_ron_daily", fx_d, "D", "RON per 1 USD",
            "Derived from ECB", "EXR.D.RON.EUR.SP00.A / EXR.D.USD.EUR.SP00.A", value_col="usd_ron")
    if fx_m is not None:
        m = fx_m.assign(status=fx_m["complete"].map({True: "", False: "month-to-date"}))
        add("EUR/RON monthly average (derived)", "eur_ron_monthly_avg", m, "M", "RON per 1 EUR",
            "Derived from ECB", "EXR.D.RON.EUR.SP00.A", value_col="eur_ron")
        add("USD/RON monthly average (derived)", "usd_ron_monthly_avg", m, "M", "RON per 1 USD",
            "Derived from ECB", "EXR.D.RON.EUR.SP00.A / EXR.D.USD.EUR.SP00.A", value_col="usd_ron")
    ip = b.tables.get("industrial_production")
    if ip is not None:
        add("Industrial production y/y growth (derived)", "industrial_production_yoy", ip, "M",
            "% change on same month of previous year", "Derived from Eurostat", "sts_inpr_m", value_col="yoy_pct")
    tr = b.tables.get("trade")
    if tr is not None:
        tr = tr.assign(status=(tr["exports_status"] + " " + tr["imports_status"]).str.strip())
        for col, label, unit in [
            ("trade_balance_bn", "Merchandise trade balance", "EUR billions"),
            ("exports_t12m_bn", "Exports, trailing 12 months", "EUR billions"),
            ("imports_t12m_bn", "Imports, trailing 12 months", "EUR billions"),
            ("trade_balance_t12m_bn", "Trade balance, trailing 12 months", "EUR billions"),
            ("exports_yoy_pct", "Exports y/y growth", "% change on same month of previous year"),
            ("imports_yoy_pct", "Imports y/y growth", "% change on same month of previous year"),
            ("coverage_ratio_pct", "Export coverage ratio", "exports / imports x 100"),
        ]:
            add(f"{label} (derived)", col, tr, "M", unit, "Derived from Eurostat", "ext_st_27_2020msbec",
                value_col=col)
    if not rows:
        return pd.DataFrame()
    out = pd.concat(rows, ignore_index=True)
    return out[out["value"].notna()]
