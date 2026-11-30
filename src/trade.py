"""Merchandise trade derived indicators (Eurostat ITGS, partner = WORLD, all products)."""
from __future__ import annotations

import pandas as pd

from src.transformations import trailing_sum, yoy_pct_change

_DIVISOR_TO_BILLIONS = {"million": 1_000.0, "thousand": 1_000_000.0, "billion": 1.0}


def to_eur_billions(values: pd.Series, unit_label: str) -> pd.Series:
    """Convert euro-denominated values to EUR billions using the unit stated by the source."""
    label = unit_label.lower()
    if "euro" not in label and "eur " not in label:
        raise ValueError(f"unit {unit_label!r} is not euro-denominated")
    for word, divisor in _DIVISOR_TO_BILLIONS.items():
        if word in label:
            return values / divisor
    raise ValueError(f"cannot determine magnitude of unit {unit_label!r}")


def build_trade_table(exports: pd.DataFrame, imports: pd.DataFrame, unit_label: str) -> pd.DataFrame:
    """Monthly exports, imports and derived balance, T12M totals, y/y growth and coverage ratio.

    Inputs are tidy frames (period, date, value, status) of the official aggregate series
    (partner WORLD, product TOTAL). No partner or product breakdowns are summed, so nothing
    is double-counted.
    """
    e = exports.set_index("date")
    i = imports.set_index("date")
    idx = e.index.union(i.index).sort_values()
    out = pd.DataFrame(index=idx)
    out.index.name = "date"
    out["exports_bn"] = to_eur_billions(e["value"].reindex(idx), unit_label)
    out["imports_bn"] = to_eur_billions(i["value"].reindex(idx), unit_label)
    out["trade_balance_bn"] = out["exports_bn"] - out["imports_bn"]
    out["exports_t12m_bn"] = trailing_sum(out["exports_bn"])
    out["imports_t12m_bn"] = trailing_sum(out["imports_bn"])
    out["trade_balance_t12m_bn"] = out["exports_t12m_bn"] - out["imports_t12m_bn"]
    out["exports_yoy_pct"] = yoy_pct_change(out["exports_bn"])
    out["imports_yoy_pct"] = yoy_pct_change(out["imports_bn"])
    out["coverage_ratio_pct"] = out["exports_bn"] / out["imports_bn"] * 100.0
    out["coverage_ratio_t12m_pct"] = out["exports_t12m_bn"] / out["imports_t12m_bn"] * 100.0
    out["exports_status"] = e["status"].reindex(idx).fillna("")
    out["imports_status"] = i["status"].reindex(idx).fillna("")
    out.insert(0, "period", out.index.strftime("%Y-%m"))
    out = out.reset_index()
    return out[["period", "date"] + [c for c in out.columns if c not in ("period", "date")]]
