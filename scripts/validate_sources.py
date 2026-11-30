"""Validate every official source series against the live APIs without writing any data.

Performs a real request for each series in ``config.SERIES``, checks dimensions/labels,
frequency, duplicates, ordering, finiteness, plausible ranges and historical coverage,
and reports the exact working URL and first/latest observations.

Usage:
    python scripts/validate_sources.py [--json docs/phase_a_source_validation.json]

Exit code 1 if any required series fails.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import SERIES  # noqa: E402
from src.pipeline import fetch_and_validate  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="write full results to this path")
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    results = []
    print(f"{'series':26} {'ok':3} {'n':>5} {'first':>10} {'latest':>10} {'value':>10}")
    for spec in SERIES:
        r = fetch_and_validate(spec, now=now)
        df = r.df
        row = {
            "id": spec.id, "source": spec.source, "dataset": spec.dataset, "role": spec.role,
            "required": spec.required, "ok": r.ok, "url": r.url, "labels": r.info.get("labels"),
            "n_obs": int(len(df)) if df is not None else 0,
            "first_obs": df["period"].iloc[0] if df is not None and len(df) else None,
            "latest_obs": df["period"].iloc[-1] if df is not None and len(df) else None,
            "latest_value": float(df["value"].iloc[-1]) if df is not None and len(df) else None,
            "status_flags": df["status"].value_counts().to_dict() if df is not None else {},
            "source_last_updated": r.info.get("source_last_updated"),
            "errors": r.errors, "warnings": r.warnings,
        }
        results.append(row)
        print(f"{spec.id:26} {'Y' if r.ok else 'N':3} {row['n_obs']:>5} {str(row['first_obs']):>10} "
              f"{str(row['latest_obs']):>10} {str(row['latest_value']):>10}")
        for e in r.errors:
            print("    ERROR  ", e)
        for w in r.warnings:
            print("    warning", w)
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"validated_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "results": results},
                      fh, indent=2, default=str)
    return 0 if all(r["ok"] for r in results if r["required"]) else 1


if __name__ == "__main__":
    sys.exit(main())
