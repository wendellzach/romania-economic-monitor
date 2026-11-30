"""Create data/verification.csv with one *Pending* check per series and recalculation.

Usage: python scripts/init_verification.py [--force]
Refuses to overwrite an existing register unless --force is given (it never fills in results).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import DATA_DIR, VERIFICATION_FILE  # noqa: E402
from src.data_loader import load_bundle  # noqa: E402
from src.storage import atomic_write_csv  # noqa: E402
from src.verification import pending_template  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if VERIFICATION_FILE.exists() and not args.force:
        print(f"{VERIFICATION_FILE} exists; use --force to replace it (recorded checks would be lost).")
        return 1
    tpl = pending_template(load_bundle(DATA_DIR, verification_file=None))
    atomic_write_csv(VERIFICATION_FILE, tpl)
    print(f"Wrote {len(tpl)} pending checks to {VERIFICATION_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
