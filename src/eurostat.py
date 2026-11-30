"""Eurostat Statistics API (JSON-stat 2.0) retrieval and parsing."""
from __future__ import annotations

import pandas as pd

from config import SeriesSpec
from src.http_utils import FetchError, get_with_retry
from src.transformations import period_to_timestamp


class SourceFormatError(ValueError):
    """The response was retrieved but does not have the expected structure."""


def fetch(spec: SeriesSpec) -> tuple[str, dict]:
    """Return (exact request URL, decoded JSON-stat payload)."""
    resp = get_with_retry(spec.base_url, spec.request_params(), timeout=90)
    try:
        payload = resp.json()
    except ValueError as exc:
        raise FetchError(f"{resp.url} -> response is not valid JSON: {exc}") from exc
    if "error" in payload:
        raise FetchError(f"{resp.url} -> Eurostat error: {payload['error']}")
    return resp.url, payload


def dimension_labels(payload: dict) -> dict[str, str]:
    """Label of the single selected code for every non-time dimension (first code if several)."""
    out = {}
    for dim in payload.get("id", []):
        if dim == "time":
            continue
        labels = payload["dimension"][dim]["category"].get("label", {})
        out[dim] = next(iter(labels.values()), "")
    return out


def dimension_sizes(payload: dict) -> dict[str, int]:
    return dict(zip(payload.get("id", []), payload.get("size", [])))


def _as_mapping(obj) -> dict[int, object]:
    """JSON-stat ``value``/``status`` may be a sparse dict or a dense list."""
    if obj is None:
        return {}
    if isinstance(obj, list):
        return {i: v for i, v in enumerate(obj) if v is not None}
    return {int(k): v for k, v in obj.items()}


def parse(payload: dict, spec: SeriesSpec) -> tuple[pd.DataFrame, dict]:
    """Convert a single-series JSON-stat payload into a tidy frame.

    Returns columns ``period`` (official period label), ``date`` (period start),
    ``value`` and ``status`` (Eurostat observation flag, e.g. ``p`` = provisional).
    Periods present on the time axis without a value are reported, not filled.
    """
    try:
        dims, sizes = payload["id"], payload["size"]
        time_index = payload["dimension"]["time"]["category"]["index"]
    except (KeyError, TypeError) as exc:
        raise SourceFormatError(f"{spec.id}: missing JSON-stat structure ({exc})") from exc
    others = [s for d, s in zip(dims, sizes) if d != "time"]
    if any(s != 1 for s in others):
        raise SourceFormatError(f"{spec.id}: filters do not select a single series (sizes {dict(zip(dims, sizes))})")
    if isinstance(time_index, list):
        time_index = {p: i for i, p in enumerate(time_index)}
    pos_to_period = {v: k for k, v in time_index.items()}
    values = _as_mapping(payload.get("value"))
    status = _as_mapping(payload.get("status"))

    rows = []
    for pos, val in values.items():
        if pos not in pos_to_period:
            raise SourceFormatError(f"{spec.id}: value index {pos} outside time axis")
        rows.append((pos_to_period[pos], float(val), str(status.get(pos, "") or "")))
    df = pd.DataFrame(rows, columns=["period", "value", "status"])
    df.insert(1, "date", [period_to_timestamp(p, spec.freq) for p in df["period"]])
    df = df.sort_values("date", kind="stable").reset_index(drop=True)

    observed = set(df["period"])
    empty_periods = sorted(p for p in time_index if p not in observed)
    info = {
        "labels": dimension_labels(payload),
        "dataset_label": payload.get("label"),
        "source_last_updated": payload.get("updated"),
        "empty_periods": empty_periods,
    }
    return df, info
