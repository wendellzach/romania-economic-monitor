"""Refresh pipeline: retrieve -> validate -> store (atomically) -> derive -> record metadata.

Runs independently of the Streamlit app (``scripts/refresh_data.py``) and is reused by the
dashboard's "Refresh now" button with a session-local data directory.

Guarantees
----------
* A series is only overwritten after its new response passes every validation check.
* If retrieval or validation fails, the previous file is kept (last-known-good) and the
  failure is recorded in ``refresh_metadata.json``.
* ``last_successful_refresh_utc`` only advances when every *required* series succeeded,
  whether or not any values changed.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import pandas as pd

from config import (DATA_DIR, METADATA_FILENAME, PROCESSED_SUBDIR, RAW_SUBDIR, RUN_LOG_LENGTH, SERIES,
                    SERIES_BY_ID, SeriesSpec)
from src import ecb, eurostat
from src.storage import atomic_write_csv, atomic_write_json, atomic_write_text, read_json, read_series_csv
from src.trade import build_trade_table
from src.transformations import monthly_average, usd_ron_cross, yoy_pct_change
from src.validation import check_ecb_dimensions, check_eurostat_dimensions, naive_utc, validate_series

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1
FetchFn = Callable[[SeriesSpec], tuple[str, object]]


def utc_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def default_fetch(spec: SeriesSpec) -> tuple[str, object]:
    return eurostat.fetch(spec) if spec.source == "eurostat" else ecb.fetch(spec)


def raw_path(data_dir: Path, spec: SeriesSpec) -> Path:
    return Path(data_dir) / RAW_SUBDIR / f"{spec.id}.{'json' if spec.source == 'eurostat' else 'csv'}"


def processed_path(data_dir: Path, series_id: str) -> Path:
    return Path(data_dir) / PROCESSED_SUBDIR / f"{series_id}.csv"


@dataclass
class FetchResult:
    spec: SeriesSpec
    url: str | None = None
    raw: object = None
    df: pd.DataFrame | None = None
    info: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors and self.df is not None


def fetch_and_validate(spec: SeriesSpec, previous: pd.DataFrame | None = None,
                       now: datetime | None = None, fetch_fn: FetchFn | None = None) -> FetchResult:
    """Retrieve one series and run all structural and content checks. Never raises."""
    res = FetchResult(spec)
    try:
        res.url, res.raw = (fetch_fn or default_fetch)(spec)
        if spec.source == "eurostat":
            res.errors += check_eurostat_dimensions(res.raw, spec)
            if not res.errors:
                res.df, res.info = eurostat.parse(res.raw, spec)
        else:
            res.errors += check_ecb_dimensions(res.raw, spec)
            if not res.errors:
                res.df, res.info = ecb.parse(res.raw, spec)
        if res.df is not None:
            errs, warns = validate_series(res.df, spec, previous, now)
            res.errors += errs
            res.warnings += warns
            if res.info.get("empty_periods"):
                tail = [p for p in res.info["empty_periods"] if p > res.df["period"].iloc[-1]]
                if tail:
                    res.warnings.append(f"periods on source time axis not yet released: {tail}")
    except Exception as exc:  # noqa: BLE001 - every failure is reported, none is fatal
        res.errors.append(f"{type(exc).__name__}: {exc}")
    return res


def _diff(previous: pd.DataFrame | None, new: pd.DataFrame) -> tuple[list[str], list[str]]:
    """(new periods, revised periods) between stored and refreshed data."""
    if previous is None:
        return new["period"].tolist(), []
    old = previous.set_index("period")
    cur = new.set_index("period")
    added = [p for p in cur.index if p not in old.index]
    common = cur.index.intersection(old.index)
    revised = [p for p in common
               if round(cur.at[p, "value"], 10) != round(old.at[p, "value"], 10)
               or cur.at[p, "status"] != old.at[p, "status"]]
    return added, revised


def _summary(df: pd.DataFrame | None) -> dict:
    if df is None or df.empty:
        return {"n_obs": 0, "first_obs": None, "latest_obs": None, "latest_value": None, "latest_status_flag": None}
    return {
        "n_obs": int(len(df)),
        "first_obs": df["period"].iloc[0],
        "latest_obs": df["period"].iloc[-1],
        "latest_value": float(df["value"].iloc[-1]),
        "latest_status_flag": df["status"].iloc[-1] or None,
    }


def refresh_series(spec: SeriesSpec, data_dir: Path, now: datetime, prev_meta: dict | None,
                   fetch_fn: FetchFn | None = None) -> dict:
    previous = read_series_csv(processed_path(data_dir, spec.id))
    res = fetch_and_validate(spec, previous, now, fetch_fn)
    prev_entry = (prev_meta or {}).get("series", {}).get(spec.id, {})
    entry = {
        "id": spec.id, "name": spec.name, "source": "Eurostat" if spec.source == "eurostat" else "ECB",
        "dataset": spec.dataset, "role": spec.role, "required": spec.required, "freq": spec.freq,
        "unit": spec.unit, "request_url": res.url or prev_entry.get("request_url"),
        "attempted_utc": utc_iso(now),
        "errors": res.errors, "warnings": res.warnings,
    }
    if res.ok:
        added, revised = _diff(previous, res.df)
        if spec.source == "eurostat":
            atomic_write_text(raw_path(data_dir, spec), json.dumps(res.raw, indent=1, ensure_ascii=False) + "\n")
        else:
            atomic_write_csv(raw_path(data_dir, spec), res.raw)
        atomic_write_csv(processed_path(data_dir, spec.id), res.df)
        entry.update(status="ok", data_source="fresh", last_success_utc=utc_iso(now),
                     source_last_updated=res.info.get("source_last_updated"),
                     labels=res.info.get("labels"), new_periods=added[-24:], n_new_periods=len(added),
                     revised_periods=revised[-24:], n_revised_periods=len(revised),
                     values_changed=bool(added or revised), **_summary(res.df))
        log.info("%s: ok, %d obs, latest %s (%d new, %d revised)", spec.id, len(res.df),
                 res.df["period"].iloc[-1], len(added), len(revised))
    else:
        entry.update(status="failed", data_source="last_known_good" if previous is not None else "none",
                     last_success_utc=prev_entry.get("last_success_utc"),
                     source_last_updated=prev_entry.get("source_last_updated"),
                     labels=prev_entry.get("labels"), values_changed=False, **_summary(previous))
        log.error("%s: FAILED (%s); %s", spec.id, "; ".join(res.errors),
                  "keeping last-known-good data" if previous is not None else "no previous data available")
    return entry


# ---------------------------------------------------------------- derived datasets
def _series(data_dir: Path, sid: str) -> pd.DataFrame:
    df = read_series_csv(processed_path(data_dir, sid))
    if df is None or df.empty:
        raise FileNotFoundError(f"no stored data for {sid}")
    return df


def _derive_fx(data_dir: Path, now: datetime) -> dict[str, pd.DataFrame]:
    ron = _series(data_dir, "ecb_ron_per_eur").set_index("date")["value"]
    usd = _series(data_dir, "ecb_usd_per_eur").set_index("date")["value"]
    daily = usd_ron_cross(ron, usd)
    fx_daily = daily.reset_index()
    fx_daily.insert(0, "period", fx_daily["date"].dt.strftime("%Y-%m-%d"))
    return {"fx_daily": fx_daily, "fx_monthly": monthly_average(daily, naive_utc(now), ["eur_ron", "usd_ron"])}


def _derive_ip(data_dir: Path, now: datetime) -> dict[str, pd.DataFrame]:
    ip = _series(data_dir, "industrial_production_ro").set_index("date")
    tbl = pd.DataFrame({"period": ip["period"], "index_2021_100": ip["value"],
                        "yoy_pct": yoy_pct_change(ip["value"]), "status": ip["status"]})
    return {"industrial_production": tbl.reset_index()[["period", "date", "index_2021_100", "yoy_pct", "status"]]}


def _derive_trade(data_dir: Path, now: datetime) -> dict[str, pd.DataFrame]:
    unit_label = SERIES_BY_ID["exports_ro"].expected_labels["indic_et"]
    return {"trade": build_trade_table(_series(data_dir, "exports_ro"), _series(data_dir, "imports_ro"), unit_label)}


# group -> (input series, builder, output tables)
DERIVED = {
    "fx": (("ecb_ron_per_eur", "ecb_usd_per_eur"), _derive_fx, ("fx_daily", "fx_monthly")),
    "industrial_production": (("industrial_production_ro",), _derive_ip, ("industrial_production",)),
    "trade": (("exports_ro", "imports_ro"), _derive_trade, ("trade",)),
}


def build_derived(data_dir: Path, now: datetime, series_ids: set[str] | None = None) -> tuple[dict, dict]:
    """Compute derived tables from the stored (validated, last-known-good) source series.

    Only groups whose inputs are all in ``series_ids`` are built. Returns (tables, errors),
    where errors maps output table name -> message.
    """
    tables: dict[str, pd.DataFrame] = {}
    errors: dict[str, str] = {}
    for inputs, builder, outputs in DERIVED.values():
        if series_ids is not None and not set(inputs) <= series_ids:
            continue
        try:
            tables.update(builder(data_dir, now))
        except Exception as exc:  # noqa: BLE001
            errors.update({name: f"{type(exc).__name__}: {exc}" for name in outputs})
    return tables, errors


def _write_derived(data_dir: Path, tables: dict, errors: dict) -> dict:
    meta = {}
    for name, df in tables.items():
        atomic_write_csv(processed_path(data_dir, name), df)
        meta[name] = {"status": "ok", "rows": int(len(df)), "first_period": df["period"].iloc[0],
                      "latest_period": df["period"].iloc[-1]}
    if "fx_monthly" in tables:
        meta["fx_monthly"]["latest_period_complete"] = bool(tables["fx_monthly"]["complete"].iloc[-1])
    for name, err in errors.items():
        meta[name] = {"status": "failed", "error": err}
        log.error("derived %s failed: %s (previous file kept)", name, err)
    return meta


# ---------------------------------------------------------------- orchestration
def refresh(data_dir: Path = DATA_DIR, series: list[SeriesSpec] | None = None, now: datetime | None = None,
            trigger: str = "local", fetch_fn: FetchFn | None = None,
            on_progress: Callable[[int, int, dict], None] | None = None) -> dict:
    """Run a full refresh and write ``refresh_metadata.json``. Returns the metadata dict.

    ``on_progress(i, n, entry)`` is called after each series (used by the dashboard's
    Refresh Now button to display progress).
    """
    data_dir = Path(data_dir)
    series = series if series is not None else SERIES
    now = now or datetime.now(timezone.utc)
    meta_path = data_dir / METADATA_FILENAME
    prev_meta = read_json(meta_path) or {}

    entries = {}
    for i, spec in enumerate(series, 1):
        entries[spec.id] = refresh_series(spec, data_dir, now, prev_meta, fetch_fn)
        if on_progress:
            on_progress(i, len(series), entries[spec.id])
    derived_meta = _write_derived(data_dir, *build_derived(data_dir, now, {s.id for s in series}))

    required = [e for e in entries.values() if e["required"]]
    req_failed = [e["id"] for e in required if e["status"] != "ok"]
    opt_failed = [e["id"] for e in entries.values() if not e["required"] and e["status"] != "ok"]
    derived_failed = [k for k, v in derived_meta.items() if v["status"] != "ok"]
    if not req_failed and not derived_failed:
        overall = "success"
    elif len(req_failed) == len(required):
        overall = "failed"
    else:
        overall = "partial"

    run = {
        "attempted_utc": utc_iso(now), "trigger": trigger, "status": overall,
        "n_ok": sum(e["status"] == "ok" for e in entries.values()), "n_series": len(entries),
        "failed_required": req_failed, "failed_optional": opt_failed, "failed_derived": derived_failed,
        "series_with_new_data": [e["id"] for e in entries.values() if e.get("n_new_periods")],
        "series_with_revisions": [e["id"] for e in entries.values() if e.get("n_revised_periods")],
    }
    meta = {
        "schema_version": SCHEMA_VERSION,
        "timezone": "UTC",
        "last_attempted_refresh_utc": utc_iso(now),
        "last_successful_refresh_utc": utc_iso(now) if overall == "success"
        else prev_meta.get("last_successful_refresh_utc"),
        "overall_status": overall,
        "trigger": trigger,
        "failed_required_series": req_failed,
        "failed_optional_series": opt_failed,
        "series": {**prev_meta.get("series", {}), **entries},
        "derived": {**prev_meta.get("derived", {}), **derived_meta},
        "recent_runs": ([run] + prev_meta.get("recent_runs", []))[:RUN_LOG_LENGTH],
    }
    atomic_write_json(meta_path, meta)
    log.info("refresh %s: %d/%d series ok; failed required=%s optional=%s derived=%s", overall,
             run["n_ok"], run["n_series"], req_failed, opt_failed, derived_failed)
    return meta
