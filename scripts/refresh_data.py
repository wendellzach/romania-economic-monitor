"""Run the full data refresh (used by GitHub Actions and locally).

Usage:
    python scripts/refresh_data.py [--trigger github-actions] [--data-dir data] [--strict]

Exit codes: 0 = success or partial (last-known-good retained, failure recorded in metadata);
1 = every required series failed, or --strict and the refresh was not fully successful.
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import DATA_DIR  # noqa: E402
from src.pipeline import refresh  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=DATA_DIR)
    ap.add_argument("--trigger", default="local")
    ap.add_argument("--strict", action="store_true", help="exit 1 unless every required series succeeded")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    meta = refresh(args.data_dir, trigger=args.trigger)
    print(f"\nOverall status: {meta['overall_status'].upper()}  (attempted {meta['last_attempted_refresh_utc']}, "
          f"last fully successful {meta['last_successful_refresh_utc']})")
    print(f"{'series':26} {'status':7} {'source':16} {'n':>5} {'first':>10} {'latest':>10} {'value':>10} new rev")
    for sid, e in meta["series"].items():
        print(f"{sid:26} {e['status']:7} {e.get('data_source', ''):16} {e.get('n_obs', 0):>5} "
              f"{str(e.get('first_obs')):>10} {str(e.get('latest_obs')):>10} {str(e.get('latest_value')):>10} "
              f"{e.get('n_new_periods', 0):>3} {e.get('n_revised_periods', 0):>3}")
        for msg in e.get("errors", []):
            print(f"    ERROR   {msg}")
        for msg in e.get("warnings", []):
            print(f"    warning {msg}")
    for name, d in meta["derived"].items():
        print(f"derived {name:18} {d['status']:7} rows={d.get('rows')} latest={d.get('latest_period')} "
              f"{d.get('error', '')}")
    if meta["overall_status"] == "failed":
        return 1
    if args.strict and meta["overall_status"] != "success":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
