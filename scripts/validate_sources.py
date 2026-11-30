"""Phase A source validation for the Romania Economic Monitor.

Executes a real API request for every underlying official source series, checks that
the returned dimensions match the intended statistical definition, and records the
working URL, coverage, latest observation and status flags.

Usage:
    python scripts/validate_sources.py            # prints a summary table
    python scripts/validate_sources.py --json out.json

No API keys are required. Exit code is 1 if any series fails validation.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
from datetime import datetime, timezone

import pandas as pd
import requests

EUROSTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
ECB = "https://data-api.ecb.europa.eu/service/data/"
TIMEOUT = 90

# id, dataset, filters, expected labels (substring checks on returned dimension labels)
EUROSTAT_SERIES = [
    ("gdp_real_yoy_ro", "namq_10_gdp",
     {"geo": "RO", "na_item": "B1GQ", "unit": "CLV_PCH_SM", "s_adj": "SCA", "sinceTimePeriod": "2014-Q1"},
     {"unit": "same period in previous year", "s_adj": "Seasonally and calendar adjusted", "freq": "Quarterly"}),
    ("hicp_yoy_ro", "prc_hicp_minr",
     {"geo": "RO", "coicop18": "TOTAL", "unit": "RCH_A", "sinceTimePeriod": "2014-01"},
     {"unit": "Annual rate of change", "coicop18": "Total", "freq": "Monthly"}),
    ("hicp_yoy_ro_archived", "prc_hicp_manr",
     {"geo": "RO", "coicop": "CP00", "unit": "RCH_A", "sinceTimePeriod": "2014-01"},
     {"unit": "Annual rate of change", "coicop": "All-items HICP", "freq": "Monthly"}),
    ("unemployment_ro", "une_rt_m",
     {"geo": "RO", "s_adj": "SA", "age": "TOTAL", "sex": "T", "unit": "PC_ACT", "sinceTimePeriod": "2014-01"},
     {"unit": "labour force", "s_adj": "Seasonally adjusted", "sex": "Total", "freq": "Monthly"}),
    ("industrial_production_ro", "sts_inpr_m",
     {"geo": "RO", "indic_bt": "PRD", "nace_r2": "B-D", "s_adj": "SCA", "unit": "I21", "sinceTimePeriod": "2014-01"},
     {"unit": "2021=100", "s_adj": "Seasonally and calendar adjusted", "freq": "Monthly"}),
    ("budget_balance_ro", "gov_10dd_edpt1",
     {"geo": "RO", "na_item": "B9", "sector": "S13", "unit": "PC_GDP"},
     {"na_item": "Net lending", "sector": "General government", "unit": "GDP", "freq": "Annual"}),
    ("gov_debt_ro", "gov_10q_ggdebt",
     {"geo": "RO", "na_item": "GD", "sector": "S13", "unit": "PC_GDP"},
     {"na_item": "consolidated gross debt", "sector": "General government", "unit": "GDP", "freq": "Quarterly"}),
    ("exports_ro", "ext_st_27_2020msbec",
     {"geo": "RO", "stk_flow": "EXP", "indic_et": "TRD_VAL", "partner": "WORLD", "bclas_bec": "TOTAL",
      "sinceTimePeriod": "2014-01"},
     {"stk_flow": "Exports", "partner": "All countries of the world", "bclas_bec": "Total", "indic_et": "million"}),
    ("imports_ro", "ext_st_27_2020msbec",
     {"geo": "RO", "stk_flow": "IMP", "indic_et": "TRD_VAL", "partner": "WORLD", "bclas_bec": "TOTAL",
      "sinceTimePeriod": "2014-01"},
     {"stk_flow": "Imports", "partner": "All countries of the world", "bclas_bec": "Total", "indic_et": "million"}),
    # Optional EU-27 comparison series (official Eurostat aggregates)
    ("gdp_real_yoy_eu27", "namq_10_gdp",
     {"geo": "EU27_2020", "na_item": "B1GQ", "unit": "CLV_PCH_SM", "s_adj": "SCA", "sinceTimePeriod": "2014-Q1"},
     {"geo": "European Union - 27"}),
    ("hicp_yoy_eu27", "prc_hicp_minr",
     {"geo": "EU27_2020", "coicop18": "TOTAL", "unit": "RCH_A", "sinceTimePeriod": "2014-01"},
     {"geo": "European Union - 27"}),
    ("unemployment_eu27", "une_rt_m",
     {"geo": "EU27_2020", "s_adj": "SA", "age": "TOTAL", "sex": "T", "unit": "PC_ACT", "sinceTimePeriod": "2014-01"},
     {"geo": "European Union - 27"}),
]

ECB_SERIES = [
    ("ecb_ron_per_eur", "EXR/D.RON.EUR.SP00.A", {"CURRENCY": "RON", "CURRENCY_DENOM": "EUR", "FREQ": "D"}),
    ("ecb_usd_per_eur", "EXR/D.USD.EUR.SP00.A", {"CURRENCY": "USD", "CURRENCY_DENOM": "EUR", "FREQ": "D"}),
]


def fetch_eurostat(dataset: str, params: dict) -> tuple[str, dict]:
    r = requests.get(EUROSTAT + dataset, params=params, timeout=TIMEOUT)
    r.raise_for_status()
    return r.url, r.json()


def check_eurostat(sid, dataset, params, expect):
    url, j = fetch_eurostat(dataset, params)
    errors = []
    if "error" in j:
        return {"id": sid, "ok": False, "url": url, "errors": [str(j["error"])]}
    labels = {}
    for dim, size in zip(j["id"], j["size"]):
        cat = j["dimension"][dim]["category"]
        if dim != "time":
            if size != 1:
                errors.append(f"dimension {dim} not uniquely filtered ({size} codes)")
            labels[dim] = next(iter(cat["label"].values()))
    for dim, needle in expect.items():
        if needle.lower() not in labels.get(dim, "").lower():
            errors.append(f"{dim} label '{labels.get(dim)}' does not contain '{needle}'")
    geo_expected = params["geo"]
    if list(j["dimension"]["geo"]["category"]["index"]) != [geo_expected]:
        errors.append("unexpected geography")
    tindex = j["dimension"]["time"]["category"]["index"]
    inv = {v: k for k, v in tindex.items()}
    values = {inv[int(k)]: v for k, v in j["value"].items()}
    status = {inv[int(k)]: v for k, v in j.get("status", {}).items()}
    obs = sorted(values)
    nonfinite = [k for k, v in values.items() if v is None or not math.isfinite(float(v))]
    if not obs:
        errors.append("no observations")
    if nonfinite:
        errors.append(f"non-finite values at {nonfinite[:5]}")
    gaps = [t for t in sorted(tindex, key=tindex.get) if obs and t > obs[0] and t not in values]
    return {
        "id": sid, "source": "Eurostat", "dataset": dataset, "ok": not errors, "url": url,
        "labels": labels, "n_obs": len(obs),
        "first_obs": obs[0] if obs else None, "latest_obs": obs[-1] if obs else None,
        "latest_value": values[obs[-1]] if obs else None,
        "status_flags": {f: sum(1 for v in status.values() if v == f) for f in sorted(set(status.values()))},
        "flagged_periods_recent": {k: status[k] for k in sorted(status)[-6:]},
        "trailing_empty_periods": gaps, "dataset_updated": j.get("updated"), "errors": errors,
    }


def check_ecb(sid, key, expect):
    r = requests.get(ECB + key, params={"startPeriod": "2014-12-01", "format": "csvdata"}, timeout=TIMEOUT)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    errors = [f"{c}={df[c].unique().tolist()}" for c, v in expect.items() if set(df[c].unique()) != {v}]
    s = df.set_index("TIME_PERIOD")["OBS_VALUE"]
    if s.index.duplicated().any():
        errors.append("duplicate dates")
    if s.isna().any() or not s.map(math.isfinite).all():
        errors.append("non-finite values")
    return {
        "id": sid, "source": "ECB", "dataset": key, "ok": not errors, "url": r.url,
        "labels": {"title": df["TITLE"].iloc[0], "unit": df["UNIT"].iloc[0], "decimals": int(df["DECIMALS"].iloc[0])},
        "n_obs": int(s.size), "first_obs": s.index.min(), "latest_obs": s.index.max(),
        "latest_value": float(s.loc[s.index.max()]),
        "status_flags": df["OBS_STATUS"].value_counts().to_dict(), "errors": errors,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="write full results to this path")
    args = ap.parse_args()
    results = []
    for spec in EUROSTAT_SERIES:
        try:
            results.append(check_eurostat(*spec))
        except Exception as exc:  # noqa: BLE001 - report every failure
            results.append({"id": spec[0], "ok": False, "errors": [repr(exc)]})
    for spec in ECB_SERIES:
        try:
            results.append(check_ecb(*spec))
        except Exception as exc:  # noqa: BLE001
            results.append({"id": spec[0], "ok": False, "errors": [repr(exc)]})

    print(f"{'series':28} {'ok':3} {'n':>5} {'first':>10} {'latest':>10} {'value':>10}")
    for r in results:
        print(f"{r['id']:28} {'Y' if r['ok'] else 'N':3} {r.get('n_obs', 0):>5} "
              f"{str(r.get('first_obs')):>10} {str(r.get('latest_obs')):>10} {str(r.get('latest_value')):>10}")
        for e in r.get("errors", []):
            print("    ERROR:", e)
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"validated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       "results": results}, fh, indent=2, default=str)
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
