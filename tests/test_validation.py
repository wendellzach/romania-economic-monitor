import copy
from datetime import datetime, timezone

import pandas as pd
import pytest

from config import SERIES_BY_ID
from src.validation import check_ecb_dimensions, check_eurostat_dimensions, validate_series

NOW = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
HICP = SERIES_BY_ID["hicp_yoy_ro"]
GDP = SERIES_BY_ID["gdp_real_yoy_ro"]


@pytest.fixture
def good(series_factory, months):
    p = months("2014-01", 154)  # through 2026-10
    return series_factory(p, [2.0 + (i % 7) * 0.5 for i in range(len(p))])


def test_valid_series_passes(good):
    errors, warnings = validate_series(good, HICP, now=NOW)
    assert errors == [] and warnings == []


def test_empty_series_rejected():
    df = pd.DataFrame(columns=["period", "date", "value", "status"])
    assert validate_series(df, HICP, now=NOW)[0] == ["no observations returned"]


def test_duplicate_observations_rejected(good):
    dup = pd.concat([good, good.iloc[[10]]]).sort_values("date", kind="stable").reset_index(drop=True)
    errors, _ = validate_series(dup, HICP, now=NOW)
    assert any("duplicate" in e for e in errors)


def test_unsorted_observations_rejected(good):
    errors, _ = validate_series(good.iloc[::-1].reset_index(drop=True), HICP, now=NOW)
    assert any("chronological" in e for e in errors)


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_nonfinite_values_rejected(good, bad):
    df = good.copy()
    df.loc[5, "value"] = bad
    errors, _ = validate_series(df, HICP, now=NOW)
    assert any("non-finite" in e for e in errors)


def test_implausible_values_rejected(good):
    df = good.copy()
    df.loc[5, "value"] = 500.0
    errors, _ = validate_series(df, HICP, now=NOW)
    assert any("plausible range" in e for e in errors)


def test_frequency_mismatch_rejected(series_factory):
    df = series_factory(["2014-Q1", "2014-Q2"], [1, 2], freq="Q")
    errors, _ = validate_series(df, HICP, now=NOW)  # HICP is monthly
    assert any("frequency" in e for e in errors)


def test_insufficient_history_rejected(series_factory, months):
    p = months("2019-01", 60)
    errors, _ = validate_series(series_factory(p, [1.0] * 60), HICP, now=NOW)
    assert any("history starts" in e for e in errors)


def test_truncated_response_rejected_against_previous(good):
    errors, _ = validate_series(good.iloc[:100].reset_index(drop=True), HICP, previous=good, now=NOW)
    assert any("truncated" in e for e in errors)


def test_latest_observation_going_backwards_rejected(good):
    errors, _ = validate_series(good.iloc[:-1].reset_index(drop=True), HICP, previous=good, now=NOW)
    assert any("older than previously stored" in e for e in errors)


def test_revisions_are_accepted(good):
    revised = good.copy()
    revised.loc[100, "value"] += 0.3
    assert validate_series(revised, HICP, previous=good, now=NOW)[0] == []


def test_missing_observation_is_a_warning_not_filled(good):
    gappy = good.drop(index=50).reset_index(drop=True)
    errors, warnings = validate_series(gappy, HICP, now=NOW)
    assert errors == []
    assert any("missing periods" in w for w in warnings)
    assert len(gappy) == len(good) - 1


def test_stale_series_warns(good):
    _, warnings = validate_series(good, HICP, now=datetime(2027, 12, 1, tzinfo=timezone.utc))
    assert any("days ago" in w for w in warnings)


# ---------------------------------------------------------------- source dimensions
def _payload(spec, labels_override=None, extra_codes=None):
    dims = list(spec.filters) + ["time"]
    dimension = {}
    for d in spec.filters:
        code = spec.filters[d]
        label = (labels_override or {}).get(d, spec.expected_labels.get(d, code))
        codes = {code: 0, **({c: i + 1 for i, c in enumerate(extra_codes or [])} if d == "unit" else {})}
        dimension[d] = {"category": {"index": codes, "label": {c: (label if c == code else c) for c in codes}}}
    dimension["freq"] = {"category": {"index": {"Q": 0}, "label": {"Q": spec.expected_labels.get("freq", "")}}}
    dims = ["freq"] + dims
    dimension["time"] = {"category": {"index": {"2026-Q3": 0}, "label": {"2026-Q3": "2026-Q3"}}}
    sizes = [len(dimension[d]["category"]["index"]) for d in dims]
    return {"id": dims, "size": sizes, "dimension": dimension, "value": {"0": 0.3}}


def test_gdp_series_definition_is_real_yoy_seasonally_adjusted():
    assert GDP.dataset == "namq_10_gdp"
    assert GDP.filters["unit"] == "CLV_PCH_SM"  # not CLV_PCH_PRE (q/q) or CP_MEUR (nominal)
    assert GDP.filters["na_item"] == "B1GQ" and GDP.filters["s_adj"] == "SCA"
    assert "same period in previous year" in GDP.expected_labels["unit"]


def test_gdp_dimension_check_passes_for_correct_payload():
    assert check_eurostat_dimensions(_payload(GDP), GDP) == []


def test_gdp_dimension_check_rejects_quarter_on_quarter_series():
    bad = _payload(GDP, labels_override={"unit": "Chain linked volumes, percentage change on previous period"})
    assert any("unit" in e for e in check_eurostat_dimensions(bad, GDP))


def test_dimension_check_rejects_multiple_series():
    bad = _payload(GDP, extra_codes=["CLV_PCH_PRE"])
    assert any("not filtered to a single code" in e for e in check_eurostat_dimensions(bad, GDP))


def test_dimension_check_rejects_wrong_geography():
    bad = copy.deepcopy(_payload(GDP))
    bad["dimension"]["geo"]["category"]["index"] = {"BG": 0}
    assert any("geography" in e for e in check_eurostat_dimensions(bad, GDP))


def test_inflation_series_definition():
    assert HICP.dataset == "prc_hicp_minr"
    assert HICP.filters == {"geo": "RO", "coicop18": "TOTAL", "unit": "RCH_A"}  # annual rate, all items
    archived = SERIES_BY_ID["hicp_yoy_ro_archived"]
    assert archived.filters["unit"] == "RCH_A" and archived.filters["coicop"] == "CP00"
    assert not archived.required and archived.role == "reference"


def test_trade_series_cover_world_and_all_products():
    for sid in ("exports_ro", "imports_ro"):
        f = SERIES_BY_ID[sid].filters
        assert f["partner"] == "WORLD" and f["bclas_bec"] == "TOTAL" and f["indic_et"] == "TRD_VAL"


def test_ecb_dimension_check():
    spec = SERIES_BY_ID["ecb_ron_per_eur"]
    raw = pd.DataFrame({k: [v, v] for k, v in spec.expected_labels.items()})
    assert check_ecb_dimensions(raw, spec) == []
    raw.loc[1, "CURRENCY"] = "USD"
    assert any("CURRENCY" in e for e in check_ecb_dimensions(raw, spec))
