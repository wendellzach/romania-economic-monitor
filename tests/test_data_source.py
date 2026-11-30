"""Data-source behaviour: bundled vs repository snapshots, atomic remote sync, manual refresh guards."""
import json
import shutil
import threading
from datetime import datetime, timedelta, timezone

import pytest

from config import DATA_DIR, METADATA_FILENAME
from src import data_source
from src.http_utils import FetchError

pytestmark = pytest.mark.skipif(not (DATA_DIR / METADATA_FILENAME).exists(), reason="data not generated")


class FileResp:
    def __init__(self, path):
        self.content = path.read_bytes()

    def json(self):
        return json.loads(self.content)


def file_getter(root, fail_on=None, calls=None):
    """Serve 'https://remote/<rel>' from a local folder (synthetic stand-in for raw.githubusercontent)."""
    def get(url, **kwargs):
        rel = url.split("https://remote/", 1)[1]
        if calls is not None:
            calls.append(rel)
        if fail_on and rel.endswith(fail_on):
            raise FetchError(f"{url} -> HTTP 503")
        path = root / rel
        if not path.exists():
            raise FetchError(f"{url} -> HTTP 404")
        return FileResp(path)
    return get


def snapshot(tmp_path, name, attempted):
    """Copy of the real data folder with a chosen snapshot timestamp."""
    d = tmp_path / name
    shutil.copytree(DATA_DIR, d)
    meta = json.loads((d / METADATA_FILENAME).read_text())
    meta["last_attempted_refresh_utc"] = attempted
    (d / METADATA_FILENAME).write_text(json.dumps(meta))
    return d


def stamp(d):
    return json.loads((d / METADATA_FILENAME).read_text())["last_attempted_refresh_utc"]


def test_first_sync_copies_bundled_data(tmp_path):
    bundled = snapshot(tmp_path, "bundled", "2026-11-01T15:00:00Z")
    r = data_source.sync(bundled, tmp_path / "work", base=None)
    assert r["source"]["source"] == "bundled"
    assert stamp(tmp_path / "work") == "2026-11-01T15:00:00Z"


def test_newer_repository_snapshot_is_downloaded(tmp_path):
    bundled = snapshot(tmp_path, "bundled", "2026-11-01T15:00:00Z")
    remote = snapshot(tmp_path, "remote", "2026-11-02T15:00:00Z")
    r = data_source.sync(bundled, tmp_path / "work", base="https://remote", get=file_getter(remote))
    assert r["source"]["source"] == "github" and r["remote_checked"]
    assert stamp(tmp_path / "work") == "2026-11-02T15:00:00Z"
    assert not [p for p in tmp_path.iterdir() if p.name.startswith((".staging", ".old"))]


def test_older_or_equal_repository_snapshot_is_not_downloaded(tmp_path):
    bundled = snapshot(tmp_path, "bundled", "2026-11-02T15:00:00Z")
    remote = snapshot(tmp_path, "remote", "2026-11-02T15:00:00Z")
    calls = []
    data_source.sync(bundled, tmp_path / "work", base="https://remote", get=file_getter(remote, calls=calls))
    assert calls == [METADATA_FILENAME]  # only the metadata was checked


def test_unreachable_repository_falls_back_to_local(tmp_path):
    bundled = snapshot(tmp_path, "bundled", "2026-11-01T15:00:00Z")
    r = data_source.sync(bundled, tmp_path / "work", base="https://remote", get=file_getter(tmp_path / "nowhere"))
    assert r["remote_checked"] is False and "could not be reached" in r["remote_error"]
    assert stamp(tmp_path / "work") == "2026-11-01T15:00:00Z"


def test_failed_download_leaves_working_copy_untouched(tmp_path):
    bundled = snapshot(tmp_path, "bundled", "2026-11-01T15:00:00Z")
    remote = snapshot(tmp_path, "remote", "2026-11-02T15:00:00Z")
    work = tmp_path / "work"
    data_source.sync(bundled, work, base=None)
    before = (work / "processed" / "trade.csv").read_bytes()
    r = data_source.sync(bundled, work, base="https://remote", get=file_getter(remote, fail_on="trade.csv"))
    assert "could not be downloaded" in r["remote_error"]
    assert stamp(work) == "2026-11-01T15:00:00Z"
    assert (work / "processed" / "trade.csv").read_bytes() == before
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".staging")]


def test_incomplete_remote_snapshot_rejected(tmp_path):
    bundled = snapshot(tmp_path, "bundled", "2026-11-01T15:00:00Z")
    remote = snapshot(tmp_path, "remote", "2026-11-02T15:00:00Z")
    (remote / "processed" / "hicp_yoy_ro.csv").unlink()
    r = data_source.sync(bundled, tmp_path / "work", base="https://remote", get=file_getter(remote))
    assert r["remote_error"] and stamp(tmp_path / "work") == "2026-11-01T15:00:00Z"


def test_newer_redeployed_bundle_replaces_working_copy(tmp_path):
    work = tmp_path / "work"
    data_source.sync(snapshot(tmp_path, "b1", "2026-11-01T15:00:00Z"), work, base=None)
    data_source.sync(snapshot(tmp_path, "b2", "2026-11-03T15:00:00Z"), work, base=None)
    assert stamp(work) == "2026-11-03T15:00:00Z"


def test_remote_url_configuration(monkeypatch):
    monkeypatch.delenv("REM_DATA_URL", raising=False)
    monkeypatch.delenv("REM_DATA_BRANCH", raising=False)
    monkeypatch.setenv("REM_REMOTE_DATA", "1")
    assert data_source.remote_base_url() == \
        "https://raw.githubusercontent.com/wendellzach/romania-economic-monitor/main/data"
    monkeypatch.setenv("REM_DATA_BRANCH", "dev")
    assert data_source.remote_base_url().endswith("/dev/data")
    monkeypatch.setenv("REM_REMOTE_DATA", "0")
    assert data_source.remote_base_url() is None


def test_manual_refresh_cooldown():
    now = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
    meta = {"recent_runs": [{"trigger": "dashboard-manual", "attempted_utc": "2026-11-30T17:56:00Z"}]}
    assert data_source.cooldown_remaining(meta, now) == 6
    assert data_source.cooldown_remaining(meta, now + timedelta(minutes=10)) == 0
    assert data_source.cooldown_remaining({"recent_runs": [{"trigger": "github-actions",
                                                            "attempted_utc": "2026-11-30T17:59:00Z"}]}, now) == 0


def test_manual_refresh_runs_pipeline_and_reports_progress(tmp_path, monkeypatch):
    work = tmp_path / "work"
    data_source.sync(snapshot(tmp_path, "bundled", "2026-11-01T15:00:00Z"), work, base=None)
    seen = []

    def fake_refresh(data_dir, trigger, on_progress, **kw):
        on_progress(1, 1, {"id": "x", "status": "ok"})
        return {"overall_status": "success", "trigger": trigger}

    monkeypatch.setattr(data_source, "refresh", fake_refresh)
    meta = data_source.manual_refresh(work, lambda i, n, e: seen.append((i, n, e["id"])))
    assert meta["trigger"] == "dashboard-manual" and seen == [(1, 1, "x")]
    assert data_source.read_source(work)["source"] == "manual"


def test_concurrent_manual_refresh_is_refused(tmp_path, monkeypatch):
    started, release = threading.Event(), threading.Event()

    def slow_refresh(*a, **k):
        started.set()
        release.wait(5)
        return {"overall_status": "success"}

    monkeypatch.setattr(data_source, "refresh", slow_refresh)
    (tmp_path / "w").mkdir()
    t = threading.Thread(target=data_source.manual_refresh, args=(tmp_path / "w",))
    t.start()
    started.wait(5)
    with pytest.raises(data_source.RefreshBusy):
        data_source.manual_refresh(tmp_path / "w")
    release.set()
    t.join()


def test_failed_manual_refresh_keeps_source_label(tmp_path, monkeypatch):
    work = tmp_path / "work"
    data_source.sync(snapshot(tmp_path, "bundled", "2026-11-01T15:00:00Z"), work, base=None)
    monkeypatch.setattr(data_source, "refresh", lambda *a, **k: {"overall_status": "failed"})
    data_source.manual_refresh(work)
    assert data_source.read_source(work)["source"] == "bundled"
