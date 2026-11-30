"""Where the dashboard reads its data from, and how it stays current without a redeploy.

The app works on one *working copy* of the data directory (in the system temp folder, which
is writable on Streamlit Community Cloud). The working copy is the newest of:

1. **Bundled data**: the ``data/`` folder deployed with the app (the repository at deploy time).
2. **Repository data**: the same files fetched from GitHub's raw-content server. The daily
   GitHub Actions job commits refreshed data there; the app checks for a newer snapshot
   whenever its sync cache expires (every 15 minutes), so new data appear without a redeploy.
3. **Manual refresh**: the dashboard's *Refresh now* button runs the real pipeline against
   the official APIs and writes into the working copy. This updates the running app
   instance only; it never writes to GitHub and needs no credentials.

Snapshots are compared by ``last_attempted_refresh_utc``. A remote snapshot is downloaded
completely into a staging folder and validated before it replaces the working copy, so a
failed or partial download never leaves mixed data behind.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import requests

from config import DATA_DIR, GITHUB_REPO, METADATA_FILENAME, SERIES
from src.http_utils import FetchError, get_with_retry
from src.pipeline import DERIVED, refresh
from src.storage import atomic_write_json, read_json

log = logging.getLogger(__name__)

WORK_DIR = Path(tempfile.gettempdir()) / "romania_economic_monitor" / "data"
SOURCE_FILE = ".source.json"
MANUAL_TRIGGER = "dashboard-manual"
MANUAL_COOLDOWN_MINUTES = 10

_lock = threading.Lock()

SOURCE_LABELS = {
    "bundled": "data bundled with the deployed app",
    "github": "GitHub repository (updated daily by GitHub Actions)",
    "manual": "manual refresh in this running app instance",
}


class RefreshBusy(RuntimeError):
    """Another refresh is already running in this app instance."""


def remote_base_url() -> str | None:
    """Raw-content URL of the repository's data folder, or None if remote sync is disabled.

    Configure with environment variables (or root-level Streamlit secrets):
    ``REM_REMOTE_DATA=0`` disables it; ``REM_DATA_BRANCH`` (default ``main``) or a full
    ``REM_DATA_URL`` select the source.
    """
    if os.environ.get("REM_REMOTE_DATA", "1").strip() == "0":
        return None
    if url := os.environ.get("REM_DATA_URL", "").strip():
        return url.rstrip("/")
    branch = os.environ.get("REM_DATA_BRANCH", "main").strip() or "main"
    return f"https://raw.githubusercontent.com/{GITHUB_REPO}/{branch}/data"


def snapshot_files() -> list[str]:
    """Every file that makes up a data snapshot (relative to the data folder)."""
    files = [METADATA_FILENAME, "verification.csv"]
    for s in SERIES:
        files.append(f"processed/{s.id}.csv")
        files.append(f"raw/{s.id}.{'json' if s.source == 'eurostat' else 'csv'}")
    for _, _, outputs in DERIVED.values():
        files += [f"processed/{name}.csv" for name in outputs]
    return files


def snapshot_time(meta: dict | None) -> str:
    return (meta or {}).get("last_attempted_refresh_utc") or ""


def read_source(work: Path) -> dict:
    return read_json(Path(work) / SOURCE_FILE) or {}


def _write_source(work: Path, source: str, **extra) -> None:
    atomic_write_json(Path(work) / SOURCE_FILE, {
        "source": source, "label": SOURCE_LABELS[source],
        "since_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **extra})


def _replace_dir(staging: Path, dest: Path) -> None:
    """Swap a fully prepared staging folder into place."""
    old = dest.parent / f".old-{uuid.uuid4().hex}"
    if dest.exists():
        os.replace(dest, old)
    os.replace(staging, dest)
    shutil.rmtree(old, ignore_errors=True)


def _copy_snapshot(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = dest.parent / f".staging-{uuid.uuid4().hex}"
    shutil.copytree(src, staging, ignore=shutil.ignore_patterns(".*"))
    _replace_dir(staging, dest)


def fetch_remote_metadata(base: str, get: Callable = get_with_retry) -> dict | None:
    try:
        return get(f"{base}/{METADATA_FILENAME}", timeout=20, max_attempts=2).json()
    except (FetchError, ValueError, requests.RequestException) as exc:
        log.warning("remote metadata unavailable: %s", exc)
        return None


def download_snapshot(base: str, dest: Path, get: Callable = get_with_retry) -> None:
    """Download all snapshot files into a staging folder, validate, then swap into ``dest``.

    Raises on any failure; ``dest`` is untouched in that case.
    """
    from src.data_loader import load_bundle  # local import avoids a cycle at module load

    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = dest.parent / f".staging-{uuid.uuid4().hex}"
    try:
        for rel in snapshot_files():
            resp = get(f"{base}/{rel}", timeout=30, max_attempts=3)
            target = staging / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(resp.content)
        meta = json.loads((staging / METADATA_FILENAME).read_text())
        bundle = load_bundle(staging)
        missing = [s.id for s in SERIES if s.required and bundle.s(s.id) is None]
        if missing or not meta.get("series"):
            raise ValueError(f"downloaded snapshot incomplete (missing {missing})")
        _replace_dir(staging, dest)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def sync(bundled: Path = DATA_DIR, work: Path = WORK_DIR, base: str | None = "default",
         get: Callable = get_with_retry) -> dict:
    """Bring the working copy up to date. Never raises; returns a description of the result."""
    base = remote_base_url() if base == "default" else base
    work = Path(work)
    result = {"data_dir": str(work), "remote_url": base, "remote_checked": False, "remote_error": None}
    with _lock:
        bundled_meta = read_json(Path(bundled) / METADATA_FILENAME)
        work_meta = read_json(work / METADATA_FILENAME)
        if work_meta is None or snapshot_time(bundled_meta) > snapshot_time(work_meta):
            _copy_snapshot(Path(bundled), work)
            _write_source(work, "bundled")
            work_meta = bundled_meta
        if base:
            remote_meta = fetch_remote_metadata(base, get)
            result["remote_checked"] = remote_meta is not None
            if remote_meta is None:
                result["remote_error"] = "repository data could not be reached; using local data"
            elif snapshot_time(remote_meta) > snapshot_time(work_meta):
                try:
                    download_snapshot(base, work, get)
                    _write_source(work, "github", remote_url=base)
                except Exception as exc:  # noqa: BLE001 - keep serving the current copy
                    log.error("remote snapshot download failed: %s", exc)
                    result["remote_error"] = f"newer repository data could not be downloaded ({exc})"
    result["source"] = read_source(work)
    return result


def cooldown_remaining(meta: dict, now: datetime | None = None) -> int:
    """Minutes until another manual refresh is allowed (protects the official APIs)."""
    now = now or datetime.now(timezone.utc)
    for run in meta.get("recent_runs", []):
        if run.get("trigger") == MANUAL_TRIGGER:
            last = datetime.strptime(run["attempted_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            left = MANUAL_COOLDOWN_MINUTES - (now - last).total_seconds() / 60
            return max(0, int(left + 0.999))
    return 0


def manual_refresh(work: Path = WORK_DIR, on_progress: Callable | None = None, **kwargs) -> dict:
    """Run the full pipeline into the working copy. Previous valid data are kept on failure."""
    if not _lock.acquire(blocking=False):
        raise RefreshBusy("a refresh is already running in this app instance")
    try:
        meta = refresh(Path(work), trigger=MANUAL_TRIGGER, on_progress=on_progress, **kwargs)
        if meta.get("overall_status") != "failed":  # a failed run changed no data, so the source is unchanged
            _write_source(Path(work), "manual")
        return meta
    finally:
        _lock.release()
