"""Atomic file writes and loading of stored (last-known-good) series."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pandas as pd


def atomic_write_text(path: Path, text: str) -> None:
    """Write via a temporary file in the same directory, then rename (atomic on POSIX)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def atomic_write_json(path: Path, obj) -> None:
    atomic_write_text(path, json.dumps(obj, indent=1, ensure_ascii=False, default=str) + "\n")


def atomic_write_csv(path: Path, df: pd.DataFrame) -> None:
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]):
            out[col] = out[col].dt.strftime("%Y-%m-%d")
    atomic_write_text(path, out.to_csv(index=False, float_format="%.10g", lineterminator="\n"))


def read_series_csv(path: Path) -> pd.DataFrame | None:
    """Load a stored tidy series (period, date, value, status); ``None`` if absent."""
    path = Path(path)
    if not path.exists():
        return None
    df = pd.read_csv(path, dtype={"period": str, "status": str}, keep_default_na=False,
                     na_values={"value": [""]})
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d")
    df["value"] = df["value"].astype(float)
    df["status"] = df["status"].fillna("").astype(str)
    return df


def read_table_csv(path: Path, date_cols: tuple[str, ...] = ("date",)) -> pd.DataFrame | None:
    path = Path(path)
    if not path.exists():
        return None
    df = pd.read_csv(path, dtype={"period": str}, keep_default_na=True)
    for c in date_cols:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], format="%Y-%m-%d")
    for c in [c for c in df.columns if c == "status" or c.endswith("_status")]:
        df[c] = df[c].fillna("").astype(str)
    return df


def read_json(path: Path) -> dict | None:
    path = Path(path)
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
