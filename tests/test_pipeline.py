"""Refresh behaviour: failed requests, last-known-good preservation, metadata generation, retries."""
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
import requests

from config import SeriesSpec
from src import pipeline
from src.http_utils import FetchError, get_with_retry
from src.storage import read_json, read_series_csv

T0 = datetime(2026, 11, 30, 15, 0, tzinfo=timezone.utc)

# Synthetic test-only series (never written to the real data directory).
SPEC_A = SeriesSpec(id="test_a", source="eurostat", dataset="fake_ds", freq="M",
                    filters={"geo": "RO", "unit": "U"}, expected_labels={"unit": "Unit label"}, bounds=(-100, 100))
SPEC_B = SeriesSpec(id="test_b", source="eurostat", dataset="fake_ds", freq="M",
                    filters={"geo": "RO", "unit": "U"}, expected_labels={"unit": "Unit label"}, bounds=(-100, 100))
SPEC_OPT = SeriesSpec(id="test_opt", source="eurostat", dataset="fake_ds", freq="M",
                      filters={"geo": "RO", "unit": "U"}, expected_labels={"unit": "Unit label"},
                      bounds=(-100, 100), required=False)


def jsonstat(n=150, start="2014-01", offset=0.0, flags=None):
    periods = [str(p) for p in pd.period_range(start, periods=n, freq="M")]
    return {
        "id": ["geo", "unit", "time"], "size": [1, 1, n], "updated": "2026-11-18T11:00:00+0100",
        "dimension": {
            "geo": {"category": {"index": {"RO": 0}, "label": {"RO": "Romania"}}},
            "unit": {"category": {"index": {"U": 0}, "label": {"U": "Unit label"}}},
            "time": {"category": {"index": {p: i for i, p in enumerate(periods)}}},
        },
        "value": {str(i): round(1.0 + offset + (i % 10) * 0.1, 1) for i in range(n)},
        "status": flags or {},
    }


def fetcher(responses):
    """responses: id -> payload or Exception."""
    def _fetch(spec):
        r = responses[spec.id]
        if isinstance(r, Exception):
            raise r
        return f"https://example.invalid/{spec.id}", r
    return _fetch


def run(tmp_path, responses, now=T0, series=(SPEC_A, SPEC_B, SPEC_OPT)):
    return pipeline.refresh(tmp_path, series=list(series), now=now, trigger="test", fetch_fn=fetcher(responses))


def test_successful_refresh_writes_data_and_metadata(tmp_path):
    meta = run(tmp_path, {"test_a": jsonstat(), "test_b": jsonstat(), "test_opt": jsonstat()})
    assert meta["overall_status"] == "success"
    assert meta["last_successful_refresh_utc"] == "2026-11-30T15:00:00Z"
    assert meta["last_attempted_refresh_utc"] == "2026-11-30T15:00:00Z"
    a = meta["series"]["test_a"]
    assert a["status"] == "ok" and a["n_obs"] == 150 and a["first_obs"] == "2014-01" and a["latest_obs"] == "2026-06"
    assert a["request_url"].startswith("https://") and a["data_source"] == "fresh"
    assert (tmp_path / "raw" / "test_a.json").exists()
    assert read_series_csv(tmp_path / "processed" / "test_a.csv")["value"].notna().all()
    assert read_json(tmp_path / "refresh_metadata.json") == meta
    assert meta["recent_runs"][0]["status"] == "success"


def test_success_without_new_observations_is_still_success(tmp_path):
    payloads = {"test_a": jsonstat(), "test_b": jsonstat(), "test_opt": jsonstat()}
    run(tmp_path, payloads)
    later = T0 + timedelta(days=1)
    meta = run(tmp_path, payloads, now=later)
    assert meta["overall_status"] == "success"
    assert meta["last_successful_refresh_utc"] == "2026-12-01T15:00:00Z"
    assert meta["series"]["test_a"]["values_changed"] is False
    assert meta["recent_runs"][0]["series_with_new_data"] == []
    assert len(meta["recent_runs"]) == 2


def test_failed_api_request_keeps_last_known_good(tmp_path):
    run(tmp_path, {"test_a": jsonstat(), "test_b": jsonstat(), "test_opt": jsonstat()})
    before = (tmp_path / "processed" / "test_a.csv").read_text()
    later = T0 + timedelta(days=1)
    meta = run(tmp_path, {"test_a": FetchError("HTTP 503"), "test_b": jsonstat(), "test_opt": jsonstat()}, now=later)
    assert meta["overall_status"] == "partial"
    assert meta["failed_required_series"] == ["test_a"]
    assert meta["last_successful_refresh_utc"] == "2026-11-30T15:00:00Z"  # did not advance
    assert meta["last_attempted_refresh_utc"] == "2026-12-01T15:00:00Z"
    a = meta["series"]["test_a"]
    assert a["status"] == "failed" and a["data_source"] == "last_known_good"
    assert "HTTP 503" in a["errors"][0]
    assert a["last_success_utc"] == "2026-11-30T15:00:00Z" and a["latest_obs"] == "2026-06"
    assert (tmp_path / "processed" / "test_a.csv").read_text() == before


def test_invalid_response_does_not_overwrite(tmp_path):
    run(tmp_path, {"test_a": jsonstat(), "test_b": jsonstat(), "test_opt": jsonstat()})
    before = (tmp_path / "processed" / "test_b.csv").read_text()
    truncated = jsonstat(n=40)  # far fewer observations than stored and history too short
    meta = run(tmp_path, {"test_a": jsonstat(), "test_b": truncated, "test_opt": jsonstat()})
    assert meta["series"]["test_b"]["status"] == "failed"
    assert (tmp_path / "processed" / "test_b.csv").read_text() == before


def test_empty_response_is_rejected(tmp_path):
    empty = jsonstat()
    empty["value"] = {}
    meta = run(tmp_path, {"test_a": empty, "test_b": jsonstat(), "test_opt": jsonstat()})
    assert meta["series"]["test_a"]["status"] == "failed"
    assert meta["series"]["test_a"]["data_source"] == "none"
    assert not (tmp_path / "processed" / "test_a.csv").exists()


def test_all_required_failing_is_failed(tmp_path):
    meta = run(tmp_path, {"test_a": FetchError("x"), "test_b": FetchError("y"), "test_opt": jsonstat()})
    assert meta["overall_status"] == "failed"
    assert meta["last_successful_refresh_utc"] is None


def test_optional_failure_does_not_downgrade_status(tmp_path):
    meta = run(tmp_path, {"test_a": jsonstat(), "test_b": jsonstat(), "test_opt": FetchError("z")})
    assert meta["overall_status"] == "success"
    assert meta["failed_optional_series"] == ["test_opt"]


def test_revisions_replace_previous_values(tmp_path):
    run(tmp_path, {"test_a": jsonstat(), "test_b": jsonstat(), "test_opt": jsonstat()})
    revised = jsonstat()
    revised["value"]["10"] = 9.9
    meta = run(tmp_path, {"test_a": revised, "test_b": jsonstat(n=151), "test_opt": jsonstat()},
               now=T0 + timedelta(hours=1))
    assert meta["series"]["test_a"]["n_revised_periods"] == 1
    assert meta["series"]["test_b"]["new_periods"] == ["2026-07"]
    stored = read_series_csv(tmp_path / "processed" / "test_a.csv").set_index("period")
    assert stored.loc["2014-11", "value"] == 9.9


def test_status_flags_are_preserved(tmp_path):
    meta = run(tmp_path, {"test_a": jsonstat(flags={"149": "p"}), "test_b": jsonstat(), "test_opt": jsonstat()})
    assert meta["series"]["test_a"]["latest_status_flag"] == "p"
    stored = read_series_csv(tmp_path / "processed" / "test_a.csv")
    assert stored["status"].iloc[-1] == "p" and stored["status"].iloc[0] == ""


def test_no_temp_files_left_behind(tmp_path):
    run(tmp_path, {"test_a": jsonstat(), "test_b": jsonstat(), "test_opt": jsonstat()})
    assert not list(tmp_path.rglob("*.tmp"))


# ---------------------------------------------------------------- HTTP retries
class FakeResp:
    def __init__(self, status, text="", headers=None):
        self.status_code, self.text, self.headers = status, text, headers or {}


class FakeSession:
    def __init__(self, items):
        self.items, self.calls = list(items), 0

    def get(self, *a, **k):
        self.calls += 1
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_retry_on_rate_limit_honours_retry_after():
    sleeps = []
    s = FakeSession([FakeResp(429, headers={"Retry-After": "7"}), FakeResp(200, "ok")])
    r = get_with_retry("https://x", session=s, sleep=sleeps.append, backoff_seconds=1)
    assert r.text == "ok" and s.calls == 2 and sleeps == [7.0]


def test_retry_with_exponential_backoff_on_network_errors():
    sleeps = []
    s = FakeSession([requests.ConnectionError("down"), requests.Timeout("slow"), FakeResp(503), FakeResp(200, "ok")])
    get_with_retry("https://x", session=s, sleep=sleeps.append, backoff_seconds=1, max_attempts=4)
    assert sleeps == [1, 2, 4]


def test_client_error_not_retried():
    s = FakeSession([FakeResp(404, "not found"), FakeResp(200)])
    with pytest.raises(FetchError, match="404"):
        get_with_retry("https://x", session=s, sleep=lambda _: None)
    assert s.calls == 1


def test_gives_up_after_max_attempts():
    s = FakeSession([FakeResp(500)] * 3)
    with pytest.raises(FetchError, match="after 3 attempts"):
        get_with_retry("https://x", session=s, sleep=lambda _: None, max_attempts=3)


def test_progress_callback_called_per_series(tmp_path):
    seen = []
    pipeline.refresh(tmp_path, series=[SPEC_A, SPEC_B], now=T0, trigger="test",
                     fetch_fn=fetcher({"test_a": jsonstat(), "test_b": FetchError("x")}),
                     on_progress=lambda i, n, e: seen.append((i, n, e["id"], e["status"])))
    assert seen == [(1, 2, "test_a", "ok"), (2, 2, "test_b", "failed")]
