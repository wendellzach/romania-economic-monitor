"""ECB Data Portal (SDMX CSV) retrieval and parsing for euro reference exchange rates."""
from __future__ import annotations

import io

import pandas as pd

from config import SeriesSpec
from src.eurostat import SourceFormatError
from src.http_utils import get_with_retry

# Columns kept in the raw extract (the full response repeats long metadata on every row).
RAW_COLUMNS = ["KEY", "FREQ", "CURRENCY", "CURRENCY_DENOM", "EXR_TYPE", "EXR_SUFFIX", "TIME_PERIOD",
               "OBS_VALUE", "OBS_STATUS", "OBS_CONF", "TITLE", "UNIT", "UNIT_MULT", "DECIMALS"]


def fetch(spec: SeriesSpec) -> tuple[str, pd.DataFrame]:
    """Return (exact request URL, raw extract with identifying columns)."""
    resp = get_with_retry(spec.base_url, spec.request_params(), timeout=90)
    try:
        df = pd.read_csv(io.StringIO(resp.text), dtype=str, keep_default_na=False)
    except Exception as exc:  # noqa: BLE001 - any parse failure means an unusable response
        raise SourceFormatError(f"{spec.id}: response is not valid CSV ({exc})") from exc
    missing = [c for c in ("TIME_PERIOD", "OBS_VALUE") if c not in df.columns]
    if missing:
        raise SourceFormatError(f"{spec.id}: CSV lacks columns {missing}")
    return resp.url, df[[c for c in RAW_COLUMNS if c in df.columns]]


def dimension_values(raw: pd.DataFrame) -> dict[str, list[str]]:
    keys = ["FREQ", "CURRENCY", "CURRENCY_DENOM", "EXR_TYPE", "EXR_SUFFIX", "UNIT_MULT"]
    return {k: sorted(raw[k].unique().tolist()) for k in keys if k in raw.columns}


def parse(raw: pd.DataFrame, spec: SeriesSpec) -> tuple[pd.DataFrame, dict]:
    """Tidy daily frame: ``period`` (YYYY-MM-DD), ``date``, ``value``, ``status``.

    Rows with an empty value are dropped and counted (never filled).
    """
    values = pd.to_numeric(raw["OBS_VALUE"].replace("", None), errors="coerce")
    df = pd.DataFrame({
        "period": raw["TIME_PERIOD"].astype(str),
        "value": values.astype(float),
        # OBS_STATUS "A" = normal value; only other codes (e.g. "E" estimated, "P" provisional) are flags.
        "status": raw.get("OBS_STATUS", pd.Series([""] * len(raw))).astype(str).replace({"A": ""}).str.lower(),
    })
    n_blank = int(df["value"].isna().sum())
    df = df[df["value"].notna()].copy()
    df.insert(1, "date", pd.to_datetime(df["period"], format="%Y-%m-%d", errors="coerce"))
    if df["date"].isna().any():
        raise SourceFormatError(f"{spec.id}: unparseable dates {df.loc[df['date'].isna(), 'period'].tolist()[:5]}")
    df = df.sort_values("date", kind="stable").reset_index(drop=True)
    info = {
        "labels": {"title": raw["TITLE"].iloc[0] if "TITLE" in raw and len(raw) else "",
                   "unit": raw["UNIT"].iloc[0] if "UNIT" in raw and len(raw) else "",
                   "decimals": raw["DECIMALS"].iloc[0] if "DECIMALS" in raw and len(raw) else ""},
        "dimension_values": dimension_values(raw),
        "blank_values_dropped": n_blank,
        "source_last_updated": None,
        "empty_periods": [],
    }
    return df, info
